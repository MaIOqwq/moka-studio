"""Centralized path and runtime configuration for Moka Studio.

All paths flow through this module. Business code imports from here,
never hardcodes drive letters or relative paths.

Convention: engines live under <root>/external/<name>/
           user data lives under <root>/models/ output/ data/

settings.json can override engine paths (for users who already have
RVC/GSV installed elsewhere). The convention path is the fallback.
"""

import sys
import os
import json


# ── Root detection ────────────────────────────────────────────────

def _is_frozen() -> bool:
    return getattr(sys, "frozen", False)


def _root_dir() -> str:
    if _is_frozen():
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


_ROOT = _root_dir()


def _load_settings() -> dict:
    path = os.path.join(_ROOT, "settings.json")
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError):
        return {}


_SETTINGS = _load_settings()


def _engine_path(key: str, relative: str) -> str:
    """settings.json override, else convention path under <root>/external/."""
    val = _SETTINGS.get(key, "")
    if val and os.path.isdir(val):
        return os.path.normpath(val)
    return os.path.join(_ROOT, "external", *relative.split("/"))


# ── External engine directories ───────────────────────────────────

EXTERNAL_RVC = _engine_path("rvc_dir", "RVC/Retrieval-based-Voice-Conversion-WebUI-main")
EXTERNAL_GSV = _engine_path("gsv_dir", "GSV/GPT_SoVITS")

MOSS_DIR = os.path.join(_ROOT, "MOSS-TTS-Nano-src")
AUDIO_TOKENIZER_DIR = os.path.join(_ROOT, "moss_audio_tokenizer")

# ── User-facing directories ───────────────────────────────────────

MODELS_DIR = os.path.join(_ROOT, "models")
MODELS_RVC = os.path.join(MODELS_DIR, "rvc")
MODELS_GSV = os.path.join(MODELS_DIR, "gsv")
MODELS_MOSS = os.path.join(MODELS_DIR, "moss")

OUTPUT_DIR = os.path.join(_ROOT, "output")
OUTPUT_TRAINING = os.path.join(OUTPUT_DIR, "training")
OUTPUT_TRAINING_RVC = os.path.join(OUTPUT_TRAINING, "rvc")
OUTPUT_TRAINING_GSV = os.path.join(OUTPUT_TRAINING, "gsv")
OUTPUT_INFERENCE = os.path.join(OUTPUT_DIR, "inference")
OUTPUT_CACHE = os.path.join(OUTPUT_DIR, "cache")

DATA_DIR = os.path.join(_ROOT, "data")
CUSTOM_VOICES_FILE = os.path.join(DATA_DIR, "custom_voices.json")

ASSETS_DIR = os.path.join(_ROOT, "assets")

# ── Python runtime ────────────────────────────────────────────────

PYTHON_RUNTIME = (
    os.path.join(_ROOT, "runtime", "python-3.11", "python.exe")
    if _is_frozen() else sys.executable
)

# ── Derived RVC paths ─────────────────────────────────────────────

RVC_WEIGHTS = os.path.join(EXTERNAL_RVC, "assets", "weights")
RVC_HUBERT = os.path.join(EXTERNAL_RVC, "assets", "hubert", "hubert_base.pt")
RVC_LOGS = os.path.join(EXTERNAL_RVC, "logs")
RVC_INDICES = os.path.join(EXTERNAL_RVC, "assets", "indices")
RVC_CONFIGS = os.path.join(EXTERNAL_RVC, "configs")

# ── Derived GSV paths ─────────────────────────────────────────────

GSV_MODULE = EXTERNAL_GSV
GSV_GSV_DIR = os.path.dirname(EXTERNAL_GSV)  # parent of GPT_SoVITS (used as cwd for SV script)
GSV_PRETRAINED = os.path.join(GSV_MODULE, "pretrained_models")

GSV_S1_PRETRAINED = os.path.join(GSV_PRETRAINED, "s1v3.ckpt")
GSV_S2G_PRETRAINED = os.path.join(GSV_PRETRAINED, "v2Pro", "s2Gv2ProPlus.pth")
GSV_S2D_PRETRAINED = os.path.join(GSV_PRETRAINED, "v2Pro", "s2Dv2ProPlus.pth")
GSV_BERT_DIR = os.path.join(GSV_PRETRAINED, "chinese-roberta-wwm-ext-large")
GSV_CNHUBERT_DIR = os.path.join(GSV_PRETRAINED, "chinese-hubert-base")
GSV_SV_PRETRAINED = os.path.join(GSV_PRETRAINED, "sv", "pretrained_eres2netv2w24s4ep4.ckpt")
GSV_S2_CONFIG_TEMPLATE = os.path.join(GSV_MODULE, "configs", "s2v2ProPlus.json")
GSV_S1_CONFIG_TEMPLATE = os.path.join(GSV_MODULE, "configs", "s1longer-v2.yaml")
