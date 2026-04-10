"""
agent/schemas.py
----------------
Shared state and type definitions for the CashFlux LangGraph agents.
"""

from typing import Annotated

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages
from typing_extensions import TypedDict


class AgentState(TypedDict):
    """
    Shared state across all nodes in the orchestration graph.

    messages: full conversation history, automatically merged by add_messages
              so each node only needs to return the new messages it produces.
    """
    messages: Annotated[list[BaseMessage], add_messages]
