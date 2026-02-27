# CashFlux — RAG Jurídico Especializado (TJSC)

Legal RAG system that drafts contestações and other peças processuais using TJSC jurisprudence.
The killer feature is **argument win-rate per judge**: the system recommends arguments with the
highest historical success rate for the specific judge handling the case.

## Data Flow

```
data/informativos/  (raw PDFs)
        │
        ▼
[1] scraper/        → downloads PDFs from TJSC
        │
        ▼
[2] extraction/         → PDFs → structured Python objects (no DB, no LLM)
        │                      ▲
        │                      └── also parses uploaded intimação PDFs (for agent)
        ▼
[3] ingestion/      → parsed decisions → chunks → embeddings → DB
        │
        ▼
[4] db/             → PostgreSQL + pgvector (shared persistence layer)
        │
        ├──────────────────────┐
        ▼                      ▼
[5] analytics/          [6] retrieval/
  judge tendencies        hybrid vector +
  + win-rates             metadata search
        │                      │
        └──────────┬───────────┘
                   ▼
            [7] agent/         → LangGraph: drafts legal documents
                   │
                   ▼
            [8] interface/     → Chainlit chat UI
```

## Tech Stack

| Layer        | Technology                          |
|--------------|-------------------------------------|
| Language     | Python 3.12 (uv)                    |
| Orchestration| LangChain + LangGraph               |
| Database     | PostgreSQL + pgvector               |
| ORM          | SQLAlchemy + Alembic                |
| PDF parsing  | PyMuPDF                             |
| UI           | Chainlit                            |
| Observability| LangSmith                           |
| Validation   | Pydantic                            |

## Folder Structure

```
cashflux/
├── config.py           ← global settings (Pydantic + .env), consumed by all layers
├── main.py             ← CLI entry point
├── data/
│   └── informativos/   ← raw PDFs (gitignored)
├── scraper/            ← [1] fetch PDFs from TJSC
├── extraction/             ← [2] PDFs → structured Python objects
├── ingestion/          ← [3] parsed decisions → chunks → embeddings → DB
├── db/                 ← [4] SQLAlchemy models + Alembic migrations
├── analytics/          ← [5] judge tendencies + argument win-rates
├── retrieval/          ← [6] hybrid vector + metadata search
├── agent/              ← [7] LangGraph agent that drafts legal documents
├── interface/          ← [8] Chainlit chat UI
└── tests/              ← mirrors the layer structure above
```

## Implementation Phases

| Phase | Scope                                      | Status      |
|-------|--------------------------------------------|-------------|
| 1     | Infrastructure + PDF extraction pipeline   | In progress |
| 2     | Chunking + embeddings + vector search      | Not started |
| 3     | Judge tendency + argument win-rate engine  | Not started |
| 4     | LangGraph RAG agent                        | Not started |
| 5     | Chainlit UI + LangSmith observability      | Not started |
| 6     | Base B — law firm's own past filings       | Not started |

## Knowledge Bases

- **Base A (public)** — TJSC informativos: acórdãos, ementas, teses de julgamento, dispositivos relevantes citados, jurisprudência relevante citada
- **Base B (client)** — law firm's own past filings (contestações, réplicas, recursos) — Phase 6
