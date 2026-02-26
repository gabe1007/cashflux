# db/

## Purpose
Shared persistence layer. Defines all SQLAlchemy models, the database connection
factory, and Alembic migrations. Every other layer that reads or writes data
goes through here.

## Consumes from
- `config.py` — database URL and connection settings

## Produces to
- All layers: `ingestion/`, `analytics/`, `retrieval/`, `agent/` import models and sessions from here

## Files

### `models.py`
SQLAlchemy ORM models for all tables:

| Table                | Description                                                  |
|----------------------|--------------------------------------------------------------|
| `editions`           | One row per informativo PDF (number, date, file path)        |
| `documents`          | One row per individual decision extracted from a PDF         |
| `chunks`             | Text chunks derived from a document, with pgvector embedding |
| `judges`             | Normalized judge/desembargador names and chambers            |
| `arguments`          | Classified legal argument types (taxonomy)                   |
| `argument_outcomes`  | Links argument × judge × case × outcome (win/loss)           |

### `connection.py`
Creates the SQLAlchemy async engine and session factory from `config.py`.
Exposes a `get_session()` context manager used across all layers.

### `migrations/`
Alembic migration scripts. Run with `uv run alembic upgrade head`.
Each schema change gets its own versioned migration file.

## Notes
- pgvector extension must be enabled in PostgreSQL before running migrations
- The `chunks` table stores embeddings as `VECTOR(n)` columns via pgvector
- All models use async SQLAlchemy (asyncpg driver)
