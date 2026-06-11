"""GsvEngine — wraps GPT-SoVITS few-shot voice cloning."""
import os
import sys

from .base import BaseEngine

_ENGINE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ENGINE_DIR not in sys.path:
    sys.path.insert(0, _ENGINE_DIR)

from gsv_engine import scan_gsv_models, run_gsv  # noqa: E402
from config import EXTERNAL_GSV, GSV_S2G_PRETRAINED, GSV_S2D_PRETRAINED, GSV_S1_PRETRAINED


class GsvEngine(BaseEngine):
    engine_id = "gsv"
    display_name = "GPT-SoVITS"
    description = (
        "GPT-SoVITS few-shot voice cloning — 5-second reference audio + text produces "
        "natural speech in the reference voice. Supports multilingual mixed input."
    )
    needs_reference = True
    produces_model = True

    def check_dependencies(self):
        missing = []
        hints = []

        if not os.path.isdir(EXTERNAL_GSV):
            missing.append("GPT-SoVITS 项目目录不存在")
            hints.append(f"将 GPT_SoVITS 放到 {EXTERNAL_GSV}，或在设置中指定路径")
        else:
            for name, path in [
                ("S1 预训练模型 (s1v3.ckpt)", GSV_S1_PRETRAINED),
                ("S2G 预训练权重 (s2Gv2ProPlus.pth)", GSV_S2G_PRETRAINED),
                ("S2D 预训练权重 (s2Dv2ProPlus.pth)", GSV_S2D_PRETRAINED),
            ]:
                if not os.path.isfile(path):
                    missing.append(name)
            if missing:
                hints.append("下载 GPT-SoVITS v2Pro 预训练模型到 pretrained_models/")

        return len(missing) == 0, missing, hints

    def get_voices(self):
        models = scan_gsv_models()
        return {
            name: {
                "engine": "gsv",
                "type": "AI 模型",
                "tags": ["GSV", "声音克隆"],
                **info,
            }
            for name, info in models.items()
        }

    def synthesize(self, text, voice, **params):
        """Run GSV inference. Params: model_info (dict), out_path, normal_params, advanced_params."""
        models = scan_gsv_models()
        model_info = params.get("model_info") or models.get(voice, {})
        if not model_info:
            raise ValueError(f"GSV model '{voice}' not found.")
        out_path = params.get("out_path", "")
        if not out_path:
            out_path = os.path.join(os.getcwd(), f"_gsv_{voice}.wav")
        normal_params = params.get("normal_params") or {}
        advanced_params = params.get("advanced_params") or {}
        return run_gsv(text, model_info, out_path, normal_params, advanced_params)
