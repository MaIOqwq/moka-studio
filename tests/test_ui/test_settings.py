"""Unit tests for settings persistence — load/save roundtrip, env fallback."""
import json
import os
import keyring
import ui.settings_dialog as sd


class TestLoadSettings:
    def test_returns_defaults_when_no_file(self, tmp_path, monkeypatch):
        monkeypatch.setattr(keyring, "get_password", lambda s, a: None)
        old = sd.SETTINGS_PATH
        sd.SETTINGS_PATH = str(tmp_path / "nonexistent.json")
        try:
            assert not os.path.exists(sd.SETTINGS_PATH)
            result = sd.load_settings()
            assert result["auto_play"] is True
            assert result["default_seed"] == 42
            assert result["api_key"] == ""
        finally:
            sd.SETTINGS_PATH = old

    def test_merges_with_defaults(self, tmp_path, monkeypatch):
        monkeypatch.setattr(keyring, "get_password", lambda s, a: None)
        old = sd.SETTINGS_PATH
        p = tmp_path / "partial.json"
        with open(str(p), "w", encoding="utf-8") as f:
            json.dump({"auto_play": False}, f)
        sd.SETTINGS_PATH = str(p)
        try:
            result = sd.load_settings()
            assert result["auto_play"] is False
            assert result["default_seed"] == 42
        finally:
            sd.SETTINGS_PATH = old

    def test_corrupt_json_falls_back_to_defaults(self, tmp_path, monkeypatch):
        monkeypatch.setattr(keyring, "get_password", lambda s, a: None)
        old = sd.SETTINGS_PATH
        p = tmp_path / "corrupt.json"
        with open(str(p), "w", encoding="utf-8") as f:
            f.write("not valid json{{{")
        sd.SETTINGS_PATH = str(p)
        try:
            result = sd.load_settings()
            assert result["auto_play"] is True
        finally:
            sd.SETTINGS_PATH = old


class TestSaveSettings:
    def test_roundtrip(self, tmp_path, monkeypatch):
        stored_key = [None]

        def mock_set(svc, acct, key):
            stored_key[0] = key

        def mock_get(svc, acct):
            return stored_key[0]

        monkeypatch.setattr(keyring, "set_password", mock_set)
        monkeypatch.setattr(keyring, "get_password", mock_get)
        monkeypatch.setattr(keyring, "delete_password", lambda s, a: None)

        old = sd.SETTINGS_PATH
        p = tmp_path / "settings.json"
        sd.SETTINGS_PATH = str(p)
        try:
            data = {"api_key": "sk-test", "auto_play": False, "default_seed": 123}
            sd.save_settings(data)
            loaded = sd.load_settings()
            assert loaded["api_key"] == "sk-test"
            assert loaded["auto_play"] is False
            assert loaded["default_seed"] == 123
        finally:
            sd.SETTINGS_PATH = old


class TestGetApiKey:
    def test_returns_env_var(self, monkeypatch, tmp_path):
        monkeypatch.setattr(keyring, "get_password", lambda s, a: None)
        old = sd.SETTINGS_PATH
        monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-from-env")
        sd.SETTINGS_PATH = str(tmp_path / "nonexistent.json")
        try:
            assert sd.get_api_key() == "sk-from-env"
        finally:
            sd.SETTINGS_PATH = old

    def test_falls_back_to_settings(self, monkeypatch, tmp_path):
        stored_key = [None]

        def mock_set(svc, acct, key):
            stored_key[0] = key

        def mock_get(svc, acct):
            return stored_key[0]

        monkeypatch.setattr(keyring, "set_password", mock_set)
        monkeypatch.setattr(keyring, "get_password", mock_get)
        monkeypatch.setattr(keyring, "delete_password", lambda s, a: None)
        monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)

        old = sd.SETTINGS_PATH
        p = tmp_path / "settings.json"
        sd.SETTINGS_PATH = str(p)
        try:
            sd.save_settings({"api_key": "sk-from-keyring"})
            assert sd.get_api_key() == "sk-from-keyring"
        finally:
            sd.SETTINGS_PATH = old


class TestHasApiKey:
    def test_false_when_empty(self, monkeypatch, tmp_path):
        monkeypatch.setattr(keyring, "get_password", lambda s, a: None)
        old = sd.SETTINGS_PATH
        monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
        sd.SETTINGS_PATH = str(tmp_path / "nonexistent.json")
        try:
            assert sd.has_api_key() is False
        finally:
            sd.SETTINGS_PATH = old
