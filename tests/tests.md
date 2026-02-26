# tests/

## Purpose
Test suite mirroring the layer structure of the project.
Each subfolder tests the corresponding production layer in isolation.

## Structure

```
tests/
├── ingestion/    ← unit tests for extract, metadata, chunk, embed, pipeline
├── analytics/    ← unit tests for judge_tendencies, argument_winrate, query
├── retrieval/    ← unit/integration tests for search and reranker
└── agent/        ← unit tests for graph nodes, prompts, and output schemas
```

## Conventions
- Use `pytest` as the test runner (`uv run pytest`)
- Each test file mirrors its production counterpart: `test_extract.py` tests `ingestion/extract.py`
- Use fixtures for DB sessions (in-memory SQLite or a dedicated test PostgreSQL DB)
- Mock external calls (LLM, embeddings) in unit tests; use real calls only in integration tests
- Aim for unit tests on all parsing/metadata logic (deterministic, fast, no I/O)

## Subfolders

### `ingestion/`
Tests for PDF parsing, metadata extraction, chunking strategy, and embedding generation.
Heavy use of sample PDF fixtures to verify parsing correctness.

### `analytics/`
Tests for win-rate calculations, judge tendency aggregations, and the query interface.
Use seeded DB fixtures to verify statistical outputs.

### `retrieval/`
Tests for hybrid search correctness, filter combinations, and reranker output ordering.

### `agent/`
Tests for individual LangGraph node functions and Pydantic output schemas.
LLM calls are mocked; tests verify node input/output contracts.
