# retrieval/

## Purpose
Finds the most relevant jurisprudence for a given query using **hybrid search**:
pgvector semantic similarity combined with Neo4j graph context.
This layer sits between the two databases and the agent.

## Consumes from
- `db/` — `chunks` table (pgvector embeddings) for vector similarity search
- `graph/` — Neo4j knowledge graph for structured context (judge profile, related decisions, citation networks)

## Produces to
- `agent/` — ranked list of relevant jurisprudence chunks enriched with graph context

## Search Strategy

```
User query
    │
    ├──→ [pgvector] embed query → cosine similarity on chunks → top-k candidates
    │
    └──→ [Neo4j] extract filters (judge, area, class) → graph traversal → related decisions
              │
              ▼
         Merge + Rerank
              │
              ▼
         RetrievalResult list (chunk text + metadata + graph context + scores)
```

## Files

### `search.py`
Implements hybrid search combining:
- **Vector similarity** — cosine distance between query embedding and stored chunk embeddings (pgvector)
- **Graph context** — Neo4j traversals to find related decisions (same judge, same thesis, same cited law)
- **Metadata filters** — narrow results by judge, chamber, legal area, outcome, case class, date range

Returns a list of `RetrievalResult` Pydantic models, each containing:
- chunk text
- parent document metadata (judge, outcome, case number, date)
- graph context (judge tendency for this topic, related theses, citation links)
- similarity score

### `reranker.py`
Optional second-pass reranking of the initial retrieval results.
Combines:
- Semantic relevance score (from `search.py` / pgvector)
- Argument win-rate score (from `graph/` via `analytics/`) for the target judge
- Recency (more recent decisions weighted higher)

Outputs a final ranked list ready for the agent to consume.

## Notes
- Query embeddings are generated using the same model as ingestion (via `config.py`)
- Default retrieval returns top-k chunks (k configurable)
- Metadata filters are optional — omitting them does a pure semantic search
- Graph context is optional — if Neo4j is unavailable, falls back to vector-only search
