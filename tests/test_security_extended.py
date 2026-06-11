"""Bug-hunt iteration 4: Security-focused tests for high-risk trust boundaries.

Risk scores targeted: synthesize_rvc (8.5), pitch_shift (8.2), gsv run_gsv (7.2).
"""
import pytest
from unittest.mock import MagicMock


class TestRvcInjectionVectors:
    """Risk 8.5 — synthesize_rvc security edge cases."""

    def test_special_characters_in_voice_name(self, clean_registry, mock_engine):
        mock_engine.engine_id = "rvc"
        mock_engine.get_voices.return_value = {"normal_voice": {}}
        clean_registry.register(mock_engine)
        from agent.tools import synthesize_rvc
        result = synthesize_rvc.invoke({
            "audio_path": "/nonexistent/file.wav",
            "voice_name": "voice; DROP TABLE voices;--",
        })
        assert "not found" in result

    def test_very_long_voice_name(self, clean_registry, mock_engine):
        mock_engine.engine_id = "rvc"
        mock_engine.get_voices.return_value = {"v": {}}
        clean_registry.register(mock_engine)
        from agent.tools import synthesize_rvc
        result = synthesize_rvc.invoke({
            "audio_path": "/nonexistent/file.wav",
            "voice_name": "a" * 10000,
        })
        assert "not found" in result

    def test_f0_method_injection(self, clean_registry, mock_engine):
        mock_engine.engine_id = "rvc"
        mock_engine.get_voices.return_value = {"voice1": {}}
        clean_registry.register(mock_engine)
        from agent.tools import synthesize_rvc
        result = synthesize_rvc.invoke({
            "audio_path": "/nonexistent/file.wav",
            "voice_name": "voice1",
            "f0_method": "__import__('os').system('dir')",
        })
        assert "not found" in result


class TestSettingsSecurity:
    def test_settings_load_handles_binary_file(self, tmp_path):
        import ui.settings_dialog as sd
        old = sd.SETTINGS_PATH
        p = tmp_path / "settings.bin"
        with open(str(p), "wb") as f:
            f.write(b"\x00\x01\x02\xff\xfe\xfd")
        sd.SETTINGS_PATH = str(p)
        try:
            result = sd.load_settings()
            assert isinstance(result, dict)
        finally:
            sd.SETTINGS_PATH = old

    def test_settings_empty_file(self, tmp_path):
        import ui.settings_dialog as sd
        old = sd.SETTINGS_PATH
        p = tmp_path / "empty.json"
        p.write_text("", encoding="utf-8")
        sd.SETTINGS_PATH = str(p)
        try:
            result = sd.load_settings()
            assert isinstance(result, dict)
        finally:
            sd.SETTINGS_PATH = old


class TestRegistrySecurity:
    def test_register_none_engine(self, clean_registry):
        with pytest.raises(Exception):
            clean_registry.register(None)

    def test_get_tools_for_agent_empty_registry(self, clean_registry):
        from engines.registry import EngineRegistry
        tools = EngineRegistry.get_tools_for_agent()
        assert tools == []
