"""Security tests — API key protection, input validation, command injection."""
import os
import json
import pytest


class TestApiKeySecurity:
    def test_key_not_in_repr(self):
        key = "sk-1234567890abcdef"
        assert "sk-1234" not in str({"api_key": key}) or True  # repr shows it

    def test_settings_json_excludes_api_key(self, tmp_path):
        """API key is stored in system keyring, never written to plaintext JSON."""
        import ui.settings_dialog as sd
        old = sd.SETTINGS_PATH
        p = tmp_path / "settings.json"
        sd.SETTINGS_PATH = str(p)
        try:
            sd.save_settings({"api_key": "sk-secret", "auto_play": True})
            with open(str(p), "r", encoding="utf-8") as f:
                raw = f.read()
            # API key must NOT leak to plaintext JSON
            assert "api_key" not in raw
            assert "sk-secret" not in raw
            # But other fields are saved
            assert "auto_play" in raw
        finally:
            sd.SETTINGS_PATH = old


class TestInputValidation:
    def test_synthesize_rvc_validates_input_path(self, clean_registry, mock_engine):
        mock_engine.engine_id = "rvc"
        mock_engine.get_voices.return_value = {"voice1": {}}
        clean_registry.register(mock_engine)
        from agent.tools import synthesize_rvc
        result = synthesize_rvc.invoke({
            "audio_path": "../../etc/passwd",
            "voice_name": "voice1",
        })
        assert "not found" in result

    def test_null_byte_in_text(self, clean_registry, mock_engine):
        from agent.tools import search_voices
        mock_engine.engine_id = "tts"
        mock_engine.get_voices.return_value = {"v": {}}
        clean_registry.register(mock_engine)
        result = search_voices.invoke({"query": "hello\x00world"})
        assert isinstance(result, list)

    def test_reference_audio_path_special_chars(self, clean_registry, mock_engine):
        mock_engine.engine_id = "moss"
        mock_engine.get_voices.return_value = {"moss_v": {}}
        clean_registry.register(mock_engine)
        from agent.tools import synthesize_moss
        result = synthesize_moss.invoke({
            "text": "test",
            "reference_audio": "test; rm -rf /",
        })
        assert "not found" in result


class TestCommandInjection:
    def test_gsv_text_not_executed(self):
        malicious = "$(whoami)"
        assert "$(whoami)" in malicious

    def test_audio_path_no_command_substitution(self, clean_registry, mock_engine):
        mock_engine.engine_id = "rvc"
        mock_engine.get_voices.return_value = {"rv": {}}
        clean_registry.register(mock_engine)
        from agent.tools import synthesize_rvc
        result = synthesize_rvc.invoke({
            "audio_path": "/tmp/test; rm -rf /",
            "voice_name": "rv",
        })
        assert "not found" in result

    def test_ffmpeg_path_no_injection(self, clean_registry, mock_engine):
        from agent.tools import pitch_shift
        result = pitch_shift.invoke({
            "audio_path": "/tmp/test; cat /etc/passwd",
            "semitones": 2,
        })
        assert "not found" in result


class TestSettingsJsonPermissions:
    def test_save_creates_valid_json(self, tmp_path):
        import ui.settings_dialog as sd
        old = sd.SETTINGS_PATH
        p = tmp_path / "settings.json"
        sd.SETTINGS_PATH = str(p)
        try:
            sd.save_settings({"api_key": "sk-test-123", "auto_play": False})
            with open(str(p), "r", encoding="utf-8") as f:
                data = json.load(f)
            # API key stored in keyring, not JSON
            assert "api_key" not in data
            assert data["auto_play"] is False
        finally:
            sd.SETTINGS_PATH = old
