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
[2] extraction/     → PDFs → structured Python objects (no DB, no LLM)
        │                  ▲
        │                  └── also parses uploaded intimação PDFs (for agent)
        ▼
[3] ingestion/      → parsed decisions → chunks + embeddings
        │
        ▼
[4] db/
  PostgreSQL + pgvector
  (embeddings + chunks)
        │
        ├──────────────────────┐
        ▼                      ▼
[5] analytics/          [6] retrieval/
  SQL aggregations →      vector search
  judge tendencies +         │
  argument win-rates         │
        └──────────┬──────────┘
                   ▼
            [7] agent/         → LangGraph: drafts legal documents
                   │
                   ▼
            [8] interface/     → Chainlit chat UI
```

## Tech Stack

| Layer          | Technology                          |
|----------------|-------------------------------------|
| Language       | Python 3.12 (uv)                    |
| Orchestration  | LangChain + LangGraph               |
| Vector DB      | PostgreSQL + pgvector               |
| ORM            | SQLAlchemy + Alembic                |
| PDF parsing    | PyMuPDF                             |
| UI             | Chainlit                            |
| Observability  | LangSmith                           |
| Validation     | Pydantic                            |

## Quick Start

```bash
# Install dependencies
uv sync

# Configure .env with your Supabase DATABASE_URL and API keys (see .env.example)

# Run database migrations (use --active on Windows)
uv run --active alembic upgrade head

# Configure embedding provider in .env (see .env.example)
# Supported: openai, huggingface, cohere, gemini

# Ingest all informativo PDFs
uv run --active python -m ingestion.pipeline
```

## Folder Structure

```
cashflux/
├── config.py           ← pydantic-settings singleton (.env, DB URL, embedding config)
├── .env.example        ← template for environment variables
├── .env                ← environment variables (gitignored)
├── alembic.ini         ← Alembic config (async, reads from config.py)
├── data/
│   └── informativos/   ← raw PDFs (gitignored)
├── logs/               ← daily-rotated log files (gitignored)
├── scraper/            ← [1] fetch PDFs from TJSC
├── extraction/         ← [2] PDFs → structured Python objects (no DB, no LLM)
├── ingestion/          ← [3] extract → chunk → embed → store in pgvector
├── db/                 ← [4] PostgreSQL + pgvector (embeddings + chunks)
├── analytics/          ← [5] SQL queries → judge tendencies + argument win-rates
├── retrieval/          ← [6] pgvector semantic search
├── agent/              ← [7] LangGraph agent that drafts legal documents
├── interface/          ← [8] Chainlit chat UI
└── tests/              ← mirrors the layer structure above
```

## Implementation Phases

| Phase | Scope                                                  | Status      |
|-------|----------------------------------------------------|-------------|
| 1     | Infrastructure + PDF extraction pipeline               | Done        |
| 2     | Chunking + embeddings + vector search                  | In progress |
| 3     | Judge tendency + argument win-rate engine (SQL)        | Not started |
| 4     | LangGraph RAG agent                                    | Not started |
| 5     | Chainlit UI + LangSmith observability                  | Not started |
| 6     | Base B — law firm's own past filings                   | Not started |

## Knowledge Bases

- **Base A (public)** — TJSC informativos: acórdãos, ementas, teses de julgamento, dispositivos relevantes citados, jurisprudência relevante citada
- **Base B (client)** — law firm's own past filings (contestações, réplicas, recursos) — Phase 6
