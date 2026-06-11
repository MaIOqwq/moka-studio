"""Unit tests for agent tools — parameter validation and error branches."""
import pytest
from unittest.mock import MagicMock, patch


class TestListEngines:
    def test_returns_all_registered_engines(self, clean_registry, mock_engine):
        clean_registry.register(mock_engine)
        mock_engine.engine_id = "mock1"
        mock_engine.get_voices.return_value = {"v1": {}, "v2": {}}
        mock_engine.needs_reference = False
        mock_engine.description = "test desc"

        from agent.tools import list_engines
        result = list_engines.invoke({})
        assert "mock1" in result
        assert result["mock1"]["voice_count"] == 2
        assert result["mock1"]["description"] == "test desc"


class TestSearchVoices:
    def test_filters_by_name(self, clean_registry, mock_engine):
        clean_registry.register(mock_engine)
        mock_engine.get_voices.return_value = {
            "西语女声": {"engine": "tts", "type": "tts", "tags": ["female", "spanish"], "description": "西班牙语女声"},
            "英语男声": {"engine": "tts", "type": "tts", "tags": ["male", "english"], "description": "英语男声"},
        }

        from agent.tools import search_voices
        result = search_voices.invoke({"query": "西"})
        assert len(result) == 1
        assert result[0]["name"] == "西语女声"

    def test_no_match_returns_empty(self, clean_registry, mock_engine):
        clean_registry.register(mock_engine)
        mock_engine.get_voices.return_value = {"voice1": {"engine": "mock", "type": "tts", "tags": ["test"], "description": ""}}

        from agent.tools import search_voices
        result = search_voices.invoke({"query": "nonexistent"})
        assert result == []


class TestSynthesizeTts:
    def test_unknown_voice_returns_error(self, clean_registry, mock_engine):
        mock_engine.engine_id = "tts"
        mock_engine.get_voices.return_value = {"known_voice": {}}
        clean_registry.register(mock_engine)

        from agent.tools import synthesize_tts
        result = synthesize_tts.invoke({"text": "hello", "voice_name": "unknown_voice"})
        assert "not found" in result


class TestSynthesizeRvc:
    def test_missing_audio_returns_error(self, clean_registry, mock_engine):
        mock_engine.engine_id = "rvc"
        mock_engine.get_voices.return_value = {"rvc_voice": {}}
        clean_registry.register(mock_engine)

        from agent.tools import synthesize_rvc
        result = synthesize_rvc.invoke({"audio_path": "/nonexistent/file.wav", "voice_name": "rvc_voice"})
        assert "not found" in result


class TestMixAudio:
    def test_missing_vocal_returns_error(self):
        from agent.tools import mix_audio
        result = mix_audio.invoke({"vocal_path": "/nonexistent/vocal.wav", "bgm_path": "/nonexistent/bgm.wav"})
        assert "not found" in result
