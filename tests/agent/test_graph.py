"""Tests for agent/graph.py — orchestrator node and graph compilation."""

from unittest.mock import AsyncMock, patch

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from agent.graph import build_graph, orchestrator_node
from agent.prompts import ORCHESTRATOR_PROMPT


# ---------------------------------------------------------------------------
# orchestrator_node
# ---------------------------------------------------------------------------


class TestOrchestratorNode:
    @pytest.mark.asyncio
    async def test_prepends_system_prompt_and_returns_llm_response(self):
        fake_llm         = AsyncMock()
        fake_llm.ainvoke = AsyncMock(return_value=AIMessage(content="resposta"))

        with patch("agent.graph.get_llm", return_value=fake_llm):
            state  = {"messages": [HumanMessage(content="preciso de ajuda")]}
            result = await orchestrator_node(state)

        # LLM was called once with SystemMessage prepended to state messages
        fake_llm.ainvoke.assert_awaited_once()
        (called_messages,) = fake_llm.ainvoke.await_args.args
        assert isinstance(called_messages[0], SystemMessage)
        assert called_messages[0].content == ORCHESTRATOR_PROMPT
        assert called_messages[1].content == "preciso de ajuda"

        # Node returns only the new message so add_messages can merge it
        assert result["messages"] == [AIMessage(content="resposta")]

    @pytest.mark.asyncio
    async def test_passes_full_history_to_llm(self):
        fake_llm         = AsyncMock()
        fake_llm.ainvoke = AsyncMock(return_value=AIMessage(content="ok"))

        history = [
            HumanMessage(content="primeira"),
            AIMessage(content="resposta anterior"),
            HumanMessage(content="segunda"),
        ]

        with patch("agent.graph.get_llm", return_value=fake_llm):
            await orchestrator_node({"messages": history})

        (called_messages,) = fake_llm.ainvoke.await_args.args
        # System prompt + 3 history messages
        assert len(called_messages) == 4
        assert [m.content for m in called_messages[1:]] == [
            "primeira",
            "resposta anterior",
            "segunda",
        ]


# ---------------------------------------------------------------------------
# build_graph
# ---------------------------------------------------------------------------


class TestBuildGraph:
    def test_compiles_with_checkpointer(self):
        graph = build_graph()

        # Compiled graph exposes a checkpointer — MemorySaver in our case
        assert graph.checkpointer is not None

    def test_graph_contains_orchestrator_node(self):
        graph = build_graph()

        # Compiled StateGraph exposes the node registry via get_graph()
        nodes = graph.get_graph().nodes
        assert "orchestrator" in nodes

    @pytest.mark.asyncio
    async def test_end_to_end_invocation_routes_through_orchestrator(self):
        """Minimal smoke test: running the graph hits orchestrator_node."""
        fake_llm         = AsyncMock()
        fake_llm.ainvoke = AsyncMock(return_value=AIMessage(content="olá"))

        with patch("agent.graph.get_llm", return_value=fake_llm):
            graph  = build_graph()
            result = await graph.ainvoke(
                {"messages": [HumanMessage(content="teste")]},
                config={"configurable": {"thread_id": "t1"}},
            )

        fake_llm.ainvoke.assert_awaited_once()
        # Final state has both the human input and the AI response merged
        contents = [m.content for m in result["messages"]]
        assert contents == ["teste", "olá"]
