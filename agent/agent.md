# agent/

## Status
Partially implemented. `llm.py` is done (provider-agnostic LLM factory).
LangGraph graph, nodes, prompts, and schemas are planned — not yet implemented.

## Purpose
LangGraph-powered agent that takes an intimação as input and drafts a contestação
(or other peça processual) as output. Orchestrates retrieval (pgvector) and
analytics (SQL) to select the best arguments for the specific judge handling the case.

## Consumes from
- `extraction/intimacoes.py` — structured `IntimacaoExtraida` from the uploaded PDF
- `retrieval/` — relevant jurisprudence chunks (pgvector semantic search)
- `analytics/` — judge tendency profile + argument win-rates (SQL queries)
- `config.py` — LLM model settings

## Produces to
- `interface/` — structured draft document + argument citations + win-rate explanations

## Graph Flow

```
[parse_intimacao]          ←── extraction/intimacoes.py
      │
      ▼
[identify_judge_and_area]  ←── db/ (normalize judge name, get profile)
      │
      ▼
[retrieve_jurisprudence]   ←── retrieval/search.py (pgvector)
      │
      ▼
[rank_arguments]           ←── analytics/query.py (win-rates)
      │
      ▼
[draft_peca]
      │
      ▼
[format_output]
```

## Files

### `graph.py`
Defines the LangGraph `StateGraph`: wires nodes together, sets entry/exit points,
and handles conditional edges (e.g., retry if retrieval returns too few results).

### `nodes.py`
One async function per graph node:
- `parse_intimacao` — calls `extraction/intimacoes.py` to extract case facts, legal area, and judge name
- `identify_judge_and_area` — normalizes judge name against known judges in the DB
- `retrieve_jurisprudence` — calls `retrieval/search.py` with filters from parsed intimação
- `rank_arguments` — calls `analytics/query.py` to score and sort arguments by win-rate
- `draft_peca` — LLM call that writes the full peça using retrieved jurisprudence
- `format_output` — structures the output into a `PecaProcessual` Pydantic model

### `prompts.py`
Prompt templates for each LLM-powered node. Kept separate from node logic
to make iteration and A/B testing easier.

### `schemas.py`
Pydantic output models for the agent's structured output:
- `PecaProcessual` — full legal document with sections (qualificação, dos fatos, do direito, pedidos)
- `ArgumentoCitado` — a single argument with source jurisprudence and win-rate
- `AgentState` — LangGraph state shared across all nodes

## Files (implemented)

### `llm.py`
Provider-agnostic LLM factory. `get_llm()` singleton that routes to the correct
LangChain chat model based on `LLM_PROVIDER` in `.env`.

Supported providers:
- `azure_foundry` — `ChatAnthropic` pointed at Azure AI Services reverse proxy
  (`ANTHROPIC_REVERSE_PROXY` + `ANTHROPIC_API_KEY`)
- `anthropic` — `ChatAnthropic` via direct Anthropic API
- `openai` — `ChatOpenAI` via direct OpenAI API

All providers use `streaming=True`. Same singleton + factory pattern as `ingestion/embed.py`.

## Notes
- LLM provider and model are configured in `config.py` (`LLM_PROVIDER`, `LLM_MODEL`)
- LangSmith tracing is enabled automatically when `LANGSMITH_API_KEY` is set
- The agent is stateless between calls — conversation history is managed by `interface/`
