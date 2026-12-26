"""LLM gateway: provider abstraction, structured-output validation, usage records (PLAN §5.2, §6.2).

The pilot ships two providers:
- ``fixture``: deterministic, offline, for plumbing tests and CI.
- ``openai``: chat-completions over HTTPS with JSON structured output, pointed
  at the platform's shared OpenAI-compatible gateway (``LLM_BASE_URL`` /
  ``LLM_KEY`` in the repo ``.env``); ``ET_OPENAI_API_KEY`` remains a fallback
  for standalone use.

Domain code only ever sees typed artifacts; swapping providers changes nothing else.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass, field

from .errors import ProviderError, UsageError


@dataclass
class LLMResponse:
    data: dict
    model: str
    tokens_in: int = 0
    tokens_out: int = 0


@dataclass
class Gateway:
    provider: str = "fixture"
    model: str = "fixture-1"
    embedding_model: str = "fixture-embed"
    usage_sink: list = field(default_factory=list)  # (role, model, kind, calls, tin, tout)

    def record(self, role: str, kind: str, model: str, tin: int, tout: int) -> None:
        self.usage_sink.append((role, model, kind, 1, tin, tout))

    # ------------------------------------------------------------------ API
    def complete_structured(self, role: str, system: str, user: str, required_keys: list[str]) -> LLMResponse:
        if self.provider == "fixture":
            resp = self._fixture(role, user, required_keys)
        elif self.provider == "openai":
            resp = self._openai(role, system, user, required_keys)
        else:
            raise UsageError(f"unknown provider: {self.provider}")
        validate_schema(resp.data, required_keys, f"{role} output")
        return resp

    # ------------------------------------------------------------- providers
    def _fixture(self, role: str, user: str, required_keys: list[str]) -> LLMResponse:
        from . import fixture_provider

        data = fixture_provider.respond(role, user, required_keys)
        self.record(role, "generation", self.model, 0, 0)
        return LLMResponse(data=data, model="fixture-1")

    def _openai(self, role: str, system: str, user: str, required_keys: list[str]) -> LLMResponse:
        key = (os.environ.get("ET_OPENAI_API_KEY") or os.environ.get("LLM_API_KEY")
               or os.environ.get("AVALAI_API_KEY") or os.environ.get("LLM_KEY", ""))
        if not key:
            raise UsageError(
                "no provider credentials; provider 'openai' requires credentials",
                remediation="set LLM_KEY (or LLM_API_KEY / ET_OPENAI_API_KEY) in the environment "
                            "or switch generation.provider to 'fixture'",
            )
        base_url = (os.environ.get("LLM_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "response_format": {"type": "json_object"},
            "temperature": 0.2,
        }
        req = urllib.request.Request(
            f"{base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as http:
                body = json.loads(http.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:300]
            raise ProviderError(f"openai http {e.code}: {detail}") from e
        except urllib.error.URLError as e:
            raise ProviderError(f"openai connection failed: {e.reason}") from e

        usage = body.get("usage", {}) or {}
        tin, tout = usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0)
        self.record(role, "generation", self.model, tin, tout)
        try:
            content = body["choices"][0]["message"]["content"]
            data = json.loads(content)
        except (KeyError, IndexError, json.JSONDecodeError) as e:
            raise ProviderError("openai returned malformed structured output") from e
        return LLMResponse(data=data, model=self.model, tokens_in=tin, tokens_out=tout)


def validate_schema(data: dict, required_keys: list[str], what: str) -> None:
    """Executors validate outputs before handoff; schema failure is a retryable error (PLAN §6.4)."""
    if not isinstance(data, dict):
        raise ProviderError(f"{what}: expected a JSON object, got {type(data).__name__}")
    missing = [k for k in required_keys if k not in data]
    if missing:
        raise ProviderError(f"{what}: missing required keys {missing}")


def extract_json_object(text: str) -> dict:
    """Best-effort extraction of one JSON object from model text."""
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ProviderError("model output contained no JSON object")
    return json.loads(match.group(0))
