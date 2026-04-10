"""
agent/graph.py
--------------
LangGraph orchestration graph for CashFlux.

Current state: single orchestrator node that handles intent clarification
before routing to specialised subagents (query / draft) — not yet implemented.
"""

from langchain_core.messages import SystemMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from agent.llm import get_llm
from agent.prompts import ORCHESTRATOR_PROMPT
from agent.schemas import AgentState


async def orchestrator_node(state: AgentState) -> AgentState:
    """
    Entry node. Clarifies intent and will route to query or draft subagent.
    Currently handles the full conversation until subagents are implemented.
    """
    llm = get_llm()
    messages = [SystemMessage(content=ORCHESTRATOR_PROMPT)] + state["messages"]
    response = await llm.ainvoke(messages)
    return {"messages": [response]}


def build_graph():
    """
    Compile and return the CashFlux LangGraph graph.

    Uses MemorySaver as checkpointer so conversation history persists
    across turns within the same thread_id (one per Chainlit session).
    """
    graph = StateGraph(AgentState)

    graph.add_node("orchestrator", orchestrator_node)
    graph.add_edge(START, "orchestrator")
    graph.add_edge("orchestrator", END)

    return graph.compile(checkpointer=MemorySaver())
