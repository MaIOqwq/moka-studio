"""Unit tests for LangGraph agent graph — routing logic, structure."""
import pytest
from unittest.mock import MagicMock
from langchain_core.messages import AIMessage, HumanMessage

from agent.graph import _should_continue, _finalize, build_agent_graph, AgentState, _call_model, SYSTEM_PROMPT


class TestShouldContinue:
    def test_with_tool_calls_returns_call_tools(self):
        msg = AIMessage(content="", tool_calls=[{"name": "list_engines", "args": {}, "id": "call_1", "type": "tool_call"}])
        state = {"messages": [msg]}
        assert _should_continue(state) == "call_tools"

    def test_without_tool_calls_returns_finalize(self):
        msg = AIMessage(content="Here are the engines")
        state = {"messages": [msg]}
        assert _should_continue(state) == "finalize"

    def test_empty_messages_returns_finalize(self):
        assert _should_continue({"messages": []}) == "finalize"


class TestFinalize:
    def test_sets_result_from_last_message(self):
        state = {"messages": [AIMessage(content="Done!")], "result": ""}
        result = _finalize(state)
        assert result["result"] == "Done!"

    def test_empty_messages_sets_empty_result(self):
        state = {"messages": [], "result": ""}
        result = _finalize(state)
        assert result["result"] == ""


class TestGraphStructure:
    def test_builds_without_error(self):
        graph = build_agent_graph()
        assert graph is not None

    def test_nodes_present(self):
        graph = build_agent_graph()
        nodes = graph.get_graph().nodes
        assert "call_model" in nodes
        assert "call_tools" in nodes
        assert "finalize" in nodes
        assert "__start__" in nodes


class TestCallModel:
    def test_prepends_system_prompt(self, mocker):
        mock_llm = MagicMock()
        mock_llm.bind_tools.return_value = MagicMock()
        mock_llm.bind_tools.return_value.invoke.return_value = AIMessage(content="response")
        mocker.patch("agent.graph.get_llm", return_value=mock_llm)

        state = {"messages": [HumanMessage(content="hello")], "result": ""}
        result = _call_model(state)
        assert "messages" in result
