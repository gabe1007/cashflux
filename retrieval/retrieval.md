# retrieval/

## Purpose
Finds the most relevant jurisprudence chunks for a given query using hybrid search:
vector similarity (semantic) combined with structured metadata filters.
This layer sits between the database and the agent.

## Consumes from
- `db/` — `chunks` table (pgvector embeddings) + `documents`, `judges` metadata

## Produces to
- `agent/` — ranked list of relevant jurisprudence chunks with metadata

## Files

### `search.py`
Implements hybrid search combining:
- **Vector similarity** — cosine distance between query embedding and stored chunk embeddings (pgvector)
- **Metadata filters** — narrow results by judge, chamber, legal area, outcome, case class, date range

Returns a list of `RetrievalResult` Pydantic models, each containing:
- chunk text
- parent document metadata (judge, outcome, case number, date)
- similarity score

### `reranker.py`
Optional second-pass reranking of the initial retrieval results.
Combines:
- Semantic relevance score (from `search.py`)
- Argument win-rate score (from `analytics/`) for the target judge
- Recency (more recent decisions weighted higher)

Outputs a final ranked list ready for the agent to consume.

## Notes
- Query embeddings are generated using the same model as ingestion (via `config.py`)
- Default retrieval returns top-k chunks (k configurable)
- Metadata filters are optional — omitting them does a pure semantic search
