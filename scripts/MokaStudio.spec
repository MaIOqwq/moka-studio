# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec for Moka Studio.
Build with: pyinstaller scripts/MokaStudio.spec
Output: dist/MokaStudio/
"""

import os
import sys
from pathlib import Path

# Project root (where this spec lives)
ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"

# Collect all Python files in src/ for analysis
src_patterns = [
    (str(SRC / "app.py"), "."),
    (str(SRC / "config.py"), "."),
    (str(SRC / "engine.py"), "."),
    (str(SRC / "gsv_engine.py"), "."),
    (str(SRC / "gsv_infer.py"), "."),
]

# Collect packages under src/
hidden_imports = [
    # UI
    "ui", "ui.main_window", "ui.tokens", "ui.theme",
    "ui.pages", "ui.pages.manual_control", "ui.pages.ai_assistant",
    "ui.pages.song_cover", "ui.pages.model_training",
    "ui.pages.model_management", "ui.pages.realtime_vc",
    "ui.advanced_card", "ui.engine_status_banner",
    "ui.engine_setup_dialog", "ui.settings_dialog",
    # Engines
    "engines", "engines.base", "engines.registry",
    "engines.rvc_adapter", "engines.gsv_adapter",
    "engines.moss_adapter", "engines.tts_adapter",
    # Training
    "training", "training.worker", "training.gsv_worker",
    # Realtime
    "realtime", "realtime.pipeline", "realtime.engine",
    # Agent
    "agent", "agent.config", "agent.graph", "agent.tools",
    "agent.song_cover_agent",
    # Third-party packages that PyInstaller may miss
    "keyring.backends.Windows",
    "soundfile",
    "edge_tts",
    "librosa",
    "faiss",
    "onnxruntime",
    "pydub",
    "sentencepiece",
]

# Asset files to bundle
datas = []
assets_dir = ROOT / "assets"
if assets_dir.exists():
    for f in assets_dir.rglob("*"):
        if f.is_file():
            rel = f.relative_to(ROOT)
            datas.append((str(f), str(rel.parent)))

a = Analysis(
    [str(SRC / "app.py")],
    pathex=[str(SRC), str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hidden_imports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter", "matplotlib", "scipy", "pandas",
        "IPython", "jupyter", "notebook",
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=None,
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="MokaStudio",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ROOT / "assets" / "icons" / "app.ico"),
)

# Clean output: one-folder with supporting files
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="MokaStudio",
)
