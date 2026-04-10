"""
config.py
---------
Centralized project settings via pydantic-settings.

Reads from environment variables and `.env` file.
All layers import ``from config import settings``.
"""

from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file          = ".env",
        env_file_encoding = "utf-8",
        extra             = "ignore",
    )

    # Database
    # Named CASHFLUX_DATABASE_URL to avoid conflict with Chainlit's own DATABASE_URL
    cashflux_database_url: str = ""

    # Supabase (auth + data)
    supabase_url:             str = ""
    supabase_publishable_key: str = ""

    # Embeddings — provider-agnostic
    # provider: "openai" | "huggingface" | "cohere" | etc.
    embedding_provider: str = "openai"
    embedding_model: str = "text-embedding-3-small"
    embedding_dimensions: int = 1536

    # Provider API keys
    openai_api_key:   str = ""
    cohere_api_key:   str = ""
    google_api_key:   str = ""
    anthropic_api_key: str = ""

    # LLM — provider-agnostic (azure_foundry | anthropic | openai)
    llm_provider: str = "azure_foundry"
    llm_model:    str = "claude-opus-4-6"

    # Azure AI Services reverse proxy for Anthropic
    anthropic_reverse_proxy: str = ""

    # Chainlit auth (MVP — replace with proper auth in Phase 6.2)
    cashflux_user:     str = ""
    cashflux_password: str = ""

    # Data paths
    data_dir: Path = Path("data/informativos")

    # Chunking
    chunk_size:    int = 5000
    chunk_overlap: int = 400

settings = Settings()
