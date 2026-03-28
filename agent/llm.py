"""
agent/llm.py
------------
Provider-agnostic LLM factory.

Supported providers (set LLM_PROVIDER in .env):
  - azure_foundry  — Claude via Azure AI Services reverse proxy
  - anthropic      — Claude via direct Anthropic API
  - openai         — GPT via direct OpenAI API

Do not forget to install the corresponding package for your provider:
  - azure_foundry / anthropic: uv add langchain-anthropic (already added)
  - openai:                    uv add langchain-openai    (already added)
"""

from __future__ import annotations

from langchain_core.language_models import BaseChatModel

from config import settings

_LLM: BaseChatModel | None = None


def _create_azure_foundry() -> BaseChatModel:
    from langchain_anthropic import ChatAnthropic

    if not settings.anthropic_reverse_proxy:
        raise ValueError(
            "ANTHROPIC_REVERSE_PROXY is not set. "
            "Add it to .env for the azure_foundry provider."
        )
    return ChatAnthropic(
        model             = settings.llm_model,
        anthropic_api_key = settings.anthropic_api_key,
        anthropic_api_url = settings.anthropic_reverse_proxy,
        streaming         = True,
    )


def _create_anthropic() -> BaseChatModel:
    from langchain_anthropic import ChatAnthropic

    return ChatAnthropic(
        model             = settings.llm_model,
        anthropic_api_key = settings.anthropic_api_key,
        streaming         = True,
    )


def _create_openai() -> BaseChatModel:
    from langchain_openai import ChatOpenAI

    return ChatOpenAI(
        model             = settings.llm_model,
        api_key           = settings.openai_api_key,
        streaming         = True,
    )


_PROVIDERS = {
    "azure_foundry": _create_azure_foundry,
    "anthropic":     _create_anthropic,
    "openai":        _create_openai,
}


def get_llm() -> BaseChatModel:
    """
    Return the configured LLM (singleton).

    Resolves the provider from settings.llm_provider and lazily imports
    only the required package.
    """
    global _LLM
    if _LLM is not None:
        return _LLM

    provider = settings.llm_provider.lower()
    factory = _PROVIDERS.get(provider)

    if factory is None:
        supported = ", ".join(sorted(_PROVIDERS))
        raise ValueError(
            f"Unknown LLM provider: '{provider}'. "
            f"Supported: {supported}. "
            f"Set LLM_PROVIDER in .env."
        )

    _LLM = factory()
    return _LLM
