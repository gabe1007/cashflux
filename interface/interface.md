# interface/

## Purpose
User-facing Chainlit chat application. Lawyers interact with CashFlux here:
upload an intimação PDF and receive a draft contestação with argument citations
and win-rate explanations.

## Consumes from
- `agent/` — runs the LangGraph agent and streams the response
- `analytics/` — displays judge tendency profile alongside the draft

## Produces to
- End user (browser) — rendered chat UI with draft document and citations

## Files

### `app.py`
Chainlit application entry point.
Key interactions:
- **Upload intimação** — user uploads a PDF; text is extracted and passed to the agent
- **Stream draft** — agent response is streamed token-by-token to the chat
- **Show citations** — each argument in the draft links to its source jurisprudence
- **Show win-rates** — displays win-rate stats for each argument relative to the judge
- **Conversation history** — maintains context across follow-up messages (e.g., "make this argument stronger")

## Running

```bash
uv run chainlit run interface/app.py
```

## Notes
- Chainlit handles auth, session management, and file uploads out of the box
- For MVP, single-user mode is sufficient; multi-user requires Chainlit auth config
- LangSmith traces are linked per conversation session for debugging
