# CashFlux — RAG Jurídico Especializado (TJSC)

## Project Overview

Legal RAG system that drafts contestações/peças processuais using TJSC jurisprudence and the law firm's own past filings. The killer feature is **argument win-rate per judge** — the system recommends arguments with the highest historical success rate for the specific judge handling the case.

## Tech Stack

- **Python 3.12** (uv for package management)
- **LangChain + LangGraph** — orchestration, model abstraction (future switch to open-weight models)
- **PostgreSQL + pgvector** — vector similarity search on chunk embeddings
- **SQLAlchemy + Alembic** — ORM + migrations
- **PyMuPDF** — PDF text extraction
- **Chainlit** — chat interface (MVP)
- **LangSmith** — observability
- **Pydantic** — data validation + settings

## Database: PostgreSQL + pgvector

Single database handling both storage and vector search:

- **pgvector (PostgreSQL on Supabase)** — semantic vector search on chunk embeddings. Handles "find ementas similar to this query" via cosine similarity. Stores: `editions`, `documents`, `chunks` (with VECTOR columns).

**Data flow:**
- `ingestion/` writes chunks + embeddings → pgvector
- `retrieval/` queries pgvector for semantic search
- `analytics/` queries PostgreSQL for judge tendency aggregations (SQL GROUP BY)

## Knowledge Bases

- **Base A (public)** — TJSC jurisprudence: acórdãos, ementas, informativos — IMPLEMENTING FIRST
- **Base B (client)** — law firm's own past filings (contestações, réplicas, recursos) — LATER

## Current State

- [x] Scraper downloads TJSC informativo PDFs (`scraper/tjsc_informativos.py`)
- [x] ~50 PDFs stored in `data/informativos/` (gitignored)
- [x] `extraction/` — full extraction module, 1788 decisions from 50 PDFs with 0 errors
  - **API**: `InformativosExtractor().extrair(pdf_path) -> list[DecisaoExtraida]`
  - **Models** (`extraction/models.py`): `DecisaoExtraida`, `AreaJuridica` (StrEnum), `Outcome` (StrEnum), `TesesDeJulgamento`, `EmentaSecao`
  - **Fields**: ementa, relator, orgao_julgador, origem, numero_processo, data_julgamento, classe, area_juridica, outcome, teses_de_julgamento, dispositivos_relevantes, jurisprudencia_relevante, ementa_secoes, tipo_decisao, texto_raw
  - **Internals** (`extraction/_internal/`): `text.py` (PDF text extraction + cleaning), `areas.py` (section→area mapping), `decisions.py` (block splitting + parsing), `patterns.py` (regex constants)
- [x] `config.py` — pydantic-settings singleton (database URL, embedding config, chunk sizes)
- [x] `db/` — PostgreSQL + pgvector (Supabase), async SQLAlchemy models, Alembic migrations
  - **Tables (Phase 1)**: `editions`, `documents`, `chunks` (with pgvector VECTOR(1536))
  - **Connection**: async engine + `get_session()` context manager (ssl=False for Supabase)
  - **Hosting**: Supabase PostgreSQL (replaced local Docker pgvector)

- [x] `ingestion/` — full pipeline: extract → chunk → embed → store (pgvector)
  - `chunk.py`: section-aware chunking — 3 types: ementa (uses `ementa_secoes` when available), tese, referencia. Sentence-boundary splitting at 5000 chars with 400 char overlap.
  - `embed.py`: provider-agnostic embeddings via LangChain (openai/huggingface/cohere/gemini, configurable via `EMBEDDING_PROVIDER`)
  - `pipeline.py`: orchestrator, idempotent (skips already-ingested PDFs), one transaction per PDF
- [x] Logging — daily-rotated log files in `logs/` (30-day retention) for both scraper and ingestion pipeline
- [x] `agent/llm.py` — provider-agnostic LLM factory (`azure_foundry` | `anthropic` | `openai`)
- [x] `agent/schemas.py` — `AgentState` TypedDict with `add_messages` reducer
- [x] `agent/prompts.py` — `ORCHESTRATOR_PROMPT`, `QUERY_AGENT_PROMPT`, `DRAFT_AGENT_PROMPT`
- [x] `agent/graph.py` — LangGraph `StateGraph` with `orchestrator_node`, compiled with `MemorySaver` checkpointer; exposes `build_graph()`
- [x] `interface/app.py` — Chainlit chat UI wired to LangGraph (`astream_events` v2), Supabase email/password auth, `on_chat_resume` rebuilds graph state from Chainlit thread history

---

## Implementation Roadmap

### Phase 1 — Infrastructure & Ingestion ✅
> Goal: parse PDFs into structured text, embed and store in PostgreSQL

- [x] `config.py` — pydantic-settings singleton
- [x] `db/` — PostgreSQL + pgvector on Supabase, async SQLAlchemy models, Alembic migrations
- [x] `extraction/` — 1788 decisions from 50 PDFs, 0 errors
- [x] `ingestion/` — section-aware chunking, provider-agnostic embeddings, idempotent pipeline

### Phase 2 — Interface & LLM Foundation ✅
> Goal: working chat UI connected to the LLM, ready to iterate

- [x] **2.1** `agent/llm.py` — provider-agnostic LLM factory (azure_foundry / anthropic / openai)
- [x] **2.2** `interface/app.py` — Chainlit chat, streaming, conversation history per session
- [ ] **2.3** Chainlit customization — branding, layout, system prompt tuning

### Phase 3 — Agent Skeleton & Skills Architecture
> Goal: LangGraph agent with intent routing; skills loaded on demand

- [x] **3.1** `agent/schemas.py` — `AgentState` TypedDict with `add_messages` reducer
- [x] **3.2** `agent/graph.py` — LangGraph `StateGraph` with orchestrator as entry node (MemorySaver checkpointer)
- [x] **3.3** `agent/prompts.py` — `ORCHESTRATOR_PROMPT` clarifies intent and routes to query/draft subagents
- [ ] **3.4** Query subagent subgraph — retrieval + analytics tools
- [ ] **3.5** Draft subagent subgraph — retrieval + ranking + drafting tools
- [ ] **3.6** System prompt engineering — few-shot examples for intent routing

### Phase 4 — Query Skill
> Goal: agent can answer jurisprudence and judge tendency questions from real DB data

- [ ] **4.1** `retrieval/search.py` — pgvector cosine similarity search with metadata filters
  - Built to spec from real agent queries, not upfront guesses
- [ ] **4.2** `analytics/judge_tendencies.py` — SQL GROUP BY: judge × area × outcome
- [ ] **4.3** `analytics/argument_winrate.py` — win-rate stats per judge per argument category
  - Requires thesis classification (LLM-assisted clustering of the 708 extracted teses)
- [ ] **4.4** Wire query skill into agent — search + analytics as LangGraph tools
- [ ] **4.5** Validate with real queries typed into Chainlit

### Phase 5 — Draft Skill
> Goal: given an intimação, draft a contestação using best arguments for the judge

- [ ] **5.1** `extraction/intimacoes.py` — uploaded intimação PDF → `IntimacaoExtraida`
- [ ] **5.2** Draft nodes: parse intimação → identify judge + area → retrieve jurisprudence → rank arguments → draft peça
- [ ] **5.3** `agent/prompts.py` — prompt templates for each draft node
- [ ] **5.4** `agent/schemas.py` (extend) — `PecaProcessual`, `ArgumentoCitado` output models
- [ ] **5.5** Chainlit: PDF upload → streamed draft with citations and win-rate annotations

### Phase 6 — Observability & Polish
> Goal: production-ready for the law firm

- [ ] **6.1** LangSmith tracing integration
- [ ] **6.2** Chainlit auth + multi-user support
- [ ] **6.3** Persistent conversation history (replace in-memory with DB-backed)

### Phase 7 — Base B (Client Private Data)
> Goal: incorporate the firm's own past filings

- [ ] **7.1** Ingestion pipeline for firm documents (same pattern as Base A)
- [ ] **7.2** Separate pgvector namespace for client embeddings
- [ ] **7.3** Blend retrieval from Base A + Base B in query and draft skills

---

## Project Structure

```
cashflux/
├── CLAUDE.md               ← this file
├── README.md               ← project overview + data flow diagram
├── pyproject.toml
├── config.py               ← pydantic-settings singleton (DB URL, embedding config, chunk sizes)
├── .env.example            ← template for environment variables
├── alembic.ini             ← Alembic configuration (async, uses config.py)
├── main.py
├── data/
│   └── informativos/       ← downloaded PDFs (gitignored)
│
├── scraper/                ← [1] fetch PDFs from TJSC (done)
│   └── tjsc_informativos.py
│
├── extraction/                 ← [2] PDFs → structured Python objects (no DB, no LLM)
│   ├── __init__.py         ←   public API exports
│   ├── models.py           ←   DecisaoExtraida, AreaJuridica, Outcome, TesesDeJulgamento, EmentaSecao
│   ├── informativos.py     ←   InformativosExtractor — TJSC informativo PDF → DecisaoExtraida list
│   ├── intimacoes.py       ←   (planned) uploaded intimação PDF → IntimacaoExtraida model
│   └── _internal/          ←   private helpers (text extraction, area mapping, decision parsing, regex patterns)
│       ├── text.py         ←   extrair_texto_pdf, limpar_texto, dividir_secoes
│       ├── areas.py        ←   construir_mapa_areas (section headers → AreaJuridica)
│       ├── decisions.py    ←   dividir_decisoes, parsear_decisao
│       └── patterns.py     ←   compiled regex constants
│
├── ingestion/              ← [3] parsed decisions → chunks → embeddings → DB
│   ├── __init__.py
│   ├── chunk.py            ←   DecisaoExtraida → semantic ChunkResult list (section-aware)
│   ├── embed.py            ←   chunks → embeddings via LangChain (openai/huggingface/cohere)
│   └── pipeline.py         ←   orchestrates extract→chunk→embed→store (idempotent, per-PDF tx)
│
├── db/                     ← [4] PostgreSQL + pgvector (embeddings + chunk storage)
│   ├── __init__.py         ←   exports Base, Edition, Document, Chunk, get_session
│   ├── models.py           ←   Phase 1: editions, documents, chunks (pgvector VECTOR)
│   ├── connection.py       ←   async engine + async_sessionmaker + get_session()
│   └── migrations/         ←   Alembic async migrations
│
├── analytics/              ← [5] SQL queries → judge tendencies + argument win-rates
│   ├── judge_tendencies.py
│   ├── argument_winrate.py
│   └── query.py
│
├── retrieval/              ← [6] pgvector semantic search
│   ├── search.py
│   └── reranker.py
│
├── agent/                  ← [7] LangGraph agent — drafts legal documents
│   ├── __init__.py
│   ├── llm.py              ←   provider-agnostic LLM factory (azure_foundry/anthropic/openai)
│   ├── graph.py            ←   (planned) LangGraph StateGraph
│   ├── nodes.py            ←   (planned) one async function per graph node
│   ├── prompts.py          ←   (planned) prompt templates per node
│   └── schemas.py          ←   (planned) AgentState, PecaProcessual, ArgumentoCitado
│
├── interface/              ← [8] Chainlit chat UI
│   └── app.py              ←   streaming chat, in-memory history, TJSC system prompt
│
└── tests/
    ├── ingestion/
    ├── analytics/
    ├── retrieval/
    └── agent/
```

Each folder contains a `{folder}.md` file documenting its purpose, data flow,
and the responsibility of each planned file. Read those before implementing.

## Conventions

- All code in Python, async where beneficial
- Use `uv` for dependency management (`uv add`, `uv run`)
- Pydantic models for all data structures
- Type hints everywhere
- Keep modules focused — one responsibility per file

## Documentation

Each folder has a `{folder}.md` file (e.g. `ingestion/ingestion.md`) that documents:
- **Purpose** — what this layer does
- **Consumes from / Produces to** — data flow in and out
- **Files** — each planned file with its responsibility

Update the `.md` file when you add, rename, or repurpose a file in that folder.
Do not create Python stub files — use the `.md` as the spec until implementation begins.

## Data Structure: TJSC Informativos

Each PDF informativo (e.g. `informativo-157-*.pdf`) contains:

1. **Section I - SUMA**: numbered summaries (1-39+) organized by chamber/court
2. **Section II - DECISÕES**: full ementas for each numbered entry, with structured metadata

Each decision in Section II contains:
```
[number]. EMENTA: [full ementa text in caps]
Processo: [case number] (Acórdão/Decisão Monocrática/Sentença)
Relator: Des./Desa. [name]
Origem: [comarca]
Órgão Julgador: [chamber name]
Data de Julgamento: [date]
Classe: [case type]
```

Chambers are organized under headers:
- Órgão Especial
- Grupo de Câmaras de Direito Civil / Comercial / Público
- Câmaras de Direito Civil / Comercial / Público
- Câmaras Criminais
- Turmas de Recursos
- Sentenças / Decisões 1º Grau

Many ementas include a "Tese de Julgamento" section with numbered legal theses.
Some also include "Dispositivos relevantes citados" and "Jurisprudência relevante citada".

## Session Log

- **Session 1**: Project setup, scraper working, defined roadmap. Next: start Phase 1.
- **Session 2**: Created full folder structure. Added `{folder}.md` docs for all layers. Updated README.md. Next: implement Phase 1 (config.py + DB models + ingestion pipeline).
- **Session 3**: Implemented `extraction/informativos.py` — full PDF extraction pipeline. 1842 decisions from 50 PDFs, 0 errors. Next: config.py + DB models (Phase 1.1–1.2) then ingestion pipeline (Phase 1.5).
- **Session 4**: Refactored extraction into modular structure: `models.py` (domain types), `_internal/` (text.py, areas.py, decisions.py, patterns.py), `informativos.py` (orchestrator class `InformativosExtractor`). Updated CLAUDE.md. Next: implement config.py (1.1), db/ setup (1.2), ingestion pipeline (1.5).
- **Session 5**: Implemented Phases 1.1, 1.2, 1.5, 2.1, 2.2. Created `config.py` (pydantic-settings), `docker-compose.yml` (pgvector/pg16), `db/` layer (async SQLAlchemy models: editions, documents, chunks with VECTOR(1536); Alembic async migrations), `ingestion/` pipeline (section-aware chunking, LangChain OpenAI embeddings, idempotent orchestrator). All dependencies installed, DB running, migration applied. Next: write tests for ingestion/chunk.py, run full pipeline, build retrieval layer (Phase 2.3).
- **Session 6**: Architecture decision — adopt **Neo4j + pgvector hybrid**. Analyzed extracted data (1788 decisions, 71 judges, 708 teses, 1186 dispositivos, 976 jurisprudência citations). The graph density and multi-hop query needs (judge × argument × area → win-rate, citation chains, Base B overlay) justify a dedicated graph DB. pgvector stays for semantic vector search; Neo4j handles structured relationships and analytics. Added `graph/` layer to project structure. Updated all `.md` docs. Next: write tests for ingestion, run full pipeline, then implement `graph/` layer (Phase 2.4).
- **Session 7**: Code review and polish. Added Gemini embedding support (`langchain-google-genai`). Replaced all `print()` in scraper with `logging`. Added daily-rotated log files (`TimedRotatingFileHandler`, 30-day retention) to both scraper and ingestion pipeline (`logs/scraper.log`, `logs/ingestion.log`). Fixed `_split_text` bug (int/str comparison on overlap guard). Updated chunk defaults to 5000 chars / 400 overlap to keep most ementas whole. Switched to relative imports in `ingestion/`. Updated `ingestion.md`, `scraper.md`, README, CLAUDE.md. Next: write tests for ingestion, run full pipeline, then implement `graph/` layer (Phase 2.4).
- **Session 8**: Migrated from local Docker PostgreSQL to **Supabase**. Updated `db/connection.py` (SSL config for Supabase), removed `docker-compose.yml`, added `.env` to `.gitignore`, regenerated Alembic migration for fresh Supabase DB. Note: WSL cannot reach Supabase (network unreachable) — use `uv run --active` on Windows instead. Updated all `.md` docs.
- **Session 9**: **Removed Neo4j**. After testing graph queries against ~1800 decisions, citation node density was too low for Neo4j to provide value over SQL — dispositivos/precedents/theses were nearly all unique per decision. Deleted `graph/` layer, removed `neo4j` dependency, removed Neo4j settings from `config.py`. Judge tendency and win-rate analytics will use SQL GROUP BY on the `documents` table instead. Neo4j may be revisited if/when LLM-assisted thesis clustering (Phase 3.1) creates dense shared argument nodes.
- **Session 10**: Architecture rethink + Chainlit MVP live. Decided to skip Phase 2.3 (retrieval) and Phase 3 (analytics) for now — both are agent-driven and their APIs should be designed top-down once we know what the agent needs. Installed Chainlit (`uv add chainlit`), `langchain-anthropic`. Created `agent/llm.py` — provider-agnostic LLM factory (`azure_foundry` | `anthropic` | `openai`) mirroring `embed.py` pattern. Created `interface/app.py` — Chainlit chat UI with streaming, in-memory conversation history, Portuguese system prompt. Renamed `DATABASE_URL` → `CASHFLUX_DATABASE_URL` to avoid conflict with Chainlit's own data layer. **Chainlit is now running** at localhost:8001 with Claude Opus 4.6 via Azure AI Services. Next: iterate on the agent by typing real queries into the interface.
- **Session 11**: Agent skeleton (Phase 3.1–3.3) + Supabase auth. Added `langgraph` and `supabase` dependencies. Created `agent/schemas.py` (`AgentState` TypedDict with `add_messages` reducer), `agent/prompts.py` (`ORCHESTRATOR_PROMPT`, `QUERY_AGENT_PROMPT`, `DRAFT_AGENT_PROMPT`), and `agent/graph.py` (`StateGraph` with a single `orchestrator_node`, compiled with `MemorySaver` checkpointer; exposed as `build_graph()`). Rewired `interface/app.py`: dropped the LCEL `RunnableWithMessageHistory` chain, now drives the LangGraph via `astream_events(version="v2")` filtering on `on_chat_model_stream`. Added `@cl.password_auth_callback` that validates credentials against Supabase Auth (`sign_in_with_password`), and `@cl.on_chat_resume` that replays Chainlit's persisted thread history into LangGraph state (since `MemorySaver` is in-memory and lost on restart). Added `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `CASHFLUX_USER`, `CASHFLUX_PASSWORD` to `config.py`. Next: implement query subagent subgraph (Phase 3.4) once the orchestrator's routing behavior is validated against real queries.
