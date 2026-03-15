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
    database_url: str = "postgresql+asyncpg://cashflux:cashflux@localhost:5432/cashflux"

    # Embeddings — provider-agnostic
    # provider: "openai" | "huggingface" | "cohere" | etc.
    # Install the corresponding langchain package (e.g. langchain-openai, langchain-huggingface)
    embedding_provider: str = "openai"
    embedding_model: str = "text-embedding-3-small"
    embedding_dimensions: int = 1536

    # Provider API keys (set whichever you use)
    openai_api_key: str = ""
    cohere_api_key: str = ""
    google_api_key: str = ""

    # Data paths
    data_dir: Path = Path("data/informativos")

    # Chunking
    chunk_size:    int = 5000
    chunk_overlap: int = 400

settings = Settings()
