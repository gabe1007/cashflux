# CashFlux — RAG Jurídico Especializado (TJSC)

## Project Overview

Legal RAG system that drafts contestações/peças processuais using TJSC jurisprudence and the law firm's own past filings. The killer feature is **argument win-rate per judge** — the system recommends arguments with the highest historical success rate for the specific judge handling the case.

## Tech Stack

- **Python 3.12** (uv for package management)
- **LangChain + LangGraph** — orchestration, model abstraction (future switch to open-weight models)
- **PostgreSQL + pgvector** — vector similarity search on chunk embeddings
- **Neo4j** — knowledge graph for structured relationships (judges, decisions, arguments, citations, win-rates)
- **SQLAlchemy + Alembic** — ORM + migrations (PostgreSQL side)
- **PyMuPDF** — PDF text extraction
- **Chainlit** — chat interface (MVP)
- **LangSmith** — observability
- **Pydantic** — data validation + settings

## Architecture Decision: Hybrid DB (Neo4j + pgvector)

The system uses two databases, each for its strength:

- **pgvector (PostgreSQL)** — semantic vector search on chunk embeddings. Handles "find ementas similar to this query" via cosine similarity. Stores: `editions`, `documents`, `chunks` (with VECTOR columns).
- **Neo4j (knowledge graph)** — structured relationships and graph traversals. Handles: judge tendency queries, argument win-rate aggregations, citation networks, and the future Base B overlay. Stores nodes (Judge, Decision, Thesis, Dispositivo, Precedent, Chamber) and their relationships.

**Why hybrid instead of single DB:**
- The killer feature (judge × argument → win-rate) is a graph traversal that gets complex with SQL JOINs as filters multiply (chamber, area, class, time range, cited articles).
- Citation chains (STF ruling → cited by N TJSC decisions → outcomes per judge) are multi-hop queries native to graph DBs.
- Base B (Phase 6) overlays firm filings on the same graph — a natural graph merge operation.
- pgvector remains best-in-class for vector similarity search; Neo4j's vector index is less mature.

**Data flow:**
- `ingestion/` writes to both stores: chunks+embeddings → pgvector, structured relationships → Neo4j
- `retrieval/` queries pgvector for semantic search, enriches results with Neo4j graph context
- `analytics/` queries Neo4j exclusively (graph traversals for win-rates and tendencies)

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
- [ ] `graph/` — Neo4j knowledge graph (planned, not yet implemented)
  - Will store: Judge, Decision, Thesis, Dispositivo, Precedent, Chamber nodes + relationships
  - Queried by `analytics/` and `retrieval/` layers
- [x] `ingestion/` — full pipeline: extract → chunk → embed → store (pgvector)
  - `chunk.py`: section-aware chunking — 3 types: ementa (uses `ementa_secoes` when available), tese, referencia. Sentence-boundary splitting at 5000 chars with 400 char overlap.
  - `embed.py`: provider-agnostic embeddings via LangChain (openai/huggingface/cohere/gemini, configurable via `EMBEDDING_PROVIDER`)
  - `pipeline.py`: orchestrator, idempotent (skips already-ingested PDFs), one transaction per PDF
- [x] Logging — daily-rotated log files in `logs/` (30-day retention) for both scraper and ingestion pipeline
- [ ] Next: write tests for ingestion, run full pipeline on all PDFs, then build retrieval layer (Phase 2.3)

---

## Implementation Roadmap

### Phase 1 — Infrastructure & PDF Extraction
> Goal: parse downloaded PDFs into structured text, set up the database

- [x] **1.1** Project config (`config.py` with pydantic-settings, `.env` support)
- [x] **1.2** Database setup (PostgreSQL + pgvector on Supabase, SQLAlchemy async models, Alembic migrations)
  - Phase 1 tables: `editions`, `documents`, `chunks` (with pgvector VECTOR)
  - Phase 3: structured relationships move to Neo4j knowledge graph (see Phase 2.4)
- [x] **1.3 + 1.4** PDF extraction + metadata (`extraction/` module — PyMuPDF)
  - `InformativosExtractor().extrair(pdf_path) -> list[DecisaoExtraida]`
  - Models in `extraction/models.py`: `DecisaoExtraida`, `AreaJuridica`, `Outcome`, `TesesDeJulgamento`, `EmentaSecao`
  - Internal helpers in `extraction/_internal/`: `text.py`, `areas.py`, `decisions.py`, `patterns.py`
  - Extracts: ementa, relator, orgao_julgador, origem, numero_processo (CNJ), data_julgamento, classe, tipo_decisao
  - Classifies: area_juridica (Civil/Comercial/Público/Criminal/etc.), outcome (StrEnum with 12 values)
  - Enriches: teses_de_julgamento, dispositivos_relevantes, jurisprudencia_relevante, ementa_secoes
  - Results: 1788 decisions from 50 PDFs, 0 errors
- [x] **1.5** Ingestion pipeline (`ingestion/`): extract → chunk → embed → store in PostgreSQL
  - Section-aware chunking via `ingestion/chunk.py`
  - Provider-agnostic embeddings via `ingestion/embed.py` (openai/huggingface/cohere, set `EMBEDDING_PROVIDER` in `.env`)
  - Orchestrator via `ingestion/pipeline.py` (idempotent, per-PDF transactions)

### Phase 2 — Chunking, Embedding & Retrieval
> Goal: make the jurisprudence searchable via semantic similarity

- [x] **2.1** Chunking strategy (`ingestion/chunk.py`) — done in Phase 1.5
- [x] **2.2** Embedding generation (`ingestion/embed.py`) — done in Phase 1.5
- [ ] **2.3** Build retrieval layer
  - Hybrid search: vector similarity (pgvector) + graph context (Neo4j)
  - Test retrieval quality with sample queries
- [ ] **2.4** Neo4j knowledge graph setup
  - Docker container + Python driver (`neo4j` package)
  - Graph schema: Judge, Decision, Thesis, Dispositivo, Precedent, Chamber nodes
  - Relationships: DECIDED, HAS_THESIS, CITES_LAW, CITES_PRECEDENT, BELONGS_TO_CHAMBER, etc.
  - Populate graph from existing extracted data
  - Update `ingestion/pipeline.py` to write to both pgvector and Neo4j

### Phase 3 — Judge Tendency & Argument Win-Rate Engine (Public Data)
> Goal: build structured judge/argument analytics from the Neo4j knowledge graph

From the graph we can traverse per decision:
- **Judge** → decisions → outcomes (tendency profile)
- **Judge** → decisions → theses → outcomes (argument win-rate)
- **Chamber** → decisions → outcomes (chamber patterns)
- **Dispositivo** → cited by decisions → judges → outcomes (which judges favor which legal basis)
- **Precedent** → cited by decisions → outcomes (citation impact)

This enables "judge tendency" analysis WITHOUT client data:
- "Des. João Marcos Buch upholds CDC art. 14 claims 85% of the time"
- "2a Câmara Civil maintains lower court decisions in tributário 70% of the time"
- "Argument X (responsabilidade objetiva) has 90% success in Direito Público chamber"

Client data (Phase 6) would later add the firm's own performance layer on top.

- [ ] **3.1** Argument/thesis classification
  - Classify extracted teses into a taxonomy (LLM-assisted)
  - Store as labeled nodes in Neo4j
- [ ] **3.2** Judge tendency tracking via graph queries
  - Cypher queries: `(j:Judge)-[:DECIDED]->(d:Decision)-[:HAS_THESIS]->(t:Thesis)` + outcome aggregation
  - Calculate win-rate statistics per judge per argument type
- [ ] **3.3** Query interface: "how does judge X tend to rule on topic Y?"

### Phase 4 — RAG Agent (LangGraph)
> Goal: given an intimação, draft a contestação using the best arguments

- [ ] **4.1** LangGraph agent design
  - Nodes: parse intimação → identify fiscal argument → retrieve jurisprudence → select best arguments → draft peça
- [ ] **4.2** Prompt engineering for legal drafting
- [ ] **4.3** Integration with retrieval layer + win-rate engine
- [ ] **4.4** Output structured peça (Pydantic models for legal document sections)

### Phase 5 — Interface & Observability
> Goal: usable product for the law firm

- [ ] **5.1** Chainlit chat interface
- [ ] **5.2** LangSmith tracing integration
- [ ] **5.3** Upload intimação PDF → get draft contestação
- [ ] **5.4** Show argument win-rates and source citations

### Phase 6 — Base B (Client Private Data)
> Goal: incorporate the firm's own past filings

- [ ] **6.1** Ingestion pipeline for firm documents (same pattern as Base A)
- [ ] **6.2** Separate collection/namespace in pgvector for embeddings
- [ ] **6.3** Merge firm filings into Neo4j graph (firm arguments → link to same judges, precedents, dispositivos)
- [ ] **6.4** Blend retrieval from both bases (pgvector semantic + Neo4j graph from both Base A and B)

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
├── db/                     ← [4a] PostgreSQL + pgvector (embeddings + chunk storage)
│   ├── __init__.py         ←   exports Base, Edition, Document, Chunk, get_session
│   ├── models.py           ←   Phase 1: editions, documents, chunks (pgvector VECTOR)
│   ├── connection.py       ←   async engine + async_sessionmaker + get_session()
│   └── migrations/         ←   Alembic async migrations
│
├── graph/                  ← [4b] Neo4j knowledge graph (structured relationships)
│   ├── connection.py       ←   Neo4j driver + session factory
│   ├── schema.py           ←   node/relationship type definitions + constraints
│   ├── queries.py          ←   reusable Cypher query templates
│   └── populate.py         ←   bulk-load extracted data into the graph
│
├── analytics/              ← [5] Neo4j graph → judge tendencies + argument win-rates
│   ├── judge_tendencies.py
│   ├── argument_winrate.py
│   └── query.py
│
├── retrieval/              ← [6] pgvector semantic search + Neo4j graph context
│   ├── search.py
│   └── reranker.py
│
├── agent/                  ← [7] LangGraph agent — drafts legal documents
│   ├── graph.py
│   ├── nodes.py
│   ├── prompts.py
│   └── schemas.py
│
├── interface/              ← [8] Chainlit chat UI
│   └── app.py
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
