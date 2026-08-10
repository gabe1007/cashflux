"""
agent/graph.py
--------------
LangGraph orchestration graph for CashFlux.

Current state: single orchestrator node with a jurisprudence search tool.
The orchestrator handles research directly; a dedicated draft subagent
will be added later.
"""

from langchain_core.messages import SystemMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from agent.llm import get_llm
from agent.prompts import ORCHESTRATOR_PROMPT
from agent.schemas import AgentState
from agent.tools import TOOLS


async def orchestrator_node(state: AgentState) -> AgentState:
    """
    Entry node. Handles intent clarification and drives tool-based research
    (pgvector similarity search) until it is ready to answer the user.
    """
    llm = get_llm().bind_tools(TOOLS)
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
    graph.add_node("tools", ToolNode(TOOLS))

    graph.add_edge(START, "orchestrator")
    graph.add_conditional_edges("orchestrator", tools_condition)
    graph.add_edge("tools", "orchestrator")

    return graph.compile(checkpointer=MemorySaver())
