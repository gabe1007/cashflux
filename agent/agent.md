# agent/

## Purpose
LangGraph-powered agent that takes an intimação as input and drafts a contestação
(or other peça processual) as output. Orchestrates retrieval (pgvector + Neo4j)
and analytics (Neo4j graph) to select the best arguments for the specific judge
handling the case.

## Consumes from
- `extraction/intimacoes.py` — structured `IntimacaoExtraida` from the uploaded PDF
- `retrieval/` — relevant jurisprudence chunks (pgvector semantic + Neo4j graph context)
- `analytics/` — judge tendency profile + argument win-rates (Neo4j graph queries)
- `config.py` — LLM model settings

## Produces to
- `interface/` — structured draft document + argument citations + win-rate explanations

## Graph Flow

```
[parse_intimacao]          ←── extraction/intimacoes.py
      │
      ▼
[identify_judge_and_area]  ←── graph/ (Neo4j: normalize judge name, get profile)
      │
      ▼
[retrieve_jurisprudence]   ←── retrieval/search.py (pgvector + Neo4j context)
      │
      ▼
[rank_arguments]           ←── analytics/query.py (Neo4j: win-rates)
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
- `identify_judge_and_area` — normalizes judge name against Neo4j `Judge` nodes
- `retrieve_jurisprudence` — calls `retrieval/search.py` with filters from parsed intimação
- `rank_arguments` — calls `analytics/query.py` to score and sort arguments by win-rate (Neo4j)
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

## Notes
- LLM model is configured in `config.py` (defaults to Claude; can switch to open-weight)
- LangSmith tracing is enabled automatically when `LANGSMITH_API_KEY` is set
- The agent is stateless between calls — conversation history is managed by `interface/`
