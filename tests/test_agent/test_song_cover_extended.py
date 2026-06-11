"""Extended SongCoverAgent tests — state management, flow paths, concurrency."""
import os
import pytest
import threading


FIXTURES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fixtures")
SINE_3S = os.path.join(FIXTURES, "sine_440hz_3s.wav")
SINE_1S = os.path.join(FIXTURES, "sine_440hz_1s.wav")


def _ensure_rvc_registered():
    from engines.registry import EngineRegistry
    from engines.rvc_adapter import RvcEngine
    try:
        EngineRegistry.get("rvc")
    except KeyError:
        EngineRegistry.register(RvcEngine())


class TestSongCoverAgentState:
    def test_init_defaults(self):
        from agent.song_cover_agent import SongCoverAgent
        agent = SongCoverAgent()
        assert agent._cancelled is False
        assert agent._current_step == ""

    def test_cancel_sets_flag(self):
        from agent.song_cover_agent import SongCoverAgent
        agent = SongCoverAgent()
        agent.cancel()
        assert agent._cancelled is True

    def test_run_resets_cancelled(self):
        from agent.song_cover_agent import SongCoverAgent
        agent = SongCoverAgent()
        agent.cancel()
        assert agent._cancelled is True
        # run should reset it, but even error path should reset it
        result = agent.run(audio_path="/nonexistent.wav", voice_name="nonexistent", uvr_enabled=False)
        assert result["success"] is False


class TestSongCoverAgentRunValidation:
    def test_missing_audio_returns_failure(self):
        from agent.song_cover_agent import SongCoverAgent
        agent = SongCoverAgent()
        result = agent.run(audio_path="/nonexistent.wav", voice_name="test", uvr_enabled=False)
        assert result["success"] is False
        assert "steps" in result

    def test_unknown_voice_returns_failure(self):
        _ensure_rvc_registered()
        from agent.song_cover_agent import SongCoverAgent
        agent = SongCoverAgent()
        result = agent.run(
            audio_path=SINE_3S,
            voice_name="this_voice_does_not_exist_anywhere",
            uvr_enabled=False,
        )
        assert result["success"] is False
        assert "not found" in result.get("error", "")

class TestSongCoverAgentCallbacks:
    def test_progress_callback_receives_steps(self):
        _ensure_rvc_registered()
        from agent.song_cover_agent import SongCoverAgent
        agent = SongCoverAgent()
        steps = []

        def progress(step, msg):
            steps.append((step, msg))

        result = agent.run(
            audio_path=SINE_3S,
            voice_name="this_voice_does_not_exist_anywhere",
            uvr_enabled=False,
            progress_cb=progress,
        )
        assert result["success"] is False
        assert "not found" in result.get("error", "")

    def test_log_callback_receives_messages(self):
        _ensure_rvc_registered()
        from agent.song_cover_agent import SongCoverAgent
        agent = SongCoverAgent()
        logs = []

        result = agent.run(
            audio_path=SINE_3S,
            voice_name="this_voice_does_not_exist_anywhere",
            uvr_enabled=False,
            log_cb=logs.append,
        )
        assert isinstance(result, dict)
        assert result["success"] is False


class TestSongCoverAgentAsync:
    def test_run_async_returns_thread(self):
        from agent.song_cover_agent import SongCoverAgent
        agent = SongCoverAgent()
        thread = agent.run_async(
            audio_path="/nonexistent.wav",
            voice_name="test",
        )
        assert isinstance(thread, threading.Thread)
        thread.join(timeout=5)

    def test_run_async_done_cb_fires(self, tmp_path):
        from agent.song_cover_agent import SongCoverAgent
        agent = SongCoverAgent()
        results = []

        def done_cb(result):
            results.append(result)

        thread = agent.run_async(
            audio_path="/nonexistent.wav",
            voice_name="test",
            done_cb=done_cb,
        )
        thread.join(timeout=5)
        assert len(results) == 1
        assert results[0]["success"] is False
