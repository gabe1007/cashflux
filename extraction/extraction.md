# extraction/

## Purpose
Transforms raw PDF bytes into structured Python objects — text, metadata, and document
sections. This layer has no knowledge of the database or ingestion pipeline; it only
understands document formats.

Kept separate from `ingestion/` so that both the ingestion pipeline and the agent
can extract from documents without duplication.

## Consumes from
- `data/informativos/` — TJSC informativo PDFs (via `ingestion/pipeline.py`)
- User-uploaded files — intimação PDFs (via `agent/nodes.py`)

## Produces to
- `ingestion/` — structured decisions ready for chunking and embedding
- `agent/` — extracted intimação with facts, legal area, and judge name

## Files

### `informativos.py`
Extracts structured data from TJSC informativo PDFs. Handles the two-section structure:
- **Section I – SUMA**: extracts numbered summaries organized by chamber
- **Section II – DECISÕES**: extracts individual decisions with full ementa text
  and structured metadata fields:
  - Relator (Des./Desa. name)
  - Órgão Julgador (chamber)
  - Origem (comarca)
  - Data de Julgamento
  - Classe (Apelação, Agravo, Ação Rescisória, etc.)
  - Processo number
  - Outcome (procedente/improcedente, provido/desprovido — from ementa)
  - Legal area (Civil, Comercial, Público, Criminal — from section headers)
  - Tese de Julgamento (numbered legal theses, when present)
  - Dispositivos relevantes citados (law articles cited, when present)
  - Jurisprudência relevante citada (precedent citations, when present)
  - Ementa sub-sections (I. CASO EM EXAME, II. QUESTÃO, etc., when present)

Returns a list of `DecisaoExtraida` Pydantic models, one per decision.

### `intimacoes.py`
Extracts structured data from intimação PDFs uploaded by the user via the Chainlit interface.
Extracts:
- Case facts (dos fatos section)
- Claimed legal basis (fundamentos)
- Requested relief (pedidos)
- Judge name (when present in the document)
- Case number and class

Returns an `IntimacaoExtraida` Pydantic model consumed by `agent/nodes.py`.

## Notes
- Both files use PyMuPDF for text extraction
- All output types are Pydantic models — no raw dicts passed between layers
- Extraction is deterministic and stateless — no DB access, no LLM calls
