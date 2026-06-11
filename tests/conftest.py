"""Shared fixtures for all Moka Studio tests."""
import os
import sys
import json
import pytest

# Ensure src/ is on path so tests can import project modules
_src = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
if _src not in sys.path:
    sys.path.insert(0, _src)


@pytest.fixture
def clean_registry():
    """Clear EngineRegistry before and after each test."""
    from engines.registry import EngineRegistry
    original = dict(EngineRegistry._engines)
    EngineRegistry.clear()
    yield EngineRegistry
    EngineRegistry._engines = original


@pytest.fixture
def mock_engine():
    """Return a MagicMock that satisfies the BaseEngine interface."""
    from unittest.mock import MagicMock
    engine = MagicMock()
    engine.engine_id = "mock"
    engine.display_name = "Mock Engine"
    engine.description = "A mock engine for testing"
    engine.needs_reference = False
    engine.produces_model = False
    engine.get_voices.return_value = {"voice1": {"engine": "mock", "type": "tts", "tags": ["test"]}}
    engine.synthesize.return_value = "/tmp/mock_output.wav"
    return engine


@pytest.fixture
def temp_settings_file(tmp_path):
    """Create a temporary settings.json and point SETTINGS_PATH to it."""
    import ui.settings_dialog as sd
    old_path = sd.SETTINGS_PATH
    p = tmp_path / "settings.json"
    sd.SETTINGS_PATH = str(p)
    yield p
    sd.SETTINGS_PATH = old_path


@pytest.fixture
def isolated_env(monkeypatch):
    """Remove DEEPSEEK_API_KEY from env for clean config tests."""
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    return monkeypatch
