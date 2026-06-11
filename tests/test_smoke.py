"""Smoke tests — verify core paths work in under 30 seconds."""
import pytest
import sys


def test_python_version():
    v = sys.version_info
    assert (v.major, v.minor) >= (3, 10), f"Python >= 3.10 required, got {v.major}.{v.minor}"


def test_import_engines():
    import engines
    from engines.registry import EngineRegistry
    assert len(EngineRegistry.list_all()) >= 1


def test_registry_populated():
    from engines.registry import EngineRegistry
    assert len(EngineRegistry.list_all()) >= 4


def test_import_agent():
    from agent.graph import build_agent_graph, AgentState, _should_continue, _finalize
    assert AgentState is not None


def test_agent_graph_builds():
    from agent.graph import build_agent_graph
    graph = build_agent_graph()
    assert graph is not None
    assert "call_model" in graph.get_graph().nodes


def test_import_ui_tokens():
    from ui.tokens import DesignTokens, DarkTokens
    assert DesignTokens.color_primary == "#6366f1"
    assert DarkTokens.color_bg == "#0a0a0f"


def test_settings_loads():
    import ui.settings_dialog as sd
    result = sd.load_settings()
    assert isinstance(result, dict)
    assert "api_key" in result
    assert "auto_play" in result
    assert "default_seed" in result
