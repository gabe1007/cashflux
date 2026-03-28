# interface/

## Purpose
User-facing Chainlit chat application. Lawyers interact with CashFlux here —
currently a conversational assistant for jurisprudence research; future versions
will support intimação PDF upload and draft contestação generation.

## Status
Implemented (MVP). Basic chat with conversation history running via Chainlit + LangChain LCEL.

## Consumes from
- `agent/llm.py` — provider-agnostic LLM (currently Azure AI Services → Claude Opus 4.6)

## Produces to
- End user (browser) — streamed chat responses

## Files

### `app.py`
Chainlit entry point. Currently implements:
- `@cl.on_chat_start` — initializes a `RunnableWithMessageHistory` chain per session:
  `ChatPromptTemplate (system + history + question) | LLM | StrOutputParser`
- `@cl.on_message` — streams the chain response token-by-token via `astream`
- In-memory conversation history per session (`InMemoryChatMessageHistory`)
- System prompt in Portuguese, scoped to TJSC jurisprudence assistant

**Note:** `sys.path` is patched at the top of the file so that project modules
(`agent/`, `config`, etc.) resolve correctly when Chainlit loads the file from `interface/`.

## Running

```bash
uv run chainlit run interface/app.py -w
```

Use `--port 8001` (or any free port) if 8000 is already in use.

## Notes
- `cl.LangchainCallbackHandler` is intentionally NOT used — it requires the full
  `langchain` package (not just `langchain-core`) and provides no benefit for a simple chain
- Chainlit's own `DATABASE_URL` env var conflicts with SQLAlchemy's `postgresql+asyncpg://`
  scheme — our DB URL is exposed as `CASHFLUX_DATABASE_URL` instead
- Future: add PDF upload for intimação, wire in LangGraph agent, show citations + win-rates
