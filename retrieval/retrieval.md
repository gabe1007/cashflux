# retrieval/

## Purpose
Finds the most relevant jurisprudence for a given query using
**pgvector semantic similarity** with metadata filtering.
This layer sits between the database and the agent.

## Consumes from
- `db/` — `chunks` table (pgvector embeddings) for vector similarity search

## Produces to
- `agent/` — ranked list of relevant jurisprudence chunks with metadata

## Search Strategy

```
User query
    │
    ├──→ [pgvector] embed query → cosine similarity on chunks → top-k candidates
    │
    └──→ [metadata filters] narrow by judge, area, class, date range
              │
              ▼
         Rerank
              │
              ▼
         RetrievalResult list (chunk text + metadata + scores)
```

## Files

### `search.py`
Implements vector search with metadata filtering:
- **Vector similarity** — cosine distance between query embedding and stored chunk embeddings (pgvector)
- **Metadata filters** — narrow results by judge, chamber, legal area, outcome, case class, date range

Returns a list of `RetrievalResult` Pydantic models, each containing:
- chunk text
- parent document metadata (judge, outcome, case number, date)
- similarity score

### `reranker.py`
Optional second-pass reranking of the initial retrieval results.
Combines:
- Semantic relevance score (from `search.py` / pgvector)
- Argument win-rate score (from `analytics/`) for the target judge
- Recency (more recent decisions weighted higher)

Outputs a final ranked list ready for the agent to consume.

## Notes
- Query embeddings are generated using the same model as ingestion (via `config.py`)
- Default retrieval returns top-k chunks (k configurable)
- Metadata filters are optional — omitting them does a pure semantic search
