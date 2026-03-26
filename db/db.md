# db/

## Purpose
PostgreSQL + pgvector persistence layer for **vector similarity search** and
structured decision storage. Stores chunk embeddings, their source documents,
and editions.

Handles both the "find ementas semantically similar to this query" workload
(via pgvector) and structured metadata queries for judge tendencies and
argument win-rates (via standard SQL aggregations).

## Consumes from
- `config.py` — database URL and connection settings

## Produces to
- `ingestion/` — writes editions, documents, chunks here
- `retrieval/` — reads chunk embeddings for vector similarity search
- `analytics/` — reads document metadata for judge tendency aggregations

## Files

### `models.py`
SQLAlchemy ORM models:

| Table        | Description                                                  |
|--------------|--------------------------------------------------------------|
| `editions`   | One row per informativo PDF (number, date, file path)        |
| `documents`  | One row per individual decision extracted from a PDF         |
| `chunks`     | Text chunks derived from a document, with pgvector embedding |

### `connection.py`
Creates the SQLAlchemy async engine and session factory from `config.py`.
Exposes a `get_session()` context manager used across all layers.
Connects to Supabase PostgreSQL with `ssl=False` (Supabase's self-signed cert
is not verifiable from Windows Python without downloading the CA certificate).

### `migrations/`
Alembic migration scripts. Run with `uv run --active alembic upgrade head`.
Each schema change gets its own versioned migration file.
See `migrations/migrations.md` for full usage and reset instructions.

## Notes
- Database hosted on **Supabase** (PostgreSQL with pgvector extension available)
- pgvector extension is enabled via `CREATE EXTENSION IF NOT EXISTS vector` in the first migration
- The `chunks` table stores embeddings as `VECTOR(n)` columns via pgvector
- All models use async SQLAlchemy (asyncpg driver)
