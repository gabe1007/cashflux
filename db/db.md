# db/

## Purpose
PostgreSQL + pgvector persistence layer for **vector similarity search**.
Stores chunk embeddings and their source documents/editions. This is one half
of the hybrid storage architecture — the other half is `graph/` (Neo4j).

Handles the "find ementas semantically similar to this query" workload.
Structured relationship queries (judge tendencies, argument win-rates, citation
networks) live in Neo4j instead.

## Consumes from
- `config.py` — database URL and connection settings

## Produces to
- `ingestion/` — writes editions, documents, chunks here
- `retrieval/` — reads chunk embeddings for vector similarity search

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

### `migrations/`
Alembic migration scripts. Run with `uv run alembic upgrade head`.
Each schema change gets its own versioned migration file.

## What moved to Neo4j
The following were originally planned as PostgreSQL tables but now live in the
Neo4j knowledge graph (`graph/`):
- **Judges** — normalized judge/desembargador nodes + chamber relationships
- **Arguments** — classified legal argument taxonomy
- **Argument outcomes** — judge × argument × outcome links (win-rate edges)
- **Citations** — dispositivos relevantes + jurisprudência relevante as graph nodes

## Notes
- pgvector extension must be enabled in PostgreSQL before running migrations
- The `chunks` table stores embeddings as `VECTOR(n)` columns via pgvector
- All models use async SQLAlchemy (asyncpg driver)
