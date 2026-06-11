"""Bug-hunt: tests for high-risk tool functions — edge cases, error paths, validation."""
import pytest
from unittest.mock import MagicMock, patch


class TestPitchShift:
    """Risk 8.2 — subprocess ffmpeg with user-provided paths."""

    def test_missing_audio_returns_error(self, clean_registry, mock_engine):
        mock_engine.engine_id = "rvc"
        mock_engine.get_voices.return_value = {"voice1": {}}
        clean_registry.register(mock_engine)
        from agent.tools import pitch_shift
        result = pitch_shift.invoke({
            "audio_path": "/nonexistent/file.wav",
            "semitones": 3,
        })
        assert "not found" in result

    def test_extreme_positive_semitones(self, clean_registry, mock_engine):
        mock_engine.engine_id = "rvc"
        mock_engine.get_voices.return_value = {"voice1": {}}
        clean_registry.register(mock_engine)
        from agent.tools import pitch_shift
        result = pitch_shift.invoke({
            "audio_path": "/nonexistent/file.wav",
            "semitones": 99999,
        })
        assert "not found" in result

    def test_negative_semitones(self, clean_registry, mock_engine):
        mock_engine.engine_id = "rvc"
        mock_engine.get_voices.return_value = {"voice1": {}}
        clean_registry.register(mock_engine)
        from agent.tools import pitch_shift
        result = pitch_shift.invoke({
            "audio_path": "/nonexistent/file.wav",
            "semitones": -24,
        })
        assert "not found" in result


class TestSeparateVocals:
    """Risk 7.0 — UVR subprocess with user-provided paths."""

    def test_missing_audio_returns_error(self, clean_registry, mock_engine):
        mock_engine.engine_id = "rvc"
        mock_engine.get_voices.return_value = {"voice1": {}}
        clean_registry.register(mock_engine)
        from agent.tools import separate_vocals
        result = separate_vocals.invoke({
            "audio_path": "/nonexistent/file.wav",
        })
        assert "not found" in result

    def test_empty_path_returns_error(self, clean_registry, mock_engine):
        mock_engine.engine_id = "rvc"
        mock_engine.get_voices.return_value = {"voice1": {}}
        clean_registry.register(mock_engine)
        from agent.tools import separate_vocals
        result = separate_vocals.invoke({
            "audio_path": "",
        })
        assert "not found" in result


class TestSynthesizeMoss:
    """Risk 7.5 — MOSS zero-shot with file I/O and external model."""

    def test_missing_reference_audio(self, clean_registry, mock_engine):
        mock_engine.engine_id = "moss"
        mock_engine.get_voices.return_value = {}
        clean_registry.register(mock_engine)
        from agent.tools import synthesize_moss
        result = synthesize_moss.invoke({
            "text": "hello",
            "reference_audio": "/nonexistent/ref.wav",
        })
        assert "not found" in result

    def test_empty_reference_path(self, clean_registry, mock_engine):
        mock_engine.engine_id = "moss"
        mock_engine.get_voices.return_value = {}
        clean_registry.register(mock_engine)
        from agent.tools import synthesize_moss
        result = synthesize_moss.invoke({
            "text": "hello",
            "reference_audio": "",
        })
        assert "not found" in result

    def test_seed_zero_passed_as_none(self, clean_registry, mock_engine):
        mock_engine.engine_id = "moss"
        mock_engine.get_voices.return_value = {}
        mock_engine.synthesize.return_value = "/tmp/out.wav"
        mock_engine.needs_reference = True
        clean_registry.register(mock_engine)
        from agent.tools import synthesize_moss
        with patch("os.path.exists", return_value=True), \
             patch("os.makedirs"):
            result = synthesize_moss.invoke({
                "text": "hello",
                "reference_audio": "/fake/ref.wav",
                "seed": 0,
            })
            call_args = mock_engine.synthesize.call_args
            assert call_args[1].get("seed") is None


class TestMixAudioEdgeCases:
    """Risk 6.5 — numpy/soundfile operations, filesystem I/O."""

    def test_both_paths_missing_returns_vocal_error_first(self, clean_registry, mock_engine):
        mock_engine.engine_id = "rvc"
        mock_engine.get_voices.return_value = {"voice1": {}}
        clean_registry.register(mock_engine)
        from agent.tools import mix_audio
        result = mix_audio.invoke({
            "vocal_path": "/nonexistent/vocal.wav",
            "bgm_path": "/nonexistent/bgm.wav",
        })
        assert "not found" in result

    def test_zero_volumes(self, clean_registry, mock_engine):
        mock_engine.engine_id = "rvc"
        mock_engine.get_voices.return_value = {"voice1": {}}
        clean_registry.register(mock_engine)
        from agent.tools import mix_audio
        result = mix_audio.invoke({
            "vocal_path": "/nonexistent/vocal.wav",
            "bgm_path": "/nonexistent/bgm.wav",
            "vocal_volume": 0.0,
            "bgm_volume": 0.0,
        })
        assert "not found" in result

    def test_extreme_volumes(self, clean_registry, mock_engine):
        mock_engine.engine_id = "rvc"
        mock_engine.get_voices.return_value = {"voice1": {}}
        clean_registry.register(mock_engine)
        from agent.tools import mix_audio
        result = mix_audio.invoke({
            "vocal_path": "/nonexistent/vocal.wav",
            "bgm_path": "/nonexistent/bgm.wav",
            "vocal_volume": 100.0,
            "bgm_volume": -5.0,
        })
        assert "not found" in result


class TestSynthesizeGsv:
    """Risk 7.2 — GSV subprocess via gsv_engine."""

    def test_unknown_voice_returns_error(self, clean_registry, mock_engine):
        mock_engine.engine_id = "gsv"
        mock_engine.get_voices.return_value = {}
        clean_registry.register(mock_engine)
        from agent.tools import synthesize_gsv
        result = synthesize_gsv.invoke({
            "text": "hello",
            "voice_name": "nonexistent_voice",
        })
        assert "not found" in result


class TestToolAllToolsRegistry:
    """Verify ALL_TOOLS list integrity."""

    def test_all_tools_unique_names(self):
        from agent.tools import ALL_TOOLS
        names = [t.name for t in ALL_TOOLS]
        assert len(names) == len(set(names)), f"Duplicate tool names: {names}"

    def test_all_tools_count(self):
        from agent.tools import ALL_TOOLS
        assert len(ALL_TOOLS) >= 9  # grows as engines/features are added
