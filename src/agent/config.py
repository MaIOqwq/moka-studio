"""Agent configuration — API keys, model settings. Reads from settings.json (GUI) or env."""
import os
import json
import keyring

DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEEPSEEK_MODEL = "deepseek-chat"

KEYRING_SERVICE = "MokaStudio"
KEYRING_ACCOUNT = "deepseek-api-key"

# Fallback: check keyring (encrypted storage)
if not DEEPSEEK_API_KEY:
    try:
        DEEPSEEK_API_KEY = keyring.get_password(KEYRING_SERVICE, KEYRING_ACCOUNT) or ""
    except Exception:
        pass

# Fallback: check settings.json (set via GUI Settings dialog)
if not DEEPSEEK_API_KEY:
    settings_path = os.path.join(os.path.dirname(__file__), "..", "..", "settings.json")
    try:
        if os.path.exists(settings_path):
            with open(settings_path, "r", encoding="utf-8") as f:
                settings = json.load(f)
            DEEPSEEK_API_KEY = settings.get("api_key", "")
            DEEPSEEK_BASE_URL = settings.get("api_base_url", DEEPSEEK_BASE_URL)
            DEEPSEEK_MODEL = settings.get("api_model", DEEPSEEK_MODEL)
    except (json.JSONDecodeError, IOError, ValueError):
        pass

# Last resort: legacy .api_key file
if not DEEPSEEK_API_KEY:
    cfg_path = os.path.join(os.path.dirname(__file__), "..", "..", ".api_key")
    if os.path.exists(cfg_path):
        with open(cfg_path) as f:
            DEEPSEEK_API_KEY = f.read().strip()
