"""TtsEngine — wraps Microsoft Edge neural TTS (14 Chinese voices)."""
import os
import sys

from .base import BaseEngine

_ENGINE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ENGINE_DIR not in sys.path:
    sys.path.insert(0, _ENGINE_DIR)

from engine import TTS_VOICES, TTS_VOICE_ENTRIES, tts_to_wav  # noqa: E402


class TtsEngine(BaseEngine):
    engine_id = "tts"
    display_name = "Edge-TTS 语音合成"
    description = (
        "Microsoft Edge neural TTS — 14 Chinese voices across Simplified Chinese, "
        "Taiwan Mandarin, and Cantonese. Adjustable speed."
    )
    needs_reference = False
    produces_model = False

    def get_voices(self):
        return {
            name: {
                "engine": "edge-tts",
                "type": "系统",
                **info,
            }
            for name, info in TTS_VOICE_ENTRIES.items()
        }

    def synthesize(self, text, voice, **params):
        """Run edge-tts synthesis. Params: out_path, rate (default "+0%")."""
        out_path = params.get("out_path", "")
        rate = params.get("rate", "+0%")
        if not out_path:
            out_path = os.path.join(os.getcwd(), f"_tts_{voice}.wav")
        return tts_to_wav(text, voice, out_path, rate=rate)
