"""Tests for agent/schemas.py — AgentState reducer behavior."""

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.graph.message import add_messages

from agent.schemas import AgentState


class TestAgentState:
    def test_is_typeddict_with_messages_key(self):
        # TypedDict classes expose their fields via __annotations__
        assert "messages" in AgentState.__annotations__

    def test_add_messages_appends_new_messages(self):
        existing = [HumanMessage(content="oi")]
        new      = [AIMessage(content="olá")]

        merged = add_messages(existing, new)

        assert len(merged) == 2
        assert merged[0].content == "oi"
        assert merged[1].content == "olá"

    def test_add_messages_accepts_single_message_return(self):
        """Nodes return a list with one AIMessage — reducer must merge it."""
        existing = [HumanMessage(content="pergunta")]
        merged   = add_messages(existing, [AIMessage(content="resposta")])

        assert [m.content for m in merged] == ["pergunta", "resposta"]
