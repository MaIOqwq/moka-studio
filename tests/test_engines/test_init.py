"""Integration tests: engine auto-registration on import."""
import pytest


class TestEngineAutoRegistration:
    def test_import_registers_all_four(self, clean_registry):
        import engines
        import importlib
        importlib.reload(engines)
        all_engines = clean_registry.list_all()
        assert len(all_engines) == 4
        assert "tts" in all_engines
        assert "rvc" in all_engines
        assert "gsv" in all_engines
        assert "moss" in all_engines

    def test_each_engine_has_unique_id(self, clean_registry):
        import engines
        all_engines = clean_registry.list_all()
        ids = [e.engine_id for e in all_engines.values()]
        assert len(ids) == len(set(ids))

    def test_each_engine_has_display_name(self, clean_registry):
        import engines
        for eng in clean_registry.list_all().values():
            assert eng.display_name
            assert isinstance(eng.display_name, str)
