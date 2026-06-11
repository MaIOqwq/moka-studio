"""
Moka Studio shared engine — business logic only, no UI dependencies.
Used by both the old tkinter GUI (gui.py) and the new PySide6 GUI (app.py).
"""
import sys
import os
import threading
import asyncio
import subprocess

# Fix PyTorch 2.6+ weights_only default incompatible with fairseq checkpoints.
# Must be module-level so ALL downstream torch.load calls use weights_only=False
# (hubert loading in vc_single happens after _get_vc returns).
import torch
_orig_torch_load = torch.load
def _patched_torch_load(*args, **kwargs):
    kwargs.setdefault("weights_only", False)
    return _orig_torch_load(*args, **kwargs)
torch.load = _patched_torch_load

# ── Paths ────────────────────────────────────────────

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(_SRC_DIR)

from config import EXTERNAL_RVC as RVC_DIR

PYTHON_EXE = sys.executable

# ── Config ────────────────────────────────────────────

VOICES = {
    "湊友希那 Yukina": {
        "model": "Yukina_v2.pth",
        "index": r"logs\Yukina_v2\added_IVF256_Flat_nprobe_1_Yukina_v2_v2.index",
        "description": "Roselia 主唱，清亮有力的高音，适合燃曲和 J-Rock",
        "tags": ["RVC", "音色转换", "女声", "高音", "清亮", "有力", "燃曲"],
    },
    "青叶摩卡 Moca": {
        "model": "Moca_v2_48k.pth",
        "index": r"logs\Moca_v2_48k\added_IVF256_Flat_nprobe_1_Moca_v2_48k_v2.index",
        "description": "Afterglow 吉他手，温暖慵懒的少女音，适合轻快曲风",
        "tags": ["RVC", "音色转换", "女声", "温暖", "慵懒", "少女"],
    },
    "千早爱音 Anon": {
        "model": "Anon-local.pth",
        "index": r"logs\Anon-local\added_IVF256_Flat_nprobe_1_Anon-local_v2.index",
        "description": "MyGO!!!!! 成员，活泼元气少女音，适合快节奏流行曲",
        "tags": ["RVC", "音色转换", "女声", "活泼", "元气", "少女"],
    },
    "要楽奈 Rana": {
        "model": "rana-cloud.pth",
        "index": r"logs\rana-cloud\added_IVF1021_Flat_nprobe_1_rana-cloud_v2.index",
        "description": "MyGO!!!!! 吉他手，帅气空灵的声线，适合氛围感歌曲",
        "tags": ["RVC", "音色转换", "女声", "帅气", "空灵", "神秘"],
    },
    "椎名立希 Taki": {
        "model": "Taki-local.pth",
        "index": r"logs\Taki-local\added_IVF3752_Flat_nprobe_1_Taki-local_v2.index",
        "description": "MyGO!!!!! 鼓手，有力清亮的成熟女声，适合情绪爆发曲",
        "tags": ["RVC", "音色转换", "女声", "有力", "清亮", "御姐"],
    },
    "長崎そよ Soyo": {
        "model": "Soyo-normal-local.pth",
        "index": r"logs\Soyo-normal-local\added_IVF2071_Flat_nprobe_1_Soyo-normal-local_v2.index",
        "description": "MyGO!!!!! 贝斯手，温柔优雅的大小姐音色，适合抒情慢歌",
        "tags": ["RVC", "音色转换", "女声", "温柔", "优雅", "抒情"],
    },
    "高松燈 Tomori (说话)": {
        "model": "tomori-speak-local.pth",
        "index": r"logs\tomori-speak-local\added_IVF3156_Flat_nprobe_1_tomori-speak_v2.index",
        "description": "MyGO!!!!! 主唱说话音色，轻柔脆弱的少女声线",
        "tags": ["RVC", "音色转换", "女声", "轻柔", "脆弱", "少女", "说话"],
    },
    "高松燈 Tomori (唱歌)": {
        "model": "tomori-sing-cloud.pth",
        "index": r"logs\tomori-sing-cloud\added_IVF1180_Flat_nprobe_1_tomori-sing-cloud_v2.index",
        "description": "MyGO!!!!! 主唱唱歌音色，情感爆发力强的高音，适合情感充沛的歌曲",
        "tags": ["RVC", "音色转换", "女声", "情感", "爆发", "高音"],
    },
    "初音未来 Miku": {
        "model": "infamous_miku_v2.pth",
        "index": r"logs\infamous_miku_v2\added_IVF2983_Flat_nprobe_1_infamous_miku_v2_v2.index",
        "description": "虚拟歌姬，电子质感的明亮少女音，适合电子流行曲",
        "tags": ["RVC", "音色转换", "女声", "电子", "明亮", "少女"],
    },
    "東海帝王 Tokai Teio": {
        "model": "uma-Tokai_Teio.pth",
        "index": r"logs\uma-Tokai_Teio\added_IVF256_Flat_nprobe_1_uma-Tokai_Teio_v2.index",
        "description": "赛马娘角色，元气热血的少年音，适合燃曲和快节奏歌曲",
        "tags": ["RVC", "音色转换", "女声", "元气", "热血", "燃曲"],
    },
    "钟离 Zhongli": {
        "model": "zhongli_rmvpe.pth",
        "index": r"logs\zhongli_rmvpe\added_IVF1059_Flat_nprobe_1_zhongli_rmvpe_v2.index",
        "description": "原神角色，低沉沉稳的成熟男声，适合抒情慢歌和叙事",
        "tags": ["RVC", "音色转换", "男声", "低沉", "沉稳", "温柔", "抒情"],
    },
}

# Custom/user-trained voices (persisted to JSON)
_CUSTOM_VOICES_FILE = os.path.join(PROJECT_ROOT, "custom_voices.json")

def _load_custom_voices():
    if os.path.exists(_CUSTOM_VOICES_FILE):
        try:
            import json
            with open(_CUSTOM_VOICES_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}

def _save_custom_voices(data):
    import json
    with open(_CUSTOM_VOICES_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

CUSTOM_VOICES = _load_custom_voices()

def get_voice_list():
    """Return merged built-in + custom voices dict."""
    merged = dict(VOICES)
    merged.update(CUSTOM_VOICES)
    return merged

def register_voice(name, model_path, index_path="", tags=None):
    """Register a newly trained voice. Persists to disk."""
    entry = {"model": model_path, "index": index_path}
    if tags:
        entry["tags"] = tags
    CUSTOM_VOICES[name] = entry
    _save_custom_voices(CUSTOM_VOICES)


def update_voice_tags(name, tags):
    """Update tags for a custom voice. Returns True if updated."""
    if name not in CUSTOM_VOICES:
        return False
    CUSTOM_VOICES[name]["tags"] = tags
    _save_custom_voices(CUSTOM_VOICES)
    return True


def delete_voice(name):
    """Delete a custom voice. Returns True if deleted, False if not found/built-in."""
    if name not in CUSTOM_VOICES:
        return False
    del CUSTOM_VOICES[name]
    _save_custom_voices(CUSTOM_VOICES)
    return True


def rename_voice(old_name, new_name):
    """Rename a custom voice. Returns True if renamed, False if not found/built-in."""
    if old_name not in CUSTOM_VOICES or new_name in CUSTOM_VOICES:
        return False
    CUSTOM_VOICES[new_name] = CUSTOM_VOICES.pop(old_name)
    _save_custom_voices(CUSTOM_VOICES)
    return True

F0_METHODS = ["rmvpe", "harvest", "crepe", "fcpe"]
TTS_VOICES = [
    "zh-CN-XiaoxiaoNeural",
    "zh-CN-XiaoyiNeural",
    "zh-CN-XiaobeiNeural",
    "zh-CN-XiaoniNeural",
    "zh-CN-YunxiNeural",
    "zh-CN-YunjianNeural",
    "zh-CN-YunxiaNeural",
    "zh-CN-YunyangNeural",
    "zh-TW-HsiaoChenNeural",
    "zh-TW-HsiaoYuNeural",
    "zh-TW-YunJheNeural",
    "zh-HK-HiuGaaiNeural",
    "zh-HK-HiuMaanNeural",
    "zh-HK-WanLungNeural",
]
TTS_VOICE_ENTRIES = {
    # ── 简体中文 (zh-CN) ──
    "晓晓 Xiaoxiao": {
        "engine": "edge-tts", "type": "系统",
        "tags": ["女声", "温暖", "标准"],
        "tts_voice": "zh-CN-XiaoxiaoNeural",
    },
    "晓伊 Xiaoyi": {
        "engine": "edge-tts", "type": "系统",
        "tags": ["女声", "可爱", "活泼"],
        "tts_voice": "zh-CN-XiaoyiNeural",
    },
    "晓北 Xiaobei": {
        "engine": "edge-tts", "type": "系统",
        "tags": ["女声", "东北话", "方言"],
        "tts_voice": "zh-CN-XiaobeiNeural",
    },
    "晓妮 Xiaoni": {
        "engine": "edge-tts", "type": "系统",
        "tags": ["女声", "温柔", "亲切"],
        "tts_voice": "zh-CN-XiaoniNeural",
    },
    "云希 Yunxi": {
        "engine": "edge-tts", "type": "系统",
        "tags": ["男声", "温柔", "磁性"],
        "tts_voice": "zh-CN-YunxiNeural",
    },
    "云健 Yunjian": {
        "engine": "edge-tts", "type": "系统",
        "tags": ["男声", "阳光", "清晰"],
        "tts_voice": "zh-CN-YunjianNeural",
    },
    "云夏 Yunxia": {
        "engine": "edge-tts", "type": "系统",
        "tags": ["男声", "成熟", "稳重"],
        "tts_voice": "zh-CN-YunxiaNeural",
    },
    "云扬 Yunyang": {
        "engine": "edge-tts", "type": "系统",
        "tags": ["男声", "新闻", "播音"],
        "tts_voice": "zh-CN-YunyangNeural",
    },
    # ── 繁体中文-台湾 (zh-TW) ──
    "曉臻 HsiaoChen": {
        "engine": "edge-tts", "type": "系统",
        "tags": ["女声", "台湾", "自然"],
        "tts_voice": "zh-TW-HsiaoChenNeural",
    },
    "曉雨 HsiaoYu": {
        "engine": "edge-tts", "type": "系统",
        "tags": ["女声", "台湾", "甜美"],
        "tts_voice": "zh-TW-HsiaoYuNeural",
    },
    "雲哲 YunJhe": {
        "engine": "edge-tts", "type": "系统",
        "tags": ["男声", "台湾", "沉稳"],
        "tts_voice": "zh-TW-YunJheNeural",
    },
    # ── 繁体中文-香港 (zh-HK) ──
    "曉佳 HiuGaai": {
        "engine": "edge-tts", "type": "系统",
        "tags": ["女声", "香港", "粤语"],
        "tts_voice": "zh-HK-HiuGaaiNeural",
    },
    "曉曼 HiuMaan": {
        "engine": "edge-tts", "type": "系统",
        "tags": ["女声", "香港", "粤语"],
        "tts_voice": "zh-HK-HiuMaanNeural",
    },
    "雲龍 WanLung": {
        "engine": "edge-tts", "type": "系统",
        "tags": ["男声", "香港", "粤语"],
        "tts_voice": "zh-HK-WanLungNeural",
    },
}

# ── Lazy RVC loader ───────────────────────────────────

_vc = None
_vc_lock = threading.Lock()
_current_model = None


def _get_vc():
    global _vc
    if _vc is not None:
        return _vc
    with _vc_lock:
        if _vc is not None:
            return _vc
        _saved_argv = sys.argv.copy()
        sys.argv = ["moka-studio-engine.py"]
        os.chdir(RVC_DIR)
        sys.path.insert(0, RVC_DIR)
        os.environ["weight_root"] = "assets/weights"
        os.environ["index_root"] = "logs"
        os.environ["rmvpe_root"] = "assets/rmvpe"
        os.environ["weight_uvr5_root"] = "assets/uvr5_weights"
        os.environ["outside_index_root"] = "assets/indices"
        try:
            from dotenv import load_dotenv
            load_dotenv()
            from configs.config import Config
            from infer.modules.vc.modules import VC
            cfg = Config()
            _vc = VC(cfg)
            _vc.hubert_model = None
            return _vc
        finally:
            sys.argv = _saved_argv


# ── Audio helpers ─────────────────────────────────────

def _decode_and_resample_to_mono(filepath, target_sr=16000):
    """Decode any audio/video file to mono float32 numpy array at target_sr via av."""
    import av
    import numpy as np

    resampler = av.AudioResampler(format="flt", layout="mono", rate=target_sr)
    container = av.open(filepath)
    frames = []
    for frame in container.decode(audio=0):
        for f in resampler.resample(frame):
            frames.append(f.to_ndarray())
    container.close()

    if not frames:
        raise RuntimeError("无法解码音频文件" if target_sr != 8000 else "文件无音频流")

    audio = np.concatenate(frames, axis=1).flatten()
    return audio


def _normalize_and_write(audio, out_wav, target_sr=16000):
    """Peak-normalize audio and write to WAV."""
    import numpy as np
    import soundfile as sf

    amax = np.abs(audio).max()
    if amax > 0:
        audio = audio / amax * 0.95
    sf.write(out_wav, audio.astype(np.float32), target_sr)
    return out_wav


def tts_to_wav(text, voice, out_wav, rate="+0%"):
    import edge_tts
    import asyncio
    import numpy as np

    tmp_mp3 = os.path.join(os.getcwd(), "_gui_tts.mp3")

    async def run():
        comm = edge_tts.Communicate(text, voice, rate=rate)
        await comm.save(tmp_mp3)

    asyncio.run(run())

    audio = _decode_and_resample_to_mono(tmp_mp3, 16000)
    os.unlink(tmp_mp3)
    return _normalize_and_write(audio, out_wav, 16000)


def prepare_audio(src_path, out_wav):
    audio = _decode_and_resample_to_mono(src_path, 16000)
    return _normalize_and_write(audio, out_wav, 16000)


def run_uvr(src_path, out_dir):
    import soundfile as sf
    import numpy as np
    import torch
    from demucs import pretrained
    from demucs.apply import apply_model
    from demucs.audio import convert_audio

    # Use PyAV for all formats (soundfile doesn't support MP3/M4A/etc.)
    import av
    container = av.open(src_path)
    audio_stream = container.streams.audio[0]
    sr = audio_stream.rate

    frames = []
    for frame in container.decode(audio=0):
        frames.append(frame.to_ndarray())  # [channels, samples]
    container.close()

    if not frames:
        raise RuntimeError(f"无法解码音频: {src_path}")

    wav = np.concatenate(frames, axis=1)  # [channels, total_samples]
    wav = torch.tensor(wav, dtype=torch.float32)
    if wav.dim() == 1:
        wav = wav.unsqueeze(0)

    model = pretrained.get_model("htdemucs")
    model.eval()
    wav = convert_audio(wav, sr, model.samplerate, model.audio_channels)

    with torch.no_grad():
        sources = apply_model(model, wav[None], device="cpu", progress=True)

    # sources shape: [batch, sources, channels, samples]
    vocals_idx = model.sources.index("vocals")
    vocals = sources[0, vocals_idx]  # [channels, samples]

    stem_dir = os.path.join(out_dir, "htdemucs",
                            os.path.splitext(os.path.basename(src_path))[0])
    os.makedirs(stem_dir, exist_ok=True)
    vocals_path = os.path.join(stem_dir, "vocals.wav")

    wav_out = vocals.numpy().T  # [samples, channels]
    sf.write(vocals_path, wav_out, model.samplerate)

    # Build accompaniment = sum of all non-vocal stems
    acc = sum(sources[0, i] for i in range(len(model.sources)) if i != vocals_idx)
    acc_path = os.path.join(stem_dir, "accompaniment.wav")
    sf.write(acc_path, acc.numpy().T, model.samplerate)

    if not os.path.exists(vocals_path):
        raise RuntimeError(f"UVR output not found: {vocals_path}")
    return vocals_path, acc_path


def trim_media(src_path, start, end, out_path):
    ffmpeg_bin = os.path.join(os.path.dirname(PYTHON_EXE), "Scripts", "ffmpeg.exe")
    if not os.path.exists(ffmpeg_bin):
        ffmpeg_bin = "ffmpeg"

    cmd = [ffmpeg_bin]
    if start:
        cmd += ["-ss", start.strip()]
    cmd += ["-i", src_path]
    if end:
        cmd += ["-to", end.strip()]
    cmd += ["-vn", "-acodec", "pcm_s16le", "-ar", "44100", "-ac", "2",
            out_path, "-y"]
    subprocess.run(cmd, capture_output=True, check=True)
    return out_path


def load_audio_mono(filepath, target_sr=8000):
    import numpy as np
    import soundfile as sf

    ext = os.path.splitext(filepath)[1].lower()

    if ext in {'.wav', '.flac', '.ogg'}:
        audio, sr = sf.read(filepath, dtype='float32')
        if audio.ndim > 1:
            audio = audio.mean(axis=1)
    elif ext in {'.mp3', '.m4a', '.mp4', '.avi', '.mkv', '.mov', '.webm',
                 '.flv', '.wmv', '.m4v'}:
        try:
            audio = _decode_and_resample_to_mono(filepath, target_sr)
            return audio.astype(np.float32), target_sr
        except ImportError:
            # Fallback: use ffmpeg to convert to temp WAV
            import subprocess
            import tempfile
            tmp = tempfile.NamedTemporaryFile(suffix='.wav', delete=False)
            tmp.close()
            try:
                subprocess.run(
                    ["ffmpeg", "-i", filepath, "-vn", "-acodec", "pcm_s16le",
                     "-ar", str(target_sr), "-ac", "1", tmp.name, "-y"],
                    capture_output=True, check=True)
                audio, sr = sf.read(tmp.name, dtype='float32')
                if audio.ndim > 1:
                    audio = audio.mean(axis=1)
                return audio.astype(np.float32), target_sr
            finally:
                try:
                    os.unlink(tmp.name)
                except OSError:
                    pass
    else:
        audio, sr = sf.read(filepath, dtype='float32')
        if audio.ndim > 1:
            audio = audio.mean(axis=1)

    if sr != target_sr:
        n = int(len(audio) * target_sr / sr)
        indices = np.linspace(0, len(audio) - 1, n)
        audio = np.interp(indices, np.arange(len(audio)), audio)
    return audio.astype(np.float32), target_sr


def fmt_time(seconds):
    if seconds < 0:
        seconds = 0
    m = int(seconds // 60)
    s = int(seconds % 60)
    return f"{m:02d}:{s:02d}"


# ── Conversion pipeline ───────────────────────────────

def run_conversion(p, log_cb=None, status_cb=None):
    """Run full TTS+RVC pipeline. p = params dict, callbacks receive (msg,)."""
    import time
    import soundfile as sf
    global _current_model

    def log(msg):
        if log_cb:
            log_cb(msg)

    def status(msg, color=None):
        if status_cb:
            status_cb(msg, color)

    tmp_wav = None
    try:
        t0 = time.time()

        if p["mode"] == "text":
            log("=" * 50)
            log(f"TTS 输入: {p['text'][:50]}...")
            status("TTS 语音合成中...", "info")
            tmp_wav = os.path.join(os.getcwd(), "_gui_input.wav")
            rate_str = f"{p.get('tts_speed', 0):+d}%"
            tts_to_wav(p["text"], p["tts_voice"], tmp_wav, rate=rate_str)
            log(f"[1/2] TTS 完成 ({time.time() - t0:.1f}s)")
        else:
            log("=" * 50)
            ext = os.path.splitext(p["audio_path"])[1].lower()
            is_video = ext in {'.mp4', '.avi', '.mkv', '.mov', '.webm',
                               '.flv', '.wmv', '.m4v'}
            file_type = "视频" if is_video else "音频"
            log(f"加载{file_type}: {p['audio_path']}")
            status("预处理中...", "info")

            src_path = p["audio_path"]
            has_trim = bool(p.get("start_time") or p.get("end_time"))
            has_uvr = p.get("uvr_enabled")

            if has_trim:
                trimmed_wav = os.path.join(os.getcwd(), "_gui_trimmed.wav")
                trim_start = p["start_time"]
                trim_end = p["end_time"]
                log(f"  裁剪: {trim_start or '00:00'} → {trim_end or '结尾'}")
                trim_media(src_path, trim_start, trim_end, trimmed_wav)
                src_path = trimmed_wav

            if has_uvr:
                total_steps = 3 + (1 if has_trim else 0)
                log(f"[1/{total_steps}] 人声分离 (UVR)...")
                status("UVR 人声分离中...", "info")
                uvr_dir = os.path.join(os.getcwd(), "_gui_uvr")
                vocals_path, _ = run_uvr(src_path, uvr_dir)
                log(f"  人声提取完成 ({time.time() - t0:.1f}s)")
                tmp_wav = os.path.join(os.getcwd(), "_gui_input.wav")
                prepare_audio(vocals_path, tmp_wav)
                log(f"[2/{total_steps}] 音频预处理完成 ({time.time() - t0:.1f}s)")
            else:
                total_steps = 2 + (1 if has_trim else 0)
                step = 2 if has_trim else 1
                tmp_wav = os.path.join(os.getcwd(), "_gui_input.wav")
                prepare_audio(src_path, tmp_wav)
                log(f"[{step}/{total_steps}] 音频预处理完成 ({time.time() - t0:.1f}s)")

        has_trim_final = bool(p.get("start_time") or p.get("end_time"))
        has_uvr_final = p.get("uvr_enabled")
        if has_uvr_final:
            step_tag = f"{3 + (1 if has_trim_final else 0)}/{3 + (1 if has_trim_final else 0)}"
        else:
            step_tag = f"{2 + (1 if has_trim_final else 0)}/{2 + (1 if has_trim_final else 0)}"
        status("加载 RVC 模型...", "info")
        log(f"[{step_tag}] 加载 RVC 模型...")
        vc = _get_vc()

        if _current_model != p["model_name"]:
            log(f"  切换模型: {p['model_name']}")
            vc.get_vc(p["model_name"])
            _current_model = p["model_name"]
            log(f"  模型加载完成 ({time.time() - t0:.1f}s)")

        idx = p["index_path"]
        if idx and not os.path.isabs(idx):
            idx = os.path.join(RVC_DIR, idx)
        if not os.path.exists(idx):
            log(f"  WARNING: index 不存在: {idx}")
            idx = ""

        log(f"  参数: pitch={p['pitch']} f0={p['f0_method']} "
            f"idx_rate={p['index_rate']} filter={p['filter_radius']} "
            f"rms={p['rms_mix_rate']} protect={p['protect']}")
        status("RVC 音色转换中...", "info")

        t1 = time.time()
        _, (sr, audio) = vc.vc_single(
            sid=0,
            input_audio_path=tmp_wav,
            f0_up_key=p["pitch"],
            f0_file=None,
            f0_method=p["f0_method"],
            file_index=idx,
            file_index2=None,
            index_rate=p["index_rate"],
            filter_radius=p["filter_radius"],
            resample_sr=p["resample_sr"],
            rms_mix_rate=p["rms_mix_rate"],
            protect=p["protect"],
        )
        infer_time = time.time() - t1

        sf.write(p["out_path"], audio, sr)

        total_t = time.time() - t0
        dur = len(audio) / sr
        log(f"  推理: {infer_time:.1f}s | 总耗时: {total_t:.1f}s")
        log(f"  输出: {p['out_path']} ({sr}Hz, {dur:.1f}s)")
        log("=" * 50)

        status(f"合成完成! ({total_t:.0f}s)", "success")
        return p["out_path"]

    except Exception as e:
        log(f"ERROR: {e}")
        status(f"错误: {e}", "error")
        return None

    finally:
        if tmp_wav and os.path.exists(tmp_wav):
            try:
                os.unlink(tmp_wav)
            except Exception:
                pass
        trimmed_wav = os.path.join(os.getcwd(), "_gui_trimmed.wav")
        if os.path.exists(trimmed_wav):
            try:
                os.unlink(trimmed_wav)
            except Exception:
                pass
        uvr_dir = os.path.join(os.getcwd(), "_gui_uvr")
        if os.path.isdir(uvr_dir):
            try:
                import shutil
                shutil.rmtree(uvr_dir)
            except Exception:
                pass
