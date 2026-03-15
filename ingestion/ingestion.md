# ingestion/

## Purpose
Orchestrates the pipeline that takes extracted decisions from `extraction/` and stores them
in both databases: pgvector (embeddings) and Neo4j (knowledge graph).
This layer is pure orchestration — it does not parse documents itself.

## Status
Implemented (pgvector side). Neo4j writes will be added when `graph/` is implemented (Phase 2.4).

## Consumes from
- `extraction/` — structured `DecisaoExtraida` objects via `extrair()` and `numero_informativo()`
- `db/` — SQLAlchemy models (`Edition`, `Document`, `Chunk`) and `get_session()` factory
- `config.py` — `data_dir`, `chunk_size`, `chunk_overlap`, embedding settings

## Produces to
- `db/` — populates `editions`, `documents`, `chunks` tables with pgvector embeddings
- `graph/` — (planned) will populate Neo4j nodes and relationships
- `logs/ingestion.log` — daily-rotated log files (30-day retention)

## Pipeline Order

```
extraction/  →  chunk.py  →  embed.py  →  db/ (pgvector)
      │            │             │
  DecisaoExtraida  ChunkResult   embeddings
  (text + metadata)              (VECTOR(1536))
      │
      └──────────────────────────→  graph/ (Neo4j, planned)
```

All steps are orchestrated by `pipeline.py`.

## Files

### `chunk.py`
Splits each `DecisaoExtraida` into semantic chunks that respect legal document structure.
Produces `ChunkResult` objects with content, section_type, chunk_index, and metadata.

Strategy (three chunk types):
- **ementa**: if `ementa_secoes` exist, each section becomes its own chunk; otherwise the full ementa is used
- **tese**: all `teses_de_julgamento` joined into one chunk
- **referencia**: `dispositivos_relevantes` + `jurisprudencia_relevante` combined

Texts exceeding `CHUNK_SIZE` (default 5000 chars) are split at sentence boundaries (`. `)
with `CHUNK_OVERLAP` (default 400 chars). Both configurable via `.env`.

### `embed.py`
Generates vector embeddings for text chunks via LangChain. Provider-agnostic — supports
openai, huggingface, cohere, and gemini. Set `EMBEDDING_PROVIDER` and `EMBEDDING_MODEL` in `.env`.
Uses a singleton pattern to avoid re-creating the model on every call.

### `pipeline.py`
Orchestrates the full ingestion run:
1. Discover new PDFs in `data/informativos/` (or accept a specific `--pdf` path)
2. Check idempotency — skip PDFs already ingested (by edition numero + filename)
3. Call `extraction/` to extract structured `DecisaoExtraida` objects
4. Run `chunk_decisao()` for each decision → list of `ChunkResult`
5. Batch-embed all chunks via `embed_texts()`
6. Persist everything in one transaction per PDF: `Edition` → `Document`s → `Chunk`s with embeddings
7. (Planned) Persist structured relationships to Neo4j via `graph/`

Usage:
```
uv run python -m ingestion.pipeline              # ingest all new PDFs
uv run python -m ingestion.pipeline --pdf FILE   # ingest specific PDF
```
