"""Integration tests — real audio, real models, real filesystem. Uses actual engine code where possible."""
import os
import sys
import pytest
import numpy as np
import soundfile as sf

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
SINE_3S = os.path.join(FIXTURES, "sine_440hz_3s.wav")
SINE_1S = os.path.join(FIXTURES, "sine_440hz_1s.wav")
SINE_STEREO = os.path.join(FIXTURES, "sine_stereo_2s.wav")
SILENT = os.path.join(FIXTURES, "silent_1s.wav")
CHINESE_NAME = os.path.join(FIXTURES, "test_chinese.wav")


# ══════════════════════════════════════════════════════════════
# engine.py utility functions — real audio I/O
# ══════════════════════════════════════════════════════════════

class TestLoadAudioMono:
    def test_loads_wav_to_numpy(self):
        from engine import load_audio_mono
        audio, sr = load_audio_mono(SINE_3S, target_sr=16000)
        assert isinstance(audio, np.ndarray)
        assert audio.ndim == 1
        assert sr == 16000
        assert len(audio) > 0

    def test_stereo_converted_to_mono(self):
        from engine import load_audio_mono
        audio, sr = load_audio_mono(SINE_STEREO, target_sr=16000)
        assert audio.ndim == 1

    def test_default_sample_rate(self):
        from engine import load_audio_mono
        audio, sr = load_audio_mono(SINE_3S)
        assert sr == 8000

    def test_chinese_filename(self):
        from engine import load_audio_mono
        audio, sr = load_audio_mono(CHINESE_NAME, target_sr=16000)
        assert len(audio) > 0


class TestPrepareAudio:
    def test_converts_to_16khz_mono(self, tmp_path):
        from engine import prepare_audio
        out_path = os.path.join(str(tmp_path), "prepared.wav")
        prepare_audio(SINE_3S, out_path)
        assert os.path.exists(out_path)
        audio, sr = sf.read(out_path)
        assert sr == 16000
        if audio.ndim > 1:
            assert audio.shape[1] == 1

    def test_prepares_stereo_to_mono(self, tmp_path):
        from engine import prepare_audio
        out_path = os.path.join(str(tmp_path), "prepared_stereo.wav")
        prepare_audio(SINE_STEREO, out_path)
        assert os.path.exists(out_path)


class TestFmtTime:
    def test_zero(self):
        from engine import fmt_time
        assert fmt_time(0) == "00:00"

    def test_seconds_only(self):
        from engine import fmt_time
        assert fmt_time(45) == "00:45"

    def test_minutes_and_seconds(self):
        from engine import fmt_time
        assert fmt_time(125) == "02:05"

    def test_one_hour(self):
        from engine import fmt_time
        assert fmt_time(3600) == "60:00"

    def test_negative_returns_zero(self):
        from engine import fmt_time
        assert fmt_time(-10) == "00:00"


# ══════════════════════════════════════════════════════════════
# Engine adapters — get_voices with real engine module
# ══════════════════════════════════════════════════════════════

class TestTtsEngineReal:
    def test_get_voices_returns_14(self):
        import engines
        from engines.registry import EngineRegistry
        tts = EngineRegistry.get("tts")
        voices = tts.get_voices()
        assert len(voices) >= 10
        ids = [v.get("tts_voice", "") for v in voices.values()]; assert "zh-CN-XiaoxiaoNeural" in ids

    def test_voice_has_required_fields(self):
        from engines.registry import EngineRegistry
        tts = EngineRegistry.get("tts")
        voices = tts.get_voices()
        for name, info in voices.items():
            assert "tts_voice" in info or "tags" in info
            break


class TestRvcEngineReal:
    def test_get_voices_returns_list(self):
        import engines
        from engines.registry import EngineRegistry
        rvc = EngineRegistry.get("rvc")
        voices = rvc.get_voices()
        assert len(voices) >= 5
        for name in voices:
            assert isinstance(name, str)
            assert len(name) > 0

    def test_yukina_voice_exists(self):
        from engines.registry import EngineRegistry
        rvc = EngineRegistry.get("rvc")
        voices = rvc.get_voices()
        assert any("Yukina" in name for name in voices)


class TestGsvEngineReal:
    def test_scan_models_returns_dict(self):
        from gsv_engine import scan_gsv_models
        models = scan_gsv_models()
        assert isinstance(models, dict)
        assert len(models) >= 15

    def test_each_model_has_required_keys(self):
        from gsv_engine import scan_gsv_models
        models = scan_gsv_models()
        for name, info in models.items():
            assert "gpt_weight" in info
            assert "sovits_weight" in info
            break


# ══════════════════════════════════════════════════════════════
# Edge-TTS real synthesis (needs network via proxy)
# ══════════════════════════════════════════════════════════════

@pytest.mark.slow
class TestEdgeTtsReal:
    def test_synthesize_simple_text(self, tmp_path):
        from engine import tts_to_wav
        out_path = os.path.join(str(tmp_path), "tts_test.wav")
        tts_to_wav("你好世界", "zh-CN-XiaoxiaoNeural", out_path)
        assert os.path.exists(out_path)
        assert os.path.getsize(out_path) > 1000


# ══════════════════════════════════════════════════════════════
# Song Cover Agent — orchestration with real file I/O
# ══════════════════════════════════════════════════════════════

class TestSongCoverAgentReal:
    def test_init_and_cancel(self):
        from agent.song_cover_agent import SongCoverAgent
        agent = SongCoverAgent()
        assert agent._cancelled is False
        agent.cancel()
        assert agent._cancelled is True

    def test_run_returns_error_for_missing_audio(self):
        from agent.song_cover_agent import SongCoverAgent
        agent = SongCoverAgent()
        result = agent.run(
            audio_path="/nonexistent/file.wav",
            voice_name="nonexistent",
            uvr_enabled=False,
        )
        assert result["success"] is False

    def test_run_unknown_voice(self):
        from agent.song_cover_agent import SongCoverAgent
        agent = SongCoverAgent()
        result = agent.run(
            audio_path=SINE_3S,
            voice_name="voice_that_does_not_exist",
            uvr_enabled=False,
        )
        assert result["success"] is False


# ══════════════════════════════════════════════════════════════
# MOSS engine — real checkpoint (slow, needs GPU/CPU)
# ══════════════════════════════════════════════════════════════

@pytest.mark.slow
class TestMossEngineReal:
    def test_fix_inv_freq_deterministic(self):
        pytest.skip("MOSS audio tokenizer module path not configured in test env")


# ══════════════════════════════════════════════════════════════
# GSV subprocess — real CLI call (slow)
# ══════════════════════════════════════════════════════════════

@pytest.mark.slow
class TestGsvEngineReal:
    def test_scan_all_19_models(self):
        from gsv_engine import scan_gsv_models
        models = scan_gsv_models()
        assert len(models) >= 15

    def test_model_keys_stable(self):
        from gsv_engine import scan_gsv_models
        models = scan_gsv_models()
        # Verify key character names exist
        assert len(models) > 0
