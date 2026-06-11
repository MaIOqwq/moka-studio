"""Unit tests for EngineRegistry — pure dict operations, zero external deps."""
import pytest
from engines.registry import EngineRegistry
from engines.base import BaseEngine


class _FakeEngine(BaseEngine):
    engine_id = "test_engine"
    display_name = "Test Engine"

    def get_voices(self):
        return {"v1": {"engine": "test_engine"}}

    def synthesize(self, text, voice, **params):
        return "/tmp/out.wav"


class _NoIdEngine(BaseEngine):
    engine_id = ""

    def get_voices(self):
        return {}

    def synthesize(self, text, voice, **params):
        return ""


class TestRegistryRegister:
    def test_register_valid_engine(self, clean_registry):
        clean_registry.register(_FakeEngine())
        assert len(clean_registry.list_all()) == 1
        assert "test_engine" in clean_registry.list_all()

    def test_register_no_id_raises(self, clean_registry):
        with pytest.raises(ValueError):
            clean_registry.register(_NoIdEngine())

    def test_register_duplicate_overwrites(self, clean_registry):
        e1 = _FakeEngine()
        e2 = _FakeEngine()
        e2.display_name = "Updated"
        clean_registry.register(e1)
        clean_registry.register(e2)
        assert clean_registry.list_all()["test_engine"].display_name == "Updated"


class TestRegistryGet:
    def test_get_existing(self, clean_registry):
        e = _FakeEngine()
        clean_registry.register(e)
        assert clean_registry.get("test_engine") is e

    def test_get_missing_raises(self, clean_registry):
        with pytest.raises(KeyError):
            clean_registry.get("nonexistent")


class TestRegistryList:
    def test_list_all_returns_copy(self, clean_registry):
        clean_registry.register(_FakeEngine())
        result = clean_registry.list_all()
        result.pop("test_engine")
        assert "test_engine" in clean_registry.list_all()

    def test_list_available_equals_list_all(self, clean_registry):
        clean_registry.register(_FakeEngine())
        assert clean_registry.list_available() == clean_registry.list_all()

    def test_get_tools_for_agent(self, clean_registry):
        clean_registry.register(_FakeEngine())
        tools = clean_registry.get_tools_for_agent()
        assert len(tools) == 1


class TestRegistryClear:
    def test_clear_removes_all(self, clean_registry):
        clean_registry.register(_FakeEngine())
        clean_registry.clear()
        assert clean_registry.list_all() == {}

    def test_register_after_clear(self, clean_registry):
        clean_registry.register(_FakeEngine())
        clean_registry.clear()
        clean_registry.register(_FakeEngine())
        assert len(clean_registry.list_all()) == 1
