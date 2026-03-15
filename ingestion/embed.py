"""
ingestion/embed.py
------------------
Generates vector embeddings for text chunks via LangChain.

The provider and model are configurable via config.py. Install the
corresponding langchain package for your chosen provider:

  - openai:      uv add langchain-openai
  - huggingface: uv add langchain-huggingface
  - cohere:      uv add langchain-cohere
  - gemini:      uv add langchain-google-genai
"""

from __future__ import annotations
from langchain_core.embeddings import Embeddings

from config import settings

_EMBEDDINGS_MODEL: Embeddings | None = None


def _create_openai() -> Embeddings:
    """
    Lazily import and create an OpenAIEmbeddings instance.
    """
    from langchain_openai import OpenAIEmbeddings

    return OpenAIEmbeddings(
        model=settings.embedding_model,
        dimensions=settings.embedding_dimensions,
        api_key=settings.openai_api_key,
    )


def _create_huggingface() -> Embeddings:
    """
    Lazily import and create a HuggingFaceEmbeddings instance.
    """
    from langchain_huggingface import HuggingFaceEmbeddings

    return HuggingFaceEmbeddings(
        model_name=settings.embedding_model,
    )


def _create_cohere() -> Embeddings:
    """
    Lazily import and create a CohereEmbeddings instance.
    """
    from langchain_cohere import CohereEmbeddings

    return CohereEmbeddings(
        model=settings.embedding_model,
        cohere_api_key=settings.cohere_api_key,
    )


def _create_gemini() -> Embeddings:
    """
    Lazily import and create a GoogleGenerativeAIEmbeddings instance.
    """
    from langchain_google_genai import GoogleGenerativeAIEmbeddings

    return GoogleGenerativeAIEmbeddings(
        model=settings.embedding_model,
        google_api_key=settings.google_api_key,
    )


_PROVIDERS = {
    "openai": _create_openai,
    "huggingface": _create_huggingface,
    "cohere": _create_cohere,
    "gemini": _create_gemini,
}


def get_embeddings_model() -> Embeddings:
    """
    Return the configured LangChain embedding model (singleton).

    Resolves the provider from settings.embedding_provider
    and lazily imports only the required package.
    """
    global _EMBEDDINGS_MODEL
    if _EMBEDDINGS_MODEL is not None:
        return _EMBEDDINGS_MODEL

    provider = settings.embedding_provider.lower()
    factory = _PROVIDERS.get(provider)

    if factory is None:
        supported = ", ".join(sorted(_PROVIDERS))
        raise ValueError(
            f"Unknown embedding provider: '{provider}'. "
            f"Supported: {supported}. "
            f"Set EMBEDDING_PROVIDER in .env."
        )

    _EMBEDDINGS_MODEL = factory()
    return _EMBEDDINGS_MODEL


async def embed_texts(texts: list[str]) -> list[list[float]]:
    """
    Generate embeddings for a list of texts.

    Args:
        texts: List of text strings to embed.

    Returns:
        List of embedding vectors (list of floats), one per input text.
    """
    model = get_embeddings_model()
    return await model.aembed_documents(texts) 
