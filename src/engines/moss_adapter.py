"""MossEngine — wraps MOSS-TTS-Nano zero-shot voice cloning."""
import os
import sys
import threading
import logging
from typing import Dict, Optional

from .base import BaseEngine

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from config import MOSS_DIR as _MOSS_DIR, AUDIO_TOKENIZER_DIR as _AUDIO_TOK_DIR
# Official assets may be at assets/audio or assets/assets/audio (nested clone)
_RAW_ASSETS = os.path.join(_MOSS_DIR, "assets", "audio")
_NESTED_ASSETS = os.path.join(_MOSS_DIR, "assets", "assets", "audio")
_ASSETS_AUDIO_DIR = _RAW_ASSETS if os.path.isdir(_RAW_ASSETS) else _NESTED_ASSETS

_models_lock = threading.Lock()
_model: Optional[object] = None
_tokenizer: Optional[object] = None
_audio_tokenizer: Optional[object] = None
_inv_freq_fixed = False

log = logging.getLogger(__name__)


def _fix_inv_freq(model):
    """Recompute RoPE inv_freq with float64 precision for cross-process determinism.

    The rotary embedding inv_freq buffers are marked persistent=False and
    computed in float32 during __init__, which produces different values
    between processes on some CPU/hardware. float64 recomputation is bit-
    identical every time.
    """
    import torch
    for name, buf in model.named_buffers():
        if "rotary_emb.inv_freq" in name:
            parts = name.split(".")
            module = model
            for p in parts[:-1]:
                module = getattr(module, p)
            base = getattr(module, "base", 10000.0)
            dim = getattr(module, "dim", 64)
            inv_freq = 1.0 / (base ** (torch.arange(0, dim, 2, dtype=torch.float64, device=buf.device) / dim))
            buf.copy_(inv_freq.to(dtype=buf.dtype))


def _ensure_models():
    global _model, _tokenizer, _audio_tokenizer, _inv_freq_fixed
    if _model is not None:
        return
    with _models_lock:
        if _model is not None:
            return
        import torch
        import importlib

        _moss_parent = os.path.dirname(_MOSS_DIR)
        if _moss_parent not in sys.path:
            sys.path.insert(0, _moss_parent)

        # HuggingFace trust_remote_code imports configuration_moss_audio_tokenizer
        # as a top-level module; the directory must be on sys.path.
        if _AUDIO_TOK_DIR not in sys.path:
            sys.path.insert(0, _AUDIO_TOK_DIR)

        _pkg = importlib.import_module("MOSS-TTS-Nano")
        MossTTSNanoForCausalLM = _pkg.MossTTSNanoForCausalLM
        MossTTSNanoSentencePieceTokenizer = _pkg.MossTTSNanoSentencePieceTokenizer

        torch.manual_seed(42)
        device = "cuda" if torch.cuda.is_available() else "cpu"
        _model = MossTTSNanoForCausalLM.from_pretrained(
            _MOSS_DIR,
            trust_remote_code=True,
            torch_dtype=torch.float32,
        )
        _model.to(device)
        _fix_inv_freq(_model)
        _model._set_attention_implementation("sdpa")
        _model.eval()

        _tokenizer = MossTTSNanoSentencePieceTokenizer.from_pretrained(_MOSS_DIR)
        _audio_tokenizer = _model._load_audio_tokenizer(
            audio_tokenizer_pretrained_name_or_path=_AUDIO_TOK_DIR,
            device=torch.device(device),
        )


def _find_reference_wavs() -> Dict[str, str]:
    """Scan reference audio directories for voice cloning sources."""
    result = {}
    search_dirs = [
        _ASSETS_AUDIO_DIR,
        os.path.join(os.path.dirname(_SRC_DIR), "output", "rvc"),
        os.path.join(os.path.dirname(_SRC_DIR), "output", "gsv"),
        os.path.join(os.path.dirname(_SRC_DIR), "output", "moss_refs"),
    ]
    for search_dir in search_dirs:
        resolved = os.path.abspath(search_dir)
        if not os.path.isdir(resolved):
            continue
        for root, _dirs, files in os.walk(resolved):
            for f in files:
                if f.lower().endswith((".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aac", ".opus")):
                    full = os.path.join(root, f)
                    display = os.path.splitext(f)[0]
                    parent = os.path.basename(root)
                    key = f"{parent}/{display}" if parent not in ("audio", "moca", "rvc", "gsv") else display
                    if key not in result:
                        result[key] = full
    return result


class MossEngine(BaseEngine):
    engine_id = "moss"
    display_name = "MOSS-TTS-Nano"
    description = (
        "MOSS-TTS-Nano zero-shot voice cloning — 0.1B params, CPU-friendly, 48kHz stereo. "
        "Clone any voice from a short reference audio clip."
    )
    needs_reference = True
    produces_model = False

    def check_dependencies(self):
        missing = []
        hints = []

        if not os.path.isdir(_MOSS_DIR):
            missing.append("MOSS-TTS-Nano 源码目录不存在")
            hints.append(f"克隆 MOSS-TTS-Nano 到 {_MOSS_DIR}")
        elif not os.path.isdir(os.path.join(_MOSS_DIR, "moss_tts_nano")):
            missing.append("moss_tts_nano Python 模块缺失")
            hints.append("检查 MOSS-TTS-Nano 仓库是否完整")

        if not os.path.isdir(_AUDIO_TOK_DIR):
            missing.append("moss_audio_tokenizer 目录不存在")
            hints.append(f"克隆 moss_audio_tokenizer 到 {_AUDIO_TOK_DIR}")

        return len(missing) == 0, missing, hints

    def get_voices(self):
        refs = _find_reference_wavs()
        return {
            name: {
                "engine": "moss",
                "type": "声音克隆",
                "tags": ["MOSS", "零样本克隆", "多语言"],
                "reference_path": path,
            }
            for name, path in refs.items()
        }

    def synthesize(self, text: str, voice: str = "", **params) -> str:
        _ensure_models()

        out_path = params.get("out_path", "")
        if not out_path:
            out_path = os.path.join(os.getcwd(), "_moss_output.wav")

        ref_path = params.get("reference_path", "") or params.get("ref_audio", "")
        if not ref_path and voice:
            all_voices = _find_reference_wavs()
            vinfo = all_voices.get(voice, {})
            ref_path = vinfo if isinstance(vinfo, str) else vinfo.get("reference_path", "")
        if not ref_path:
            raise ValueError("MOSS voice_clone requires reference_path or a known voice name.")

        do_sample = params.get("do_sample", True)
        text_temperature = float(params.get("text_temperature", 1.0))
        audio_temperature = float(params.get("audio_temperature", 0.8))
        text_top_p = float(params.get("text_top_p", 1.0))
        audio_top_p = float(params.get("audio_top_p", 0.95))
        text_top_k = int(params.get("text_top_k", 50))
        audio_top_k = int(params.get("audio_top_k", 25))
        audio_repetition_penalty = float(params.get("audio_repetition_penalty", 1.2))
        voice_clone_max_text_tokens = int(params.get("voice_clone_max_text_tokens", 75))
        max_frames = int(params.get("max_frames", 0)) or max(150, len(text) * 5)
        min_new_frames = int(params.get("min_new_frames", 0))
        if min_new_frames <= 0:
            # Force at least ~2 seconds of audio; model often stops too early otherwise
            min_new_frames = max(20, int(len(text) * 2))

        # Backward compat: bare "temperature" / "top_p" / "top_k" apply to both
        if "temperature" in params and "text_temperature" not in params:
            text_temperature = float(params["temperature"])
        if "top_p" in params and "text_top_p" not in params:
            text_top_p = float(params["top_p"])
        if "top_k" in params and "text_top_k" not in params:
            text_top_k = int(params["top_k"])

        seed = params.get("seed", None)
        if seed is not None:
            import torch
            torch.manual_seed(int(seed))

        log.info("MOSS synthesize: text=%s ref=%s do_sample=%s max_frames=%s",
                 text[:50], os.path.basename(ref_path), do_sample, max_frames)

        for event in _model.inference_stream(
            text=text,
            output_audio_path=out_path,
            mode="voice_clone",
            reference_audio_path=ref_path,
            audio_tokenizer=_audio_tokenizer,
            text_tokenizer=_tokenizer,
            max_new_frames=max_frames,
            voice_clone_max_text_tokens=voice_clone_max_text_tokens,
            do_sample=do_sample,
            text_temperature=text_temperature,
            audio_temperature=audio_temperature,
            text_top_p=text_top_p,
            audio_top_p=audio_top_p,
            text_top_k=text_top_k,
            audio_top_k=audio_top_k,
            audio_repetition_penalty=audio_repetition_penalty,
            use_kv_cache=True,
            min_new_frames=min_new_frames,
        ):
            if event.get("type") == "result":
                return event.get("audio_path", out_path)

        return out_path
