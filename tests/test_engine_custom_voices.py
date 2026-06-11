"""Tests for custom voice CRUD in engine.py — register, delete, update, rename."""
import os
import json
import pytest
import engine


class TestCustomVoiceRegister:
    def test_register_adds_voice(self, tmp_path, monkeypatch):
        voices_file = tmp_path / "custom_voices.json"
        monkeypatch.setattr(engine, "_CUSTOM_VOICES_FILE", str(voices_file))
        engine.CUSTOM_VOICES.clear()

        engine.register_voice("my_voice", "model.pth", "index.index", tags=["tag1"])
        assert "my_voice" in engine.CUSTOM_VOICES
        assert engine.CUSTOM_VOICES["my_voice"]["model"] == "model.pth"
        assert engine.CUSTOM_VOICES["my_voice"]["index"] == "index.index"
        assert engine.CUSTOM_VOICES["my_voice"]["tags"] == ["tag1"]
        assert engine.get_voice_list()["my_voice"] is not None

    def test_register_no_tags(self, tmp_path, monkeypatch):
        voices_file = tmp_path / "custom_voices.json"
        monkeypatch.setattr(engine, "_CUSTOM_VOICES_FILE", str(voices_file))
        engine.CUSTOM_VOICES.clear()

        engine.register_voice("untagged", "model.pth")
        assert "tags" not in engine.CUSTOM_VOICES["untagged"]

    def test_register_persists_to_disk(self, tmp_path, monkeypatch):
        voices_file = tmp_path / "custom_voices.json"
        monkeypatch.setattr(engine, "_CUSTOM_VOICES_FILE", str(voices_file))
        engine.CUSTOM_VOICES.clear()

        engine.register_voice("persisted", "model.pth")
        assert voices_file.exists()
        data = json.loads(voices_file.read_text(encoding="utf-8"))
        assert data["persisted"]["model"] == "model.pth"

    def test_register_overwrites_existing(self, tmp_path, monkeypatch):
        voices_file = tmp_path / "custom_voices.json"
        monkeypatch.setattr(engine, "_CUSTOM_VOICES_FILE", str(voices_file))
        engine.CUSTOM_VOICES.clear()

        engine.register_voice("dup", "first.pth")
        engine.register_voice("dup", "second.pth")
        assert engine.CUSTOM_VOICES["dup"]["model"] == "second.pth"


class TestCustomVoiceDelete:
    def test_delete_existing_returns_true(self, tmp_path, monkeypatch):
        voices_file = tmp_path / "custom_voices.json"
        monkeypatch.setattr(engine, "_CUSTOM_VOICES_FILE", str(voices_file))
        engine.CUSTOM_VOICES.clear()

        engine.register_voice("to_delete", "model.pth")
        result = engine.delete_voice("to_delete")
        assert result is True
        assert "to_delete" not in engine.CUSTOM_VOICES
        assert "to_delete" not in engine.get_voice_list()

    def test_delete_nonexistent_returns_false(self, tmp_path, monkeypatch):
        voices_file = tmp_path / "custom_voices.json"
        monkeypatch.setattr(engine, "_CUSTOM_VOICES_FILE", str(voices_file))
        engine.CUSTOM_VOICES.clear()

        result = engine.delete_voice("nonexistent")
        assert result is False

    def test_delete_builtin_voice_returns_false(self, tmp_path, monkeypatch):
        voices_file = tmp_path / "custom_voices.json"
        monkeypatch.setattr(engine, "_CUSTOM_VOICES_FILE", str(voices_file))
        engine.CUSTOM_VOICES.clear()

        result = engine.delete_voice("湊友希那 Yukina")
        assert result is False


class TestCustomVoiceUpdateTags:
    def test_update_existing_returns_true(self, tmp_path, monkeypatch):
        voices_file = tmp_path / "custom_voices.json"
        monkeypatch.setattr(engine, "_CUSTOM_VOICES_FILE", str(voices_file))
        engine.CUSTOM_VOICES.clear()

        engine.register_voice("taggable", "model.pth", tags=["old"])
        result = engine.update_voice_tags("taggable", ["new1", "new2"])
        assert result is True
        assert engine.CUSTOM_VOICES["taggable"]["tags"] == ["new1", "new2"]

    def test_update_nonexistent_returns_false(self, tmp_path, monkeypatch):
        voices_file = tmp_path / "custom_voices.json"
        monkeypatch.setattr(engine, "_CUSTOM_VOICES_FILE", str(voices_file))
        engine.CUSTOM_VOICES.clear()

        result = engine.update_voice_tags("nope", [])
        assert result is False

    def test_update_persists(self, tmp_path, monkeypatch):
        voices_file = tmp_path / "custom_voices.json"
        monkeypatch.setattr(engine, "_CUSTOM_VOICES_FILE", str(voices_file))
        engine.CUSTOM_VOICES.clear()

        engine.register_voice("persisted_tags", "model.pth", tags=["before"])
        engine.update_voice_tags("persisted_tags", ["after"])
        data = json.loads(voices_file.read_text(encoding="utf-8"))
        assert data["persisted_tags"]["tags"] == ["after"]


class TestCustomVoiceRename:
    def test_rename_existing_returns_true(self, tmp_path, monkeypatch):
        voices_file = tmp_path / "custom_voices.json"
        monkeypatch.setattr(engine, "_CUSTOM_VOICES_FILE", str(voices_file))
        engine.CUSTOM_VOICES.clear()

        engine.register_voice("old_name", "model.pth")
        result = engine.rename_voice("old_name", "new_name")
        assert result is True
        assert "old_name" not in engine.CUSTOM_VOICES
        assert "new_name" in engine.CUSTOM_VOICES
        assert engine.CUSTOM_VOICES["new_name"]["model"] == "model.pth"

    def test_rename_nonexistent_returns_false(self, tmp_path, monkeypatch):
        voices_file = tmp_path / "custom_voices.json"
        monkeypatch.setattr(engine, "_CUSTOM_VOICES_FILE", str(voices_file))
        engine.CUSTOM_VOICES.clear()

        result = engine.rename_voice("nobody", "something")
        assert result is False

    def test_rename_to_existing_name_returns_false(self, tmp_path, monkeypatch):
        voices_file = tmp_path / "custom_voices.json"
        monkeypatch.setattr(engine, "_CUSTOM_VOICES_FILE", str(voices_file))
        engine.CUSTOM_VOICES.clear()

        engine.register_voice("voice_a", "model_a.pth")
        engine.register_voice("voice_b", "model_b.pth")
        result = engine.rename_voice("voice_a", "voice_b")
        assert result is False
        assert "voice_a" in engine.CUSTOM_VOICES

    def test_rename_persists(self, tmp_path, monkeypatch):
        voices_file = tmp_path / "custom_voices.json"
        monkeypatch.setattr(engine, "_CUSTOM_VOICES_FILE", str(voices_file))
        engine.CUSTOM_VOICES.clear()

        engine.register_voice("before_rename", "model.pth")
        engine.rename_voice("before_rename", "after_rename")
        data = json.loads(voices_file.read_text(encoding="utf-8"))
        assert "after_rename" in data
        assert "before_rename" not in data


class TestGetVoiceListMerges:
    def test_includes_custom_voices(self, tmp_path, monkeypatch):
        voices_file = tmp_path / "custom_voices.json"
        monkeypatch.setattr(engine, "_CUSTOM_VOICES_FILE", str(voices_file))
        engine.CUSTOM_VOICES.clear()

        engine.register_voice("custom_test", "test.pth")
        merged = engine.get_voice_list()
        assert "custom_test" in merged
        assert "湊友希那 Yukina" in merged  # built-in still there

    def test_builtin_count_present(self):
        voices = engine.get_voice_list()
        assert len(voices) >= 11  # 11 built-in RVC voices
