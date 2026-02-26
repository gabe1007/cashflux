# ingestion/

## Purpose
Orchestrates the pipeline that takes extracted decisions from `extraction/` and stores them
as searchable records in the database. This layer is pure orchestration — it does not
parse documents itself.

## Consumes from
- `extraction/informativos.py` — structured `DecisaoExtraida` objects (already parsed)
- `db/` — SQLAlchemy models and session factory

## Produces to
- `db/` — populates `editions`, `documents`, `chunks` tables and pgvector embeddings

## Pipeline Order

```
extraction/informativos.py  →  chunk.py  →  embed.py  →  db/
        │                     │              │
  structured decisions    semantic        embeddings
  (text + metadata)        chunks        in pgvector
```

All steps are orchestrated by `pipeline.py`.

## Files

### `chunk.py`
Splits each decision's text into semantic chunks that respect legal document structure.
Each chunk preserves a reference back to its parent document and metadata.
Strategy: split by logical sections (ementa → fundamentação → dispositivo),
with overlap to avoid cutting arguments mid-sentence.

### `embed.py`
Generates vector embeddings for each chunk via a LangChain embedding model
and stores them in pgvector. Model choice is configurable via `config.py`
to allow future switching to open-weight models.

### `pipeline.py`
Orchestrates the full ingestion run:
1. Discover new PDFs in `data/informativos/`
2. Call `extraction/informativos.py` to extract structured decisions
3. Run `chunk` → `embed` for each decision
4. Persist results to DB via `db/`
5. Skip already-ingested files (idempotent)
