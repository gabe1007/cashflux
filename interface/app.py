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

from langchain_core.chat_history import InMemoryChatMessageHistory
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.runnables.history import RunnableWithMessageHistory

import chainlit as cl
from agent.llm import get_llm

SYSTEM_PROMPT = """Você é um assistente jurídico especializado em jurisprudência do TJSC \
(Tribunal de Justiça de Santa Catarina). Você ajuda advogados a pesquisar decisões, \
analisar tendências de magistrados e elaborar peças processuais.

Responda sempre em português, de forma clara e objetiva."""


@cl.on_chat_start
async def on_chat_start():
    llm = get_llm()

    prompt = ChatPromptTemplate.from_messages([
        ("system", SYSTEM_PROMPT),
        MessagesPlaceholder(variable_name="history"),
        ("human", "{question}"),
    ])

    chain = prompt | llm | StrOutputParser()

    history = InMemoryChatMessageHistory()

    runnable = RunnableWithMessageHistory(
        chain,
        lambda session_id: history,
        input_messages_key="question",
        history_messages_key="history",
    )

    cl.user_session.set("runnable", runnable)


@cl.on_message
async def on_message(message: cl.Message):
    runnable = cl.user_session.get("runnable")

    msg = cl.Message(content="")

    async for chunk in runnable.astream(
        {"question": message.content},
        config={"configurable": {"session_id": cl.user_session.get("id")}},
    ):
        await msg.stream_token(chunk)

    await msg.send()
