"""GPT-SoVITS engine -- scans models and runs inference via subprocess."""
import os
import subprocess
import json
import glob

from config import (
    GSV_GSV_DIR as GSV_DIR,
    GSV_MODULE,
    PYTHON_RUNTIME as GSV_PYTHON,
    MODELS_GSV as GSV_MODELS_DIR,
    GSV_PRETRAINED,
    GSV_S1_PRETRAINED as GPT_BASE,
    GSV_S2G_PRETRAINED as SOVITS_BASE,
)

GSV_INFER_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gsv_infer.py")


def _audio_duration(path):
    """Return audio duration in seconds, or 0 on failure."""
    try:
        import soundfile as sf
        info = sf.info(path)
        return info.duration
    except Exception:
        return 0


def _ref_sort_key(path):
    """Sort reference audio: prefer files starting with word chars over punctuation."""
    name = os.path.basename(path)
    if not name:
        return (1, name)
    cp = ord(name[0])
    # Letters, digits, CJK ideographs, kana → priority 0. Punctuation/symbols → priority 1.
    word_start = (
        name[0].isalnum()
        or 0x3040 <= cp <= 0x30FF   # Hiragana + Katakana
        or 0x4E00 <= cp <= 0x9FFF   # CJK Unified Ideographs
        or 0x3400 <= cp <= 0x4DBF   # CJK Extension A
    )
    return (0 if word_start else 1, name)


def _scan_subdir(dir_path):
    ckpt = sorted(glob.glob(os.path.join(dir_path, "*.ckpt")))
    pth = sorted(glob.glob(os.path.join(dir_path, "*.pth")))
    raw_refs = sorted(
        glob.glob(os.path.join(dir_path, "*.mp3"))
        + glob.glob(os.path.join(dir_path, "*.wav"))
    )
    # Filter to 3-10s range (GSV requirement), prefer word-char starters
    valid = [f for f in raw_refs if 3 <= _audio_duration(f) <= 10]
    if valid:
        refs = sorted(valid, key=_ref_sort_key)
    else:
        refs = sorted(raw_refs, key=_ref_sort_key)
    return ckpt, pth, refs


def _build_ref_display(ref_files):
    result = []
    for f in ref_files:
        fname = os.path.basename(f)
        if len(fname) > 40:
            fname = fname[:37] + "..."
        result.append(fname)
    return result


def _add_model(models, name, char_dir, ckpt, pth, refs):
    ref_text = ""
    # Try .txt transcript file first — read its content
    for txt in sorted(glob.glob(os.path.join(char_dir, "*.txt"))):
        try:
            with open(txt, "r", encoding="utf-8") as fh:
                ref_text = fh.read().strip()
        except Exception:
            ref_text = ""
        break
    # Fallback: use reference audio filename (often the transcript for Japanese models)
    if not ref_text and refs:
        ref_text = os.path.splitext(os.path.basename(refs[0]))[0]
    # Truncate overly long prompt text
    if len(ref_text) > 200:
        ref_text = ref_text[:197] + "..."

    models[name] = {
        "dir": char_dir,
        "gpt_weight": ckpt[0],
        "sovits_weight": pth[0],
        "ref_audio": refs[0] if refs else "",
        "ref_audios": refs,
        "ref_display": _build_ref_display(refs),
        "ref_text": ref_text,
    }


def scan_gsv_models():
    models = {}
    if not os.path.isdir(GSV_MODELS_DIR):
        return models

    for name in sorted(os.listdir(GSV_MODELS_DIR)):
        char_dir = os.path.join(GSV_MODELS_DIR, name)
        if not os.path.isdir(char_dir):
            continue

        # Look for subdirectories (multi-model characters)
        subdirs = sorted(
            d for d in os.listdir(char_dir)
            if os.path.isdir(os.path.join(char_dir, d))
        )

        has_sub_models = False
        for sd in subdirs:
            sub_ckpt, sub_pth, sub_refs = _scan_subdir(
                os.path.join(char_dir, sd))
            if sub_ckpt and sub_pth:
                has_sub_models = True
                _add_model(models, f"{name}/{sd}", char_dir,
                          sub_ckpt, sub_pth, sub_refs)

        if not has_sub_models:
            ckpt, pth, refs = _scan_subdir(char_dir)
            # Recursive fallback for flat structure with nested weights
            if not ckpt:
                ckpt = sorted(set(
                    glob.glob(os.path.join(char_dir, "**", "*.ckpt"), recursive=True)
                ))
                pth = sorted(set(
                    glob.glob(os.path.join(char_dir, "**", "*.pth"), recursive=True)
                ))
                refs = sorted(
                    glob.glob(os.path.join(char_dir, "**", "*.mp3"), recursive=True)
                    + glob.glob(os.path.join(char_dir, "**", "*.wav"), recursive=True)
                )
            if ckpt and pth:
                _add_model(models, name, char_dir, ckpt, pth, refs)

    return models


def run_gsv(text, model_info, out_path, normal_params=None,
            advanced_params=None, log_cb=None):
    if not os.path.exists(GSV_PYTHON):
        raise RuntimeError(f"GSV Python not found: {GSV_PYTHON}")
    if not os.path.exists(GSV_INFER_SCRIPT):
        raise RuntimeError(f"GSV infer script not found: {GSV_INFER_SCRIPT}")

    gpt_weight = model_info.get("gpt_weight", "")
    sovits_weight = model_info.get("sovits_weight", "")
    if not gpt_weight or not sovits_weight:
        raise RuntimeError("Missing model weight files for this character")

    ref_audio = model_info.get("ref_audio", "")
    ref_text = model_info.get("ref_text", "")

    n = normal_params or {}
    a = advanced_params or {}

    cmd = [
        GSV_PYTHON, GSV_INFER_SCRIPT,
        "--gpt_weight", gpt_weight,
        "--sovits_weight", sovits_weight,
        "--text", text,
        "--out", out_path,
        "--ref_audio", ref_audio,
        "--text_lang", n.get("text_language", "多语种混合"),
        "--how_to_cut", n.get("how_to_cut", "凑四句一切"),
        "--speed", str(n.get("speed_factor", 1.0)),
        "--pause_second", str(n.get("pause_sec", 0.3)),
        "--top_k", str(a.get("top_k", 15)),
        "--top_p", str(a.get("top_p", 1.0)),
        "--temperature", str(a.get("temperature", 1.0)),
    ]
    if n.get("fix_seed", True):
        cmd.append("--fix_seed")
    if ref_text:
        cmd.extend(["--ref_text", ref_text])

    if log_cb:
        log_cb(f"[GSV] {' '.join(cmd)}")

    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=600,
        cwd=GSV_DIR,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )

    if log_cb:
        for line in proc.stdout.strip().split("\n"):
            if line.strip():
                log_cb(f"[GSV] {line.strip()}")
        for line in proc.stderr.strip().split("\n"):
            if line.strip():
                log_cb(f"[GSV] {line.strip()}")

    if proc.returncode != 0:
        raise RuntimeError(
            f"GSV inference failed (exit {proc.returncode}): {proc.stderr}")

    return out_path
