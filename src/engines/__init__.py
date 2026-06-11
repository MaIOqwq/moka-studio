"""Moka Studio engine adapters — BaseEngine + Registry + 5 engine implementations."""
from .base import BaseEngine
from .registry import EngineRegistry
from .rvc_adapter import RvcEngine
from .tts_adapter import TtsEngine
from .gsv_adapter import GsvEngine
from .moss_adapter import MossEngine

# Auto-register all engines so GUI and Agent can discover them immediately
EngineRegistry.register(RvcEngine())
EngineRegistry.register(TtsEngine())
EngineRegistry.register(GsvEngine())
EngineRegistry.register(MossEngine())
