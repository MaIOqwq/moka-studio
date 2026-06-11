"""Integration tests for SongCoverAgent pipeline orchestration."""
import pytest
from unittest.mock import MagicMock, patch, PropertyMock


class TestSongCoverAgentInit:
    def test_init_state(self):
        from agent.song_cover_agent import SongCoverAgent
        agent = SongCoverAgent()
        assert agent._cancelled is False
        assert agent._current_step == ""

    def test_cancel_sets_flag(self):
        from agent.song_cover_agent import SongCoverAgent
        agent = SongCoverAgent()
        agent.cancel()
        assert agent._cancelled is True
