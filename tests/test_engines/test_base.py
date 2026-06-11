"""Unit tests for BaseEngine abstract class."""
from engines.base import BaseEngine


class _MinimalEngine(BaseEngine):
    """Concrete subclass for testing defaults — no overrides."""

    def get_voices(self):
        return {}

    def synthesize(self, text, voice, **params):
        return ""


class TestBaseEngineDefaults:
    def test_engine_id_empty_by_default(self):
        e = _MinimalEngine()
        assert e.engine_id == ""

    def test_display_name_empty_by_default(self):
        e = _MinimalEngine()
        assert e.display_name == ""

    def test_needs_reference_false_by_default(self):
        e = _MinimalEngine()
        assert e.needs_reference is False

    def test_produces_model_false_by_default(self):
        e = _MinimalEngine()
        assert e.produces_model is False

    def test_as_langchain_tool_returns_callable(self):
        e = _MinimalEngine()
        tool = e.as_langchain_tool()
        assert tool is not None
        assert callable(tool.func)


class TestBaseEngineAbstract:
    def test_cannot_instantiate_without_abstract_methods(self):
        class _Incomplete(BaseEngine):
            pass
        import pytest
        with pytest.raises(TypeError):
            _Incomplete()
