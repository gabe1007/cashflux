# agent/

## Status
Skeleton implemented. `llm.py`, `graph.py`, `prompts.py`, and `schemas.py` are done.
Current graph has a single **orchestrator** node that handles conversation and will
later route to specialised query / draft subagents (not yet implemented).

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

## Graph Flow (current)

```
        START
          │
          ▼
   [orchestrator]   ←── clarifies intent, will route to query/draft subagents
          │
          ▼
         END
```

Planned expansion: the orchestrator will route to a **query subagent**
(jurisprudence search + judge tendencies) or a **draft subagent**
(retrieve → rank → draft peça), each with their own tool-enabled subgraphs.

## Files (implemented)

### `graph.py`
Defines the LangGraph `StateGraph` and exposes `build_graph()` which compiles
the graph with a `MemorySaver` checkpointer so conversation history persists
across turns within the same `thread_id` (one per Chainlit session).

Currently contains a single `orchestrator_node` that prepends
`ORCHESTRATOR_PROMPT` to `state["messages"]` and calls the shared LLM.

### `prompts.py`
System prompts for each agent in the orchestration graph:
- `ORCHESTRATOR_PROMPT` — clarifies intent and routes to the correct subagent
- `QUERY_AGENT_PROMPT` — jurisprudence research specialist (subagent, planned)
- `DRAFT_AGENT_PROMPT` — peça drafting specialist (subagent, planned)

### `schemas.py`
`AgentState` — `TypedDict` with `messages: Annotated[list[BaseMessage], add_messages]`
so each node only returns the new messages it produces and LangGraph merges them.

Planned (not yet added): `PecaProcessual`, `ArgumentoCitado` Pydantic output models.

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
