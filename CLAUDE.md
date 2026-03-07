# CashFlux — RAG Jurídico Especializado (TJSC)

## Project Overview

Legal RAG system that drafts contestações/peças processuais using TJSC jurisprudence and the law firm's own past filings. The killer feature is **argument win-rate per judge** — the system recommends arguments with the highest historical success rate for the specific judge handling the case.

## Tech Stack

- **Python 3.12** (uv for package management)
- **LangChain + LangGraph** — orchestration, model abstraction (future switch to open-weight models)
- **PostgreSQL + pgvector** — single DB for structured data + vector search
- **SQLAlchemy + Alembic** — ORM + migrations
- **PyMuPDF** — PDF text extraction
- **Chainlit** — chat interface (MVP)
- **LangSmith** — observability
- **Pydantic** — data validation + settings

## Knowledge Bases

- **Base A (public)** — TJSC jurisprudence: acórdãos, ementas, informativos — IMPLEMENTING FIRST
- **Base B (client)** — law firm's own past filings (contestações, réplicas, recursos) — LATER

## Current State

- [x] Scraper downloads TJSC informativo PDFs (`scraper/tjsc_informativos.py`)
- [x] ~50 PDFs stored in `data/informativos/` (gitignored)
- [x] `extraction/` — full extraction module, 1842 decisions from 50 PDFs with 0 errors
  - **API**: `InformativosExtractor().extrair(pdf_path) -> list[DecisaoExtraida]`
  - **Models** (`extraction/models.py`): `DecisaoExtraida`, `AreaJuridica` (StrEnum), `Outcome` (StrEnum), `TesesDeJulgamento`, `EmentaSecao`
  - **Fields**: ementa, relator, orgao_julgador, origem, numero_processo, data_julgamento, classe, area_juridica, outcome, teses_de_julgamento, dispositivos_relevantes, jurisprudencia_relevante, ementa_secoes, tipo_decisao, texto_raw
  - **Internals** (`extraction/_internal/`): `text.py` (PDF text extraction + cleaning), `areas.py` (section→area mapping), `decisions.py` (block splitting + parsing), `patterns.py` (regex constants)
- [ ] Next: `config.py` (1.1) → `db/` setup (1.2) → `ingestion/` pipeline (1.5)

---

## Implementation Roadmap

### Phase 1 — Infrastructure & PDF Extraction
> Goal: parse downloaded PDFs into structured text, set up the database

- [ ] **1.1** Project config (`config.py` with pydantic-settings, .env support)
- [ ] **1.2** Database setup (PostgreSQL + pgvector, SQLAlchemy models, Alembic migrations)
  - Tables: `editions`, `documents`, `chunks`, `judges`, `arguments`, `argument_outcomes`
- [x] **1.3 + 1.4** PDF extraction + metadata (`extraction/` module — PyMuPDF)
  - `InformativosExtractor().extrair(pdf_path) -> list[DecisaoExtraida]`
  - Models in `extraction/models.py`: `DecisaoExtraida`, `AreaJuridica`, `Outcome`, `TesesDeJulgamento`, `EmentaSecao`
  - Internal helpers in `extraction/_internal/`: `text.py`, `areas.py`, `decisions.py`, `patterns.py`
  - Extracts: ementa, relator, orgao_julgador, origem, numero_processo (CNJ), data_julgamento, classe, tipo_decisao
  - Classifies: area_juridica (Civil/Comercial/Público/Criminal/etc.), outcome (StrEnum with 12 values)
  - Enriches: teses_de_julgamento, dispositivos_relevantes, jurisprudencia_relevante, ementa_secoes
  - Results: 1842 decisions from 50 PDFs, 0 errors
- [ ] **1.5** Store extracted documents + metadata in PostgreSQL

### Phase 2 — Chunking & Embedding
> Goal: make the jurisprudence searchable via semantic similarity

- [ ] **2.1** Chunking strategy (`ingestion/chunk.py`)
  - Semantic chunks respecting legal document structure
  - Preserve metadata linkage to parent document
- [ ] **2.2** Embedding generation
  - Choose embedding model (via LangChain for portability)
  - Generate and store embeddings in pgvector
- [ ] **2.3** Build retrieval layer
  - Hybrid search: vector similarity + metadata filters (judge, outcome, topic)
  - Test retrieval quality with sample queries

### Phase 3 — Judge Tendency & Argument Win-Rate Engine (Public Data)
> Goal: build structured judge/argument analytics from TJSC informativos alone

From public informativos we can extract per decision:
- **Relator** (judge/desembargador name)
- **Órgão Julgador** (chamber)
- **Outcome** (procedente/improcedente, provido/desprovido)
- **Tese de Julgamento** (legal theses/arguments)
- **Legal area** (Civil, Comercial, Público, Criminal)
- **Case class** (Apelação, Agravo, Ação Rescisória, etc.)

This enables "judge tendency" analysis WITHOUT client data:
- "Des. João Marcos Buch upholds CDC art. 14 claims 85% of the time"
- "2a Câmara Civil maintains lower court decisions in tributário 70% of the time"
- "Argument X (responsabilidade objetiva) has 90% success in Direito Público chamber"

Client data (Phase 6) would later add the firm's own performance layer on top.

- [ ] **3.1** Argument/thesis extraction from documents
  - Parse "Tese de Julgamento" sections from each decision
  - Classify arguments into a taxonomy (LLM-assisted)
- [ ] **3.2** Judge tendency tracking
  - Populate `judge_tendencies` table: judge × argument × area × outcome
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
- [ ] **6.2** Separate collection/namespace in pgvector
- [ ] **6.3** Blend retrieval from both bases

---

## Project Structure

```
cashflux/
├── CLAUDE.md               ← this file
├── README.md               ← project overview + data flow diagram
├── pyproject.toml
├── config.py               ← pydantic-settings (consumed by all layers)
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
│   ├── chunk.py            ←   structured text → semantic chunks
│   ├── embed.py            ←   chunks → embeddings → pgvector
│   └── pipeline.py         ←   orchestrates extraction→chunk→embed→store
│
├── db/                     ← [4] shared persistence (SQLAlchemy + Alembic)
│   ├── models.py           ←   editions, documents, chunks, judges, arguments, outcomes
│   ├── connection.py       ←   engine + session factory
│   └── migrations/         ←   Alembic migration scripts
│
├── analytics/              ← [5] DB → judge tendencies + argument win-rates
│   ├── judge_tendencies.py
│   ├── argument_winrate.py
│   └── query.py
│
├── retrieval/              ← [6] DB/pgvector → hybrid semantic + metadata search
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
