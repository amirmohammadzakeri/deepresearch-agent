"""LLM client factory.

Uses the OpenAI-compatible client from Microsoft Agent Framework, pointed at
the same provider OpenCode is currently configured with (the mohaymen
AI gateway).
"""
from __future__ import annotations

from agent_framework.openai import OpenAIChatCompletionClient

from .config import settings


def make_client(model: str | None = None) -> OpenAIChatCompletionClient:
    """Create a chat client bound to the configured provider."""
    if not settings.llm_api_key:
        raise RuntimeError(
            "No LLM API key found. Set LLM_KEY (or LLM_API_KEY) in the environment or .env"
        )
    return OpenAIChatCompletionClient(
        model=model or settings.llm_model,
        base_url=settings.llm_base_url,
        api_key=settings.llm_api_key,
    )


def planner_client() -> OpenAIChatCompletionClient:
    return make_client(settings.planner_model or settings.llm_model)


def critic_client() -> OpenAIChatCompletionClient:
    return make_client(settings.critic_model or settings.llm_model)
