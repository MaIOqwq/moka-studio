"""Agent tools tests with real engine registrations (not mocks)."""
import os
import pytest
import numpy as np


def _ensure_engines():
    """Register real engine instances if not already in registry."""
    from engines.registry import EngineRegistry
    from engines.tts_adapter import TtsEngine
    from engines.rvc_adapter import RvcEngine
    from engines.gsv_adapter import GsvEngine
    from engines.moss_adapter import MossEngine

    instances = {
        "tts": TtsEngine(),
        "rvc": RvcEngine(),
        "gsv": GsvEngine(),
        "moss": MossEngine(),
    }
    for eid, eng in instances.items():
        try:
            EngineRegistry.get(eid)
        except KeyError:
            EngineRegistry.register(eng)
    return instances


class TestSearchVoicesRealEngines:
    def test_search_by_chinese_name(self):
        _ensure_engines()
        from agent.tools import search_voices
        results = search_voices.invoke({"query": "Yukina"})
        assert len(results) > 0
        assert any("Yukina" in r["name"] for r in results)

    def test_search_no_match_returns_empty(self):
        _ensure_engines()
        from agent.tools import search_voices
        results = search_voices.invoke({"query": "zzz_nonexistent_xyz_12345"})
        assert results == []

    def test_search_by_tag(self):
        _ensure_engines()
        from agent.tools import search_voices
        results = search_voices.invoke({"query": "女声"})
        assert len(results) > 0

    def test_search_returns_engine_field(self):
        _ensure_engines()
        from agent.tools import search_voices
        results = search_voices.invoke({"query": "s"})
        for r in results:
            assert "engine" in r
            assert "name" in r
            assert "tags" in r

    def test_search_case_insensitive(self):
        _ensure_engines()
        from agent.tools import search_voices
        lower = search_voices.invoke({"query": "yukina"})
        upper = search_voices.invoke({"query": "YUKINA"})
        assert len(lower) == len(upper)


class TestListEnginesReal:
    def test_returns_four_engines(self):
        _ensure_engines()
        from agent.tools import list_engines
        result = list_engines.invoke({})
        assert isinstance(result, dict)
        assert len(result) >= 4  # tts, rvc, gsv, moss
        for eid in ["tts", "rvc", "gsv", "moss"]:
            assert eid in result

    def test_each_engine_has_voice_count(self):
        _ensure_engines()
        from agent.tools import list_engines
        result = list_engines.invoke({})
        for info in result.values():
            assert "voice_count" in info
            assert info["voice_count"] > 0


class TestSynthesizeTtsValidation:
    def test_invalid_voice_returns_helpful_error(self):
        _ensure_engines()
        from agent.tools import synthesize_tts
        result = synthesize_tts.invoke({"text": "hi", "voice_name": "not_a_real_voice"})
        assert "not found" in result
        assert "Available" in result

    def test_empty_text_still_validates_voice(self):
        _ensure_engines()
        from agent.tools import synthesize_tts
        result = synthesize_tts.invoke({"text": "", "voice_name": "not_a_real_voice"})
        assert "not found" in result


class TestSynthesizeRvcValidation:
    def test_invalid_voice_returns_helpful_error(self):
        _ensure_engines()
        from agent.tools import synthesize_rvc
        result = synthesize_rvc.invoke({
            "audio_path": "fake.wav",
            "voice_name": "ghost_voice",
        })
        assert "not found" in result

    def test_missing_audio_but_valid_voice(self):
        _ensure_engines()
        from agent.tools import synthesize_rvc
        result = synthesize_rvc.invoke({
            "audio_path": "/nonexistent/file.wav",
            "voice_name": "湊友希那 Yukina",
        })
        assert "not found" in result


class TestSynthesizeGsvValidation:
    def test_invalid_voice_returns_helpful_error(self):
        _ensure_engines()
        from agent.tools import synthesize_gsv
        result = synthesize_gsv.invoke({"text": "hello", "voice_name": "nobody"})
        assert "not found" in result


class TestSynthesizeMossValidation:
    def test_missing_reference_audio(self):
        _ensure_engines()
        from agent.tools import synthesize_moss
        result = synthesize_moss.invoke({
            "text": "hello",
            "reference_audio": "/nonexistent/file.wav",
        })
        assert "not found" in result


class TestSeparateVocalsValidation:
    def test_audio_not_found(self):
        from agent.tools import separate_vocals
        result = separate_vocals.invoke({"audio_path": "/missing.wav"})
        assert "not found" in result


class TestPitchShiftValidation:
    def test_audio_not_found(self):
        from agent.tools import pitch_shift
        result = pitch_shift.invoke({"audio_path": "/missing.wav", "semitones": 2})
        assert "not found" in result


class TestMixAudioValidation:
    def test_first_missing_file_returns_error(self):
        from agent.tools import mix_audio
        result = mix_audio.invoke({
            "vocal_path": "/missing.wav",
            "bgm_path": "/also_missing.wav",
        })
        assert "not found" in result


class TestAllToolsRealEngines:
    def test_all_nine_tools_callable(self):
        _ensure_engines()
        from agent.tools import ALL_TOOLS
        assert len(ALL_TOOLS) >= 9  # grows as engines/features are added
        for t in ALL_TOOLS:
            assert t.name
            assert t.invoke is not None
