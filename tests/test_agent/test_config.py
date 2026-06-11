"""Unit tests for agent config — env var + settings.json + .api_key fallback."""
import os
import json
import importlib
import agent.config


def _reload_config():
    importlib.reload(agent.config)


def test_env_var_takes_priority(monkeypatch, tmp_path):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-env-key")
    _reload_config()
    assert agent.config.DEEPSEEK_API_KEY == "sk-env-key"


def test_fallback_to_settings_json(monkeypatch, tmp_path):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.setattr("keyring.get_password", lambda s, a: None)
    settings = {"api_key": "sk-json-key", "api_base_url": "https://custom.api.com", "api_model": "custom-model"}
    settings_path = os.path.join(os.path.dirname(agent.config.__file__), "..", "..", "settings.json")

    orig_exists = os.path.exists
    def fake_exists(p):
        if p == settings_path:
            return True
        cfg_path = os.path.join(os.path.dirname(agent.config.__file__), "..", "..", ".api_key")
        if p == cfg_path:
            return False
        return orig_exists(p)
    monkeypatch.setattr(os.path, "exists", fake_exists)

    orig_open = __builtins__["open"]
    def fake_open(p, *a, **kw):
        if p == settings_path:
            import io
            return io.StringIO(json.dumps(settings))
        return orig_open(p, *a, **kw)
    monkeypatch.setattr("builtins.open", fake_open)

    _reload_config()
    assert agent.config.DEEPSEEK_API_KEY == "sk-json-key"
    assert agent.config.DEEPSEEK_BASE_URL == "https://custom.api.com"
    assert agent.config.DEEPSEEK_MODEL == "custom-model"


def test_fallback_to_api_key_file(monkeypatch, tmp_path):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.setattr("keyring.get_password", lambda s, a: None)
    settings_path = os.path.join(os.path.dirname(agent.config.__file__), "..", "..", "settings.json")
    cfg_path = os.path.join(os.path.dirname(agent.config.__file__), "..", "..", ".api_key")
    def fake_exists(p):
        if p == cfg_path:
            return True
        if p == settings_path:
            return False
        return False
    monkeypatch.setattr(os.path, "exists", fake_exists)
    monkeypatch.setattr("builtins.open", lambda p, *a, **kw: __import__("io").StringIO("sk-file-key") if p == cfg_path else None, raising=False)
    _reload_config()
    assert agent.config.DEEPSEEK_API_KEY == "sk-file-key"


def test_env_takes_priority_over_settings(monkeypatch, tmp_path):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-env-first")
    _reload_config()
    assert agent.config.DEEPSEEK_API_KEY == "sk-env-first"


def test_default_base_url(monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.setattr("keyring.get_password", lambda s, a: None)
    monkeypatch.setattr(os.path, "exists", lambda p: False)
    _reload_config()
    assert agent.config.DEEPSEEK_BASE_URL == "https://api.deepseek.com"


def test_default_model(monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.setattr("keyring.get_password", lambda s, a: None)
    monkeypatch.setattr(os.path, "exists", lambda p: False)
    _reload_config()
    assert agent.config.DEEPSEEK_MODEL == "deepseek-chat"
