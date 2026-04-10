# interface/

## Purpose
User-facing Chainlit chat application. Lawyers interact with CashFlux here —
currently a conversational assistant for jurisprudence research; future versions
will support intimação PDF upload and draft contestação generation.

## Status
Implemented (MVP). Chainlit chat wired to the LangGraph agent, with Supabase
email/password auth and chat-resume support.

## Consumes from
- `agent/graph.py` — `build_graph()` compiles the LangGraph agent (orchestrator node)
- `agent/llm.py` — provider-agnostic LLM (currently Azure AI Services → Claude Opus 4.6)
- `config.py` — Supabase URL + publishable key for auth

## Produces to
- End user (browser) — streamed chat responses

## Files

### `app.py`
Chainlit entry point. Currently implements:
- `@cl.password_auth_callback` — validates credentials against Supabase Auth via
  `create_client(...).auth.sign_in_with_password(...)`; returns a `cl.User` on success
- `@cl.on_chat_start` — compiles a fresh graph and stores it + `thread_id` in the session
- `@cl.on_chat_resume` — rebuilds the graph and replays the persisted Chainlit thread
  history (`HumanMessage` / `AIMessage`) into LangGraph state via `aupdate_state`,
  since the `MemorySaver` checkpointer is in-memory and lost on server restart
- `@cl.on_message` — streams the graph via `astream_events(version="v2")` and
  forwards `on_chat_model_stream` chunks token-by-token to the UI

**Note:** `sys.path` is patched at the top of the file so that project modules
(`agent/`, `config`, etc.) resolve correctly when Chainlit loads the file from `interface/`.

## Running

```bash
uv run chainlit run interface/app.py -w
```

Use `--port 8001` (or any free port) if 8000 is already in use.

## Notes
- Chainlit's own `DATABASE_URL` env var conflicts with SQLAlchemy's `postgresql+asyncpg://`
  scheme — our DB URL is exposed as `CASHFLUX_DATABASE_URL` instead
- Auth is MVP: Supabase email/password only. Proper multi-user auth is Phase 6.2
- `MemorySaver` persistence is per-process — on restart, graph state is rebuilt from
  Chainlit's own persisted thread history in `on_chat_resume`
- Future: add PDF upload for intimação, expand the graph with query/draft subagents,
  show citations + win-rates
