"""Microsoft Agent Framework adapter (PLAN §6.2).

MAF runs role-specialized calls inside one SQLite-managed stage through a thin
adapter. This module exposes ``MafGateway`` with the exact same interface as
``llm.Gateway`` so the run engine, artifact schemas, prompts, and review logic
change nothing when MAF is used (§6.7 seam contract).

Workflow shape per role call (fixed in code, never chosen by an LLM):

    RoleCallExecutor  ──▶  ValidationExecutor
    (model call, JSON extract)   (schema check; final artifact)

Executors are narrow role wrappers: prompt + typed input, no database access.
"""
from __future__ import annotations

import asyncio
import json
import os

from .errors import ProviderError, UsageError
from .llm import LLMResponse, extract_json_object, validate_schema

try:  # The adapter is optional at import time; domain code never imports MAF types.
    from agent_framework import Executor, WorkflowBuilder, WorkflowContext, handler

    MAF_AVAILABLE = True
except ImportError:  # pragma: no cover
    MAF_AVAILABLE = False


def _make_executors(model_client=None):
    """Build the fixed two-executor workflow; returns (call, validate, holder)."""
    holder: dict = {"data": None, "validated": False, "model": None, "tokens_in": 0,
                    "tokens_out": 0, "role": None, "_required_keys": []}

    class RoleCallExecutor(Executor):
        def __init__(self):
            super().__init__(id="role_call")

        @handler
        async def handle(self, req: dict, ctx: WorkflowContext[dict, dict]) -> None:
            holder.update({"data": None, "validated": False, "model": req["model"],
                           "tokens_in": 0, "tokens_out": 0})
            holder["role"] = req["role"]
            holder["_required_keys"] = req["required_keys"]
            provider, model = req["provider"], req["model"]
            if provider == "fixture":
                from . import fixture_provider

                data = fixture_provider.respond(req["role"], req["user"], req["required_keys"])
                holder.update({"data": data, "model": "fixture-1", "tokens_in": 0, "tokens_out": 0})
            elif provider == "openai":
                if model_client is None:
                    raise ProviderError("MAF openai client unavailable",
                                        remediation="install agent-framework or use provider 'fixture'")
                from agent_framework import Message

                messages = [
                    Message(role="system", contents=[req["system"]]),
                    Message(role="user", contents=[req["user"]]),
                ]
                response = await model_client.get_response(messages)
                text = getattr(response, "text", "") or ""
                if not text:
                    raise ProviderError("empty response from model via MAF chat client")
                data = extract_json_object(text)
                usage = getattr(response, "usage", None)
                tin = getattr(usage, "prompt_tokens", 0) or 0 if usage else 0
                tout = getattr(usage, "completion_tokens", 0) or 0 if usage else 0
                holder.update({"data": data, "model": model, "tokens_in": tin, "tokens_out": tout})
            else:
                raise ProviderError(f"unknown provider: {provider}")
            await ctx.send_message(holder["data"], target_id="validate")
            await ctx.yield_output(holder["data"])

    class ValidationExecutor(Executor):
        def __init__(self):
            super().__init__(id="validate")

        @handler
        async def handle(self, data: dict, ctx: WorkflowContext[dict, dict]) -> None:
            # Executors validate outputs before handoff (PLAN §6.4).
            validate_schema(data, holder["_required_keys"], f"{holder['role']} output")
            holder["validated"] = True
            await ctx.yield_output(data)

    return RoleCallExecutor(), ValidationExecutor(), holder


class MafGateway:
    """Drop-in replacement for ``llm.Gateway`` that routes role calls through MAF workflows."""

    def __init__(self, provider: str = "fixture", model: str = "fixture-1",
                 embedding_model: str = "", usage_sink: list | None = None):
        if not MAF_AVAILABLE:
            raise UsageError("agent-framework is not installed",
                             remediation="pip install agent-framework, or set generation.orchestrator='direct'")
        self.provider = provider
        self.model = model
        self.embedding_model = embedding_model
        self.usage_sink = usage_sink if usage_sink is not None else []
        self._model_client = None
        if provider == "openai":
            from agent_framework.openai import OpenAIChatClient

            key = (os.environ.get("ET_OPENAI_API_KEY") or os.environ.get("LLM_API_KEY")
                   or os.environ.get("AVALAI_API_KEY") or os.environ.get("LLM_KEY", ""))
            if not key:
                raise UsageError(
                    "no provider credentials; provider 'openai' requires credentials",
                    remediation="set LLM_KEY (or LLM_API_KEY / ET_OPENAI_API_KEY) or switch "
                                "generation.provider to 'fixture'")
            base_url = os.environ.get("LLM_BASE_URL") or None
            self._model_client = (OpenAIChatClient(model=model, base_url=base_url, api_key=key)
                                  if base_url else OpenAIChatClient(model=model, api_key=key))
        self._build_workflow()

    def _build_workflow(self) -> None:
        """(Re)build client-bound executors and workflow.

        The async OpenAI client caches the event loop it was first used on, while
        complete_structured runs each call in its own asyncio.run loop — after one
        call the cached pool's loop is closed ("Event loop is closed"). Rebuilding
        per call gives every loop a fresh client.
        """
        if self.provider == "openai":
            from agent_framework.openai import OpenAIChatClient

            key = (os.environ.get("ET_OPENAI_API_KEY") or os.environ.get("LLM_API_KEY")
                   or os.environ.get("AVALAI_API_KEY") or os.environ.get("LLM_KEY", ""))
            base_url = os.environ.get("LLM_BASE_URL") or None
            # Optional provider extras, e.g. LLM_REASONING_EFFORT=high (merged into request).
            extra = {k: os.environ[k] for k in ("LLM_REASONING_EFFORT",) if os.environ.get(k)}
            kwargs = dict(additional_properties=extra) if extra else {}
            self._model_client = (OpenAIChatClient(model=self.model, base_url=base_url, api_key=key, **kwargs)
                                  if base_url else OpenAIChatClient(model=self.model, api_key=key, **kwargs))
        self._call_ex, self._val_ex, self._holder = _make_executors(self._model_client)
        self._workflow = WorkflowBuilder(start_executor=self._call_ex).add_edge(
            self._call_ex, self._val_ex).build()

    def record(self, role: str, kind: str, model: str, tin: int, tout: int) -> None:
        self.usage_sink.append((role, model, kind, 1, tin, tout))

    def complete_structured(self, role: str, system: str, user: str, required_keys: list[str]) -> LLMResponse:
        req = {"role": role, "system": system, "user": user,
               "provider": self.provider, "model": self.model, "required_keys": required_keys}
        self._build_workflow()  # fresh client per loop (see _build_workflow docstring)
        try:
            asyncio.run(self._workflow.run(req))
        except ProviderError:
            raise
        except Exception as e:  # MAF wraps executor errors in WorkflowException et al.
            raise ProviderError(f"MAF workflow failure in role '{role}': {e}") from e
        holder = self._holder
        if not holder.get("validated"):
            raise ProviderError(f"role '{role}' produced no validated artifact")
        self.record(role, "generation", holder["model"], holder["tokens_in"], holder["tokens_out"])
        return LLMResponse(data=holder["data"], model=holder["model"],
                           tokens_in=holder["tokens_in"], tokens_out=holder["tokens_out"])


def build_gateway(provider: str, model: str, embedding_model: str, usage_sink: list | None = None):
    """Orchestrator selection (PLAN §6.2: MAF runtime; direct calls are the ablation baseline)."""
    if provider == "fixture":
        # Deterministic offline role calls still route through the MAF workflow.
        return MafGateway(provider="fixture", model=model, embedding_model=embedding_model,
                          usage_sink=usage_sink)
    if MAF_AVAILABLE:
        return MafGateway(provider=provider, model=model, embedding_model=embedding_model,
                          usage_sink=usage_sink)
    # Direct role calls: the ablation baseline; adapter replacement changes nothing else.
    from .llm import Gateway

    return Gateway(provider=provider, model=model, embedding_model=embedding_model, usage_sink=usage_sink)
