"""Tests for ingestion/embed.py — provider routing and embedding calls."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

import ingestion.embed as mod
from ingestion.embed import _PROVIDERS, embed_texts, get_embeddings_model


@pytest.fixture(autouse=True)
def _reset_singleton():
    """Reset the embedding model singleton before and after each test."""
    mod._EMBEDDINGS_MODEL = None
    yield
    mod._EMBEDDINGS_MODEL = None


# ---------------------------------------------------------------------------
# Provider registry
# ---------------------------------------------------------------------------


class TestProviderRegistry:
    def test_all_expected_providers_registered(self):
        assert set(_PROVIDERS.keys()) == {"openai", "huggingface", "cohere", "gemini"}

    def test_unknown_provider_raises_with_supported_list(self):
        with patch("ingestion.embed.settings") as s:
            s.embedding_provider = "nonexistent"
            with pytest.raises(ValueError, match="nonexistent") as exc_info:
                get_embeddings_model()
            # Error message should list all supported providers
            msg = str(exc_info.value)
            for provider in _PROVIDERS:
                assert provider in msg


# ---------------------------------------------------------------------------
# get_embeddings_model
# ---------------------------------------------------------------------------


class TestGetEmbeddingsModel:
    def test_singleton_returns_same_instance(self):
        with patch("ingestion.embed.settings") as s:
            s.embedding_provider   = "openai"
            s.embedding_model      = "text-embedding-3-small"
            s.embedding_dimensions = 1536
            s.openai_api_key       = "fake-key"

            first  = get_embeddings_model()
            second = get_embeddings_model()
            assert first is second

    def test_provider_name_is_case_insensitive(self):
        with patch("ingestion.embed.settings") as s:
            s.embedding_provider   = "OpenAI"
            s.embedding_model      = "text-embedding-3-small"
            s.embedding_dimensions = 1536
            s.openai_api_key       = "fake-key"

            model = get_embeddings_model()
            assert model is not None

    def test_openai_receives_correct_settings(self):
        """Verify settings values are forwarded to the OpenAI constructor."""
        with patch("ingestion.embed.settings") as s:
            s.embedding_provider   = "openai"
            s.embedding_model      = "custom-model"
            s.embedding_dimensions = 768
            s.openai_api_key       = "sk-test-key"

            model = get_embeddings_model()
            assert model.model == "custom-model"
            assert model.dimensions == 768

    def test_cohere_receives_correct_settings(self):
        with patch("ingestion.embed.settings") as s:
            s.embedding_provider = "cohere"
            s.embedding_model    = "embed-v4.0"
            s.cohere_api_key     = "cohere-test-key"

            model = get_embeddings_model()
            assert model.model == "embed-v4.0"

    def test_gemini_receives_correct_settings(self):
        with patch("ingestion.embed.settings") as s:
            s.embedding_provider = "gemini"
            s.embedding_model    = "gemini-embedding-2-preview"
            s.google_api_key     = "google-test-key"

            model = get_embeddings_model()
            assert model.model == "gemini-embedding-2-preview"


# ---------------------------------------------------------------------------
# embed_texts
# ---------------------------------------------------------------------------


class TestEmbedTexts:
    @pytest.mark.asyncio
    async def test_returns_one_embedding_per_input(self):
        """Each input text must produce exactly one embedding vector."""
        fake_model                  = MagicMock()
        fake_model.aembed_documents = AsyncMock(
            return_value=[[0.1, 0.2], [0.3, 0.4], [0.5, 0.6]]
        )
        mod._EMBEDDINGS_MODEL = fake_model

        result = await embed_texts(["text1", "text2", "text3"])

        assert len(result) == 3
        fake_model.aembed_documents.assert_called_once_with(["text1", "text2", "text3"])

    @pytest.mark.asyncio
    async def test_empty_input_calls_model_with_empty_list(self):
        fake_model                  = MagicMock()
        fake_model.aembed_documents = AsyncMock(return_value=[])
        mod._EMBEDDINGS_MODEL = fake_model

        result = await embed_texts([])

        assert result == []
        fake_model.aembed_documents.assert_called_once_with([])

    @pytest.mark.asyncio
    async def test_passes_texts_unmodified_to_model(self):
        """Verify embed_texts doesn't alter the input texts."""
        fake_model                  = MagicMock()
        fake_model.aembed_documents = AsyncMock(return_value=[[0.0]])
        mod._EMBEDDINGS_MODEL = fake_model

        texts = ["  text with spaces  "]
        await embed_texts(texts)

        # The exact input should be forwarded — no stripping or modification
        fake_model.aembed_documents.assert_called_once_with(["  text with spaces  "])
