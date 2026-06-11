"""Audio processing tests — mix, trim, pitch, edge cases. Uses real WAV fixtures and ffmpeg."""
import os
import pytest
import numpy as np
import soundfile as sf

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
SINE_3S = os.path.join(FIXTURES, "sine_440hz_3s.wav")
SINE_1S = os.path.join(FIXTURES, "sine_440hz_1s.wav")
SINE_STEREO = os.path.join(FIXTURES, "sine_stereo_2s.wav")
SILENT = os.path.join(FIXTURES, "silent_1s.wav")


# ══════════════════════════════════════════════════════════════
# mix_audio happy paths
# ══════════════════════════════════════════════════════════════

class TestMixAudioHappyPath:
    def test_mix_two_mono_same_sr(self):
        from agent.tools import mix_audio
        result = mix_audio.invoke({
            "vocal_path": SINE_3S,
            "bgm_path": SINE_1S,
            "vocal_volume": 0.8,
            "bgm_volume": 0.3,
        })
        assert result.startswith("Success:")
        output_path = result.split("Success: ")[1]
        assert os.path.exists(output_path)
        mixed, sr = sf.read(output_path)
        assert mixed.ndim == 1
        assert len(mixed) > 0
        assert sr == 16000

    def test_mix_with_stereo_bgm_downmixes(self):
        from agent.tools import mix_audio
        result = mix_audio.invoke({
            "vocal_path": SINE_1S,
            "bgm_path": SINE_STEREO,
            "vocal_volume": 1.0,
            "bgm_volume": 1.0,
        })
        assert result.startswith("Success:")

    def test_mix_silent_vocals(self):
        from agent.tools import mix_audio
        result = mix_audio.invoke({
            "vocal_path": SILENT,
            "bgm_path": SINE_1S,
            "vocal_volume": 0.5,
            "bgm_volume": 0.5,
        })
        assert result.startswith("Success:")
        output_path = result.split("Success: ")[1]
        mixed, sr = sf.read(output_path)
        # Energy should come only from bgm
        assert mixed.max() > 0

    def test_mix_different_sample_rates(self):
        """Two WAVs with different SR — triggers av resampling branch."""
        from agent.tools import mix_audio
        # SINE_1S is 16000 Hz, we need a different SR. Generate inline.
        sr1 = 16000
        sr2 = 44100
        t = np.linspace(0, 1, sr1, endpoint=False)
        vocal_441 = np.sin(2 * np.pi * 880 * t).astype(np.float32)

        import tempfile
        tmp_vocal = os.path.join(tempfile.gettempdir(), "test_vocal_44100.wav")
        sf.write(tmp_vocal, vocal_441, sr2)

        try:
            result = mix_audio.invoke({
                "vocal_path": tmp_vocal,
                "bgm_path": SINE_1S,  # 16000 Hz
            })
            assert result.startswith("Success:")
        finally:
            if os.path.exists(tmp_vocal):
                os.unlink(tmp_vocal)

    def test_mix_output_is_normalized(self):
        from agent.tools import mix_audio
        result = mix_audio.invoke({
            "vocal_path": SINE_1S,
            "bgm_path": SINE_1S,
            "vocal_volume": 1.5,
            "bgm_volume": 1.5,
        })
        assert result.startswith("Success:")
        output_path = result.split("Success: ")[1]
        mixed, _ = sf.read(output_path)
        assert abs(mixed).max() <= 0.96  # normalization at 0.95, allow float margin


# ══════════════════════════════════════════════════════════════
# pitch_shift happy path (needs ffmpeg — checked at module top)
# ══════════════════════════════════════════════════════════════

_ffmpeg_found = False
try:
    import subprocess
    subprocess.run(["ffmpeg", "-version"], capture_output=True, check=True, creationflags=0x08000000)
    _ffmpeg_found = True
except Exception:
    pass


@pytest.mark.skipif(not _ffmpeg_found, reason="ffmpeg not available")
class TestPitchShiftHappyPath:
    def test_shift_up_2_semitones(self):
        from agent.tools import pitch_shift
        result = pitch_shift.invoke({"audio_path": SINE_1S, "semitones": 2})
        assert result.startswith("Success:")
        output_path = result.split("Success: ")[1]
        assert os.path.exists(output_path)
        shifted, sr = sf.read(output_path)
        assert sr == 16000
        assert len(shifted) > 0

    def test_shift_up_one_octave(self):
        from agent.tools import pitch_shift
        result = pitch_shift.invoke({"audio_path": SINE_1S, "semitones": 12})
        assert result.startswith("Success:")

    def test_shift_small_amount(self):
        from agent.tools import pitch_shift
        result = pitch_shift.invoke({"audio_path": SINE_1S, "semitones": 1})
        assert result.startswith("Success:")

    def test_shift_stereo_input(self):
        from agent.tools import pitch_shift
        result = pitch_shift.invoke({"audio_path": SINE_STEREO, "semitones": 5})
        assert result.startswith("Success:")


# ══════════════════════════════════════════════════════════════
# trim_media (needs ffmpeg)
# ══════════════════════════════════════════════════════════════

class TestTrimMedia:
    def test_trim_with_start_only(self, tmp_path):
        from engine import trim_media
        out_path = str(tmp_path / "trimmed.wav")
        result = trim_media(SINE_3S, start="00:01", end="", out_path=out_path)
        assert os.path.exists(out_path)
        audio, sr = sf.read(out_path)
        # 3s audio trimmed from 1s → should be ~2s
        assert len(audio) / sr < 2.5

    def test_trim_with_end_only(self, tmp_path):
        from engine import trim_media
        out_path = str(tmp_path / "trimmed_end.wav")
        result = trim_media(SINE_3S, start="", end="00:01", out_path=out_path)
        assert os.path.exists(out_path)
        audio, sr = sf.read(out_path)
        assert len(audio) / sr < 2.5

    def test_trim_with_start_and_end(self, tmp_path):
        from engine import trim_media
        out_path = str(tmp_path / "trimmed_range.wav")
        result = trim_media(SINE_3S, start="00:00.5", end="00:01.5", out_path=out_path)
        assert os.path.exists(out_path)
        audio, sr = sf.read(out_path)
        assert 0.5 < len(audio) / sr < 2.0

    def test_trim_no_bounds_passthrough(self, tmp_path):
        """trim_media with no start/end still re-encodes."""
        from engine import trim_media
        out_path = str(tmp_path / "passthrough.wav")
        result = trim_media(SINE_3S, start="", end="", out_path=out_path)
        assert os.path.exists(out_path)


# ══════════════════════════════════════════════════════════════
# prepare_audio edge cases
# ══════════════════════════════════════════════════════════════

class TestPrepareAudioEdgeCases:
    def test_corrupt_file_raises(self, tmp_path):
        from engine import prepare_audio
        corrupt = tmp_path / "corrupt.wav"
        corrupt.write_bytes(b"\x00" * 100)
        with pytest.raises(Exception):
            prepare_audio(str(corrupt), str(tmp_path / "out.wav"))

    def test_empty_wav_file_raises(self, tmp_path):
        from engine import prepare_audio
        empty = tmp_path / "empty.wav"
        empty.write_text("")
        with pytest.raises(Exception):
            prepare_audio(str(empty), str(tmp_path / "out.wav"))


# ══════════════════════════════════════════════════════════════
# load_audio_mono edge cases
# ══════════════════════════════════════════════════════════════

class TestLoadAudioMonoEdgeCases:
    def test_resampling_accuracy(self):
        from engine import load_audio_mono
        # SINE_3S is 16000 Hz at 3s = 48000 samples. Resample to 8000.
        audio, sr = load_audio_mono(SINE_3S, target_sr=8000)
        expected_len = int(3 * 8000)
        # Allow small rounding error in linear interpolation
        assert abs(len(audio) - expected_len) <= 2
        assert sr == 8000

    def test_sine_mono_wav_is_mono_output(self):
        from engine import load_audio_mono
        audio, _ = load_audio_mono(SINE_3S, target_sr=16000)
        assert audio.ndim == 1

    def test_stereo_to_mono_averages_channels(self):
        from engine import load_audio_mono
        audio, _ = load_audio_mono(SINE_STEREO, target_sr=16000)
        assert audio.ndim == 1

    def test_silent_audio_returns_zeros(self):
        from engine import load_audio_mono
        audio, _ = load_audio_mono(SILENT, target_sr=8000)
        assert audio.ndim == 1
        # Silent audio should be near zero
        assert abs(audio).max() < 0.01
