"""RvcEngine — wraps RVC voice conversion (11 anime character voices)."""
import os
import sys

from .base import BaseEngine

# Import business logic from shared engine module (kept in engine.py for backward compat)
_ENGINE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ENGINE_DIR not in sys.path:
    sys.path.insert(0, _ENGINE_DIR)

from engine import VOICES, F0_METHODS, RVC_DIR, PROJECT_ROOT, run_conversion, get_voice_list  # noqa: E402
from engine import tts_to_wav, prepare_audio, run_uvr, trim_media, load_audio_mono, fmt_time  # noqa: E402,F401
from config import RVC_HUBERT, RVC_WEIGHTS


class RvcEngine(BaseEngine):
    engine_id = "rvc"
    display_name = "RVC 音色转换"
    description = (
        "Retrieval-based Voice Conversion — 11 anime character voices. "
        "Supports text-to-speech + voice conversion, song covers with UVR, "
        "and audio/video input."
    )
    needs_reference = False
    produces_model = True

    def check_dependencies(self):
        missing = []
        hints = []

        if not os.path.isdir(RVC_DIR):
            missing.append("RVC 项目目录不存在")
            hints.append(f"将 RVC 放到 {RVC_DIR}，或在设置中指定路径")
        else:
            if not os.path.isfile(RVC_HUBERT):
                missing.append("HuBERT 基础模型缺失")
                hints.append(f"下载 hubert_base.pt 到 {RVC_HUBERT}")
            if os.path.isdir(RVC_WEIGHTS):
                pths = [f for f in os.listdir(RVC_WEIGHTS) if f.endswith(".pth")]
                if not pths:
                    missing.append("RVC 预训练权重缺失")
                    hints.append(f"下载 pretrained 权重到 {RVC_WEIGHTS}")
            else:
                missing.append("RVC weights 目录不存在")
                hints.append(f"创建 {RVC_WEIGHTS} 并放入预训练权重")

        return len(missing) == 0, missing, hints

    def get_voices(self):
        return {
            name: {
                "engine": "rvc",
                "type": "AI 模型",
                "tags": ["RVC", "音色转换"],
                **info,
            }
            for name, info in get_voice_list().items()
        }

    def synthesize(self, text, voice, **params):
        """Run RVC conversion. Params: mode, audio_path, out_path, pitch, f0_method, etc.
        See engine.run_conversion for full params list.
        """
        voice_info = get_voice_list().get(voice, {})
        p = {
            "mode": params.get("mode", "text"),
            "text": text,
            "audio_path": params.get("audio_path", ""),
            "out_path": params.get("out_path", ""),
            "model_name": voice_info.get("model", params.get("model_name", "")),
            "index_path": voice_info.get("index", params.get("index_path", "")),
            "pitch": int(params.get("pitch", 0)),
            "f0_method": params.get("f0_method", "rmvpe"),
            "index_rate": float(params.get("index_rate", 0.85)),
            "filter_radius": int(params.get("filter_radius", 2)),
            "resample_sr": int(params.get("resample_sr", 0)),
            "rms_mix_rate": float(params.get("rms_mix_rate", 0.2)),
            "protect": float(params.get("protect", 0.25)),
            "tts_voice": params.get("tts_voice", "zh-CN-XiaoxiaoNeural"),
            "tts_speed": int(params.get("tts_speed", 0)),
            "uvr_enabled": bool(params.get("uvr_enabled", False)),
            "start_time": params.get("start_time", ""),
            "end_time": params.get("end_time", ""),
        }
        return run_conversion(p)
