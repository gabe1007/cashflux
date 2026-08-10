"""
interface/app.py
----------------
Chainlit chat interface for CashFlux.

Run with:
    uv run chainlit run interface/app.py -w
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from langchain_core.messages import AIMessage, HumanMessage

import chainlit as cl
from agent.graph import build_graph
from agent.utils import extract_text
from config import settings
from supabase import create_client


@cl.password_auth_callback
def auth_callback(username: str, password: str) -> cl.User | None:
    try:
        client   = create_client(settings.supabase_url, settings.supabase_publishable_key)
        response = client.auth.sign_in_with_password({"email": username, "password": password})
        user     = response.user
        if user:
            return cl.User(
                identifier = user.email,
                metadata   = {"id": str(user.id)},
            )
    except Exception:
        return None
    return None


@cl.on_chat_start
async def on_chat_start():
    graph = build_graph()
    cl.user_session.set("graph", graph)
    cl.user_session.set("thread_id", cl.context.session.id)


@cl.on_chat_resume
async def on_chat_resume(thread: cl.types.ThreadDict):
    graph = build_graph()

    # Replay previous messages into the graph to restore LangGraph state.
    # MemorySaver is in-memory only state is lost on server restart,
    # so we reconstruct it from Chainlit's thread history.
    thread_id = thread["id"]
    messages  = []

    for step in thread.get("steps", []):
        if step["type"] == "user_message":
            messages.append(HumanMessage(content = step["output"]))
        elif step["type"] == "assistant_message":
            messages.append(AIMessage(content = step["output"]))

    if messages:
        await graph.aupdate_state(
            config   = {"configurable": {"thread_id": thread_id}},
            values   = {"messages": messages},
        )

    cl.user_session.set("thread_id", thread_id)
    cl.user_session.set("graph", graph)


@cl.on_message
async def on_message(message: cl.Message):
    graph     = cl.user_session.get("graph")
    thread_id = cl.user_session.get("thread_id")

    msg = cl.Message(content="")

    async for event in graph.astream_events(
        {"messages": [HumanMessage(content = message.content)]},
        config  = {"configurable": {"thread_id": thread_id}},
        version = "v2",
    ):
        if event["event"] == "on_chat_model_stream":
            chunk = event["data"]["chunk"]
            token = extract_text(chunk.content)
            if token:
                await msg.stream_token(token)

    await msg.send()
