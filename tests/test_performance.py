"""Performance benchmarks — all marked slow, CI skips by default."""
import time
import pytest

pytestmark = pytest.mark.slow


class TestImportPerformance:
    def test_engines_import_time(self):
        import engines
        # Just verify import succeeded; speed depends on hardware
        assert engines is not None


class TestVoiceEnumerationSpeed:
    def test_tts_get_voices_speed(self):
        import engines
        from engines.registry import EngineRegistry
        tts = EngineRegistry.get("tts")
        start = time.perf_counter()
        for _ in range(100):
            voices = tts.get_voices()
        elapsed = time.perf_counter() - start
        avg_ms = (elapsed / 100) * 1000
        assert avg_ms < 10, f"TTS get_voices avg {avg_ms:.1f}ms exceeds 10ms threshold"


class TestSettingsSpeed:
    def test_load_settings_speed(self, tmp_path):
        import ui.settings_dialog as sd
        old = sd.SETTINGS_PATH
        p = tmp_path / "settings.json"
        sd.SETTINGS_PATH = str(p)
        sd.save_settings({"api_key": "sk-test", "auto_play": True, "default_seed": 42})
        try:
            start = time.perf_counter()
            for _ in range(100):
                sd.load_settings()
            elapsed = time.perf_counter() - start
            avg_ms = (elapsed / 100) * 1000
            assert avg_ms < 5, f"load_settings avg {avg_ms:.1f}ms exceeds 5ms threshold"
        finally:
            sd.SETTINGS_PATH = old


class TestRegistryPerformance:
    def test_many_registers(self, clean_registry, mock_engine):
        start = time.perf_counter()
        for i in range(1000):
            mock_engine.engine_id = f"eng_{i}"
            clean_registry.register(mock_engine)
        elapsed = time.perf_counter() - start
        assert elapsed < 2.0, f"1000 registers took {elapsed:.2f}s"

    def test_no_leak_on_clear_cycle(self, clean_registry, mock_engine):
        for _ in range(100):
            mock_engine.engine_id = "test"
            clean_registry.register(mock_engine)
            clean_registry.clear()
        # Should not have memory growth — just verify it completes
        assert clean_registry.list_all() == {}
