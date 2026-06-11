"""Agent tools — wrappers around engine functions for LLM tool calling."""
import os
import sys
import subprocess
import time
import json
from datetime import datetime

# Add project root to path for engine imports
_project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from langchain_core.tools import tool


def _safe_name(s, maxlen=25):
    """Sanitize a string for use in a filename segment."""
    result = []
    for c in str(s):
        if c.isalnum() or c in "._- ":
            result.append(c)
        if len(result) >= maxlen:
            break
    return "".join(result).strip().replace(" ", "_") or "audio"


def _agent_out_path(model, text):
    """Build output path: output/agent/Model_Text_MMDD.wav"""
    from engine import PROJECT_ROOT
    out_dir = os.path.join(PROJECT_ROOT, "output", "agent")
    os.makedirs(out_dir, exist_ok=True)
    name = f"{_safe_name(model)}_{_safe_name(text)}_{datetime.now().strftime('%m%d')}.wav"
    return os.path.join(out_dir, name)

from engine import (
    PROJECT_ROOT, TTS_VOICES, run_conversion, tts_to_wav,
    run_uvr, trim_media, prepare_audio,
)
from engines import EngineRegistry


# ══════════════════════════════════════════════════════════════
#  Voice & Engine discovery
# ══════════════════════════════════════════════════════════════

@tool
def search_voices(query: str) -> list:
    """Search across ALL voice engines for voices matching a description or name.
    Use this to find suitable voices when the user describes a character, style, or voice type.

    Args:
        query: Natural language description or name. E.g., "少女", "萝莉", "活泼", "帅哥", "低沉", "Yukina"

    Returns:
        List of dicts: [{engine, name, description, tags}]
    """
    results = []
    query_lower = query.lower()
    for eng in EngineRegistry.list_all().values():
        voices = eng.get_voices()
        for vname, vinfo in voices.items():
            desc = vinfo.get("description", "")
            tag_str = " ".join(vinfo.get("tags", []))
            search_text = f"{vname} {desc} {tag_str}".lower()
            if query_lower in search_text or any(
                kw in search_text for kw in query_lower.split()
            ):
                results.append({
                    "engine": eng.engine_id,
                    "name": vname,
                    "description": desc,
                    "tags": vinfo.get("tags", []),
                })
    return results


@tool
def list_engines() -> dict:
    """List all available voice synthesis engines and their voice counts.

    Returns:
        Dict: {engine_id: {name, voice_count, needs_reference, description}}
    """
    return {
        eng.engine_id: {
            "name": eng.display_name,
            "voice_count": len(eng.get_voices()),
            "needs_reference": eng.needs_reference,
            "description": eng.description,
        }
        for eng in EngineRegistry.list_all().values()
    }


@tool
def recommend_cover_voice(description: str, top_n: int = 3) -> str:
    """Search across voice engines for the best voice to use for a song cover.
    Takes a natural language description of the desired voice style.

    Args:
        description: Voice style/character description in natural language, e.g.,
            "少御音", "适合燃曲的热血男声", "J-Rock高音女声"
        top_n: Number of top recommendations to return. Default 3.

    Returns:
        Ranked voice recommendations with match reasoning.
    """
    query_lower = description.lower()
    results = []
    for eng in EngineRegistry.list_all().values():
        if eng.engine_id != "rvc":
            continue
        voices = eng.get_voices()
        for vname, vinfo in voices.items():
            desc = vinfo.get("description", "")
            tag_str = " ".join(vinfo.get("tags", []))
            search_text = f"{vname} {desc} {tag_str}".lower()
            score = 0
            for kw in query_lower.split():
                if kw in search_text:
                    score += 1
            # Bonus for name match
            if query_lower in vname.lower():
                score += 3
            if score > 0:
                results.append({
                    "engine": eng.engine_id,
                    "engine_name": eng.display_name,
                    "name": vname,
                    "score": score,
                    "description": desc,
                    "tags": vinfo.get("tags", []),
                })

    results.sort(key=lambda r: r["score"], reverse=True)
    top = results[:max(1, top_n)]

    if not top:
        all_voices = []
        for eng in EngineRegistry.list_all().values():
            if eng.engine_id == "rvc":
                all_voices.extend(eng.get_voices().keys())
        sample = all_voices[:5]
        return (
            f"未找到匹配「{description}」的音色。"
            f"当前可用 {len(all_voices)} 个翻唱音色，例如: {', '.join(sample)}"
        )

    lines = [f"为「{description}」推荐以下 {len(top)} 个音色:"]
    for i, r in enumerate(top):
        tags = " / ".join(r["tags"][:3]) if r["tags"] else ""
        lines.append(
            f"  {i+1}. [{r['engine'].upper()}] {r['name']}"
            f" — {r['description'] or tags}"
        )
    return "\n".join(lines)


@tool
def analyze_song_audio(audio_path: str) -> str:
    """Extract musical features from a song for voice matching decisions.

    Extracts tempo (BPM), vocal pitch range, energy level, and spectral
    brightness. Does NOT generate voice keywords — that is the agent's job.

    Args:
        audio_path: Absolute path to the audio file (.wav, .mp3, .flac, etc.)

    Returns:
        Raw musical feature summary for the agent to reason about.
    """
    import librosa
    import numpy as np

    y, sr = librosa.load(audio_path, sr=None, mono=True)
    dur = len(y) / sr
    dur_str = f"{int(dur//60)}:{int(dur%60):02d}"

    # Tempo (on full mix — instruments help beat detection)
    tempo = librosa.beat.tempo(y=y, sr=sr)[0]
    if tempo < 80:
        tempo_label = "慢速"
    elif tempo < 120:
        tempo_label = "中速"
    else:
        tempo_label = "快速"

    # Energy + brightness (on full mix)
    rms = librosa.feature.rms(y=y)[0]
    rms_db = 20 * np.log10(np.mean(rms) + 1e-8)
    if rms_db < -30:
        energy_label = "轻柔"
    elif rms_db < -20:
        energy_label = "适中"
    else:
        energy_label = "强劲"

    centroid = librosa.feature.spectral_centroid(y=y, sr=sr)[0]
    brightness = float(np.mean(centroid))
    if brightness < 1500:
        bright_label = "温暖/暗色"
    elif brightness < 3000:
        bright_label = "均衡"
    else:
        bright_label = "明亮/锐利"

    # Pitch — high-pass filter → HPSS harmonic → pYIN histogram (fast, <1s)
    from scipy.signal import butter, sosfilt
    sos = butter(4, 150, btype='high', fs=sr, output='sos')
    y_hp = sosfilt(sos, y)
    y_harmonic, _ = librosa.effects.hpss(y_hp)

    f0, voiced_flag, voiced_prob = librosa.pyin(
        y_harmonic, fmin=150, fmax=1200, sr=sr)
    high_conf = voiced_prob > 0.8
    f0_confident = f0[high_conf]
    voiced_ratio = float(np.mean(voiced_flag)) if len(voiced_flag) > 0 else 0.0

    if len(f0_confident) > 10:
        hist, bins = np.histogram(f0_confident, bins=40, range=(150, 1200))
        peak_idx = int(np.argmax(hist))
        pitch_mean = float((bins[peak_idx] + bins[peak_idx + 1]) / 2)
        avg_bin = np.mean(hist)
        peak_conf = float(hist[peak_idx] / max(avg_bin, 1))
    elif np.any(voiced_flag):
        pitch_mean = float(np.median(f0[voiced_flag]))
        peak_conf = 0.0
    else:
        pitch_mean = 0.0
        peak_conf = 0.0

    # Descriptive pitch label
    conf_note = "(高置信)" if peak_conf > 2.0 else ("(低置信)" if peak_conf < 1.5 else "")
    if pitch_mean <= 0:
        pitch_label = "未检测到清晰人声"
    elif pitch_mean < 180:
        pitch_label = f"偏低{conf_note} (通常男低音/女低音，人声占比 {voiced_ratio:.0%})"
    elif pitch_mean < 280:
        pitch_label = f"中音{conf_note} (男女声重叠区，人声占比 {voiced_ratio:.0%})"
    elif pitch_mean < 450:
        pitch_label = f"偏高{conf_note} (通常女声/男高音，人声占比 {voiced_ratio:.0%})"
    else:
        pitch_label = f"高{conf_note} (通常女高音，人声占比 {voiced_ratio:.0%})"

    return (
        f"文件: {os.path.basename(audio_path)}\n"
        f"时长: {dur_str}\n"
        f"BPM: {tempo:.0f} ({tempo_label})\n"
        f"音高: {pitch_mean:.0f}Hz — {pitch_label}\n"
        f"能量: {energy_label}\n"
        f"亮度: {bright_label}"
    )


# ══════════════════════════════════════════════════════════════
#  Synthesis tools
# ══════════════════════════════════════════════════════════════

@tool
def synthesize_tts(text: str, voice_name: str, speed: int = 0) -> str:
    """Synthesize text to speech using Edge-TTS.

    Args:
        text: Chinese/English text to speak (max ~500 chars)
        voice_name: Voice name from search_voices results. E.g., "zh-CN-XiaoxiaoNeural"
        speed: Speed adjustment in percent (-50 to +100). 0 = normal speed.

    Returns:
        Output WAV file path, or error message.
    """
    tts_voices = EngineRegistry.get("tts").get_voices()
    if voice_name not in tts_voices:
        available = list(tts_voices.keys())[:5]
        return f"Voice '{voice_name}' not found. Available (first 5): {available}"

    tts_voice_id = tts_voices[voice_name].get("tts_voice", "zh-CN-XiaoxiaoNeural")
    out_path = _agent_out_path(voice_name, text)

    try:
        rate_str = f"{speed:+d}%"
        tts_to_wav(text, tts_voice_id, out_path, rate=rate_str)
        return f"Success: {out_path}"
    except Exception as e:
        return f"TTS failed: {e}"


@tool
def synthesize_rvc(
    audio_path: str,
    voice_name: str,
    pitch: int = 0,
    index_rate: float = 0.85,
    protect: float = 0.25,
    f0_method: str = "rmvpe",
) -> str:
    """Convert a singing voice recording using RVC (Retrieval-based Voice Conversion).
    Use this when the user wants to change a voice in an audio file to a specific character voice.

    Args:
        audio_path: Path to the input audio file (WAV/MP3/MP4 etc.)
        voice_name: Target RVC voice name from search_voices. E.g., "湊友希那 Yukina"
        pitch: Pitch shift in semitones (-24 to +24). Male→female use +12. Default 0.
        index_rate: How much to mix the RVC index features (0.0 to 1.0). Default 0.85.
        protect: Breath protection level (0.0 to 0.5). Higher = less breathiness. Default 0.25.
        f0_method: F0 extraction method. One of: rmvpe, harvest, crepe, fcpe. Default "rmvpe".

    Returns:
        Output WAV file path, or error message.
    """
    rvc_voices = EngineRegistry.get("rvc").get_voices()
    if voice_name not in rvc_voices:
        available = list(rvc_voices.keys())[:5]
        return f"Voice '{voice_name}' not found. Available (first 5): {available}"

    if not os.path.exists(audio_path):
        return f"Audio file not found: {audio_path}"

    voice_info = rvc_voices[voice_name]
    rvc_text = os.path.splitext(os.path.basename(audio_path))[0]
    out_path = _agent_out_path(voice_name, rvc_text)

    idx_path = voice_info.get("index", "")
    if idx_path and not os.path.isabs(idx_path):
        from engine import RVC_DIR
        idx_path = os.path.join(RVC_DIR, idx_path)

    params = dict(
        mode="audio",
        text="",
        audio_path=audio_path,
        out_path=out_path,
        model_name=voice_info.get("model", ""),
        index_path=idx_path,
        pitch=pitch,
        f0_method=f0_method,
        index_rate=index_rate,
        filter_radius=2,
        resample_sr=0,
        rms_mix_rate=0.2,
        protect=protect,
        tts_voice="",
        tts_speed=0,
        uvr_enabled=False,
        start_time="",
        end_time="",
    )
    errors = []
    def _log(msg):
        print(msg)
        if "ERROR" in msg:
            errors.append(msg)

    def _status(msg, color=None):
        print(f"[status] {msg}")

    result = run_conversion(params, log_cb=_log, status_cb=_status)
    if result:
        return f"Success: {result}"
    err = errors[-1] if errors else "unknown error"
    return f"RVC conversion failed: {err}"


@tool
def synthesize_gsv(text: str, voice_name: str) -> str:
    """Synthesize speech using GPT-SoVITS (few-shot voice cloning).
    Use this for high-quality voice cloning with reference audio.

    Args:
        text: Text to synthesize (Chinese recommended)
        voice_name: GSV voice name from search_voices. E.g., "要乐奈"

    Returns:
        Output WAV file path, or error message.
    """
    from gsv_engine import run_gsv

    gsv_voices = EngineRegistry.get("gsv").get_voices()
    if voice_name not in gsv_voices:
        available = list(gsv_voices.keys())[:5]
        return f"Voice '{voice_name}' not found. Available (first 5): {available}"

    model_info = dict(gsv_voices[voice_name])
    out_path = _agent_out_path(voice_name, text)

    try:
        result = run_gsv(
            text, model_info, out_path,
            normal_params={
                "text_language": "多语种混合",
                "how_to_cut": "凑四句一切",
                "speed_factor": 1.0,
                "pause_sec": 0.3,
                "fix_seed": True,
            },
            advanced_params={
                "top_k": 15,
                "top_p": 1.0,
                "temperature": 1.0,
            },
            log_cb=print,
        )
        return f"Success: {result}"
    except Exception as e:
        return f"GSV synthesis failed: {e}"


@tool
def synthesize_moss(
    text: str,
    reference_audio: str,
    temperature: float = 0.8,
    top_k: int = 25,
    top_p: float = 0.95,
    repetition_penalty: float = 1.2,
    seed: int = 42,
) -> str:
    """Zero-shot voice cloning using MOSS-TTS-Nano. Upload a reference audio and MOSS
    clones the voice instantly — no training needed. Use this when NO matching voice model
    exists for the voice the user wants.

    Args:
        text: Text to synthesize (Chinese recommended, English also works)
        reference_audio: Path to reference audio file (WAV, 3-15 seconds, clean dry vocals)
        temperature: Sampling temperature (0.5-1.5). Higher = more variation. Default 0.8.
        top_k: Top-K sampling (1-100). Default 25.
        top_p: Top-P/nucleus sampling (0.5-1.0). Default 0.95.
        repetition_penalty: Penalty for repeating tokens (1.0-2.0). Default 1.2.
        seed: Random seed for reproducibility (0 = random). Default 42.

    Returns:
        Output WAV file path, or error message.
    """
    if not os.path.exists(reference_audio):
        return f"Reference audio not found: {reference_audio}"

    engine = EngineRegistry.get("moss")
    ref_name = os.path.splitext(os.path.basename(reference_audio))[0]
    out_path = _agent_out_path(ref_name, text)

    try:
        result = engine.synthesize(
            text, "",
            reference_path=reference_audio,
            out_path=out_path,
            audio_temperature=temperature,
            audio_top_k=top_k,
            audio_top_p=top_p,
            audio_repetition_penalty=repetition_penalty,
            seed=seed if seed != 0 else None,
        )
        return f"Success: {result}"
    except Exception as e:
        return f"MOSS synthesis failed: {e}"


# ══════════════════════════════════════════════════════════════
#  Audio processing tools (Phase 3: Song Cover pipeline)
# ══════════════════════════════════════════════════════════════

@tool
def separate_vocals(audio_path: str) -> str:
    """Separate vocals from accompaniment using UVR (demucs).
    Use this for karaoke, remixing, or isolating vocals before voice conversion.

    Args:
        audio_path: Path to the input audio file (WAV/MP3/MP4 etc.)

    Returns:
        Path to the separated vocals WAV file, or error message.
    """
    if not os.path.exists(audio_path):
        return f"Audio file not found: {audio_path}"

    out_dir = os.path.join(PROJECT_ROOT, "output", "agent", "uvr")
    os.makedirs(out_dir, exist_ok=True)

    try:
        vocals_path, acc_path = run_uvr(audio_path, out_dir)
        return f"Success — 人声: {vocals_path}\n伴奏: {acc_path}"
    except Exception as e:
        return f"UVR failed: {e}"


@tool
def pitch_shift(audio_path: str, semitones: int) -> str:
    """Shift the pitch of an audio file by semitones.
    Use this to adjust vocal pitch before voice conversion (e.g., male→female needs +12).

    Args:
        audio_path: Path to the input audio file (WAV recommended)
        semitones: Number of semitones to shift. Positive = higher pitch, negative = lower.

    Returns:
        Path to the pitch-shifted WAV file, or error message.
    """
    if not os.path.exists(audio_path):
        return f"Audio file not found: {audio_path}"

    out_dir = os.path.join(PROJECT_ROOT, "output", "agent", "pitch")
    os.makedirs(out_dir, exist_ok=True)
    ts = int(time.time() * 1000)
    out_path = os.path.join(out_dir, f"pitch_{ts}.wav")

    # Use ffmpeg rubberband filter for high-quality pitch shifting
    ffmpeg_bin = os.path.join(os.path.dirname(sys.executable), "Scripts", "ffmpeg.exe")
    if not os.path.exists(ffmpeg_bin):
        ffmpeg_bin = "ffmpeg"

    try:
        subprocess.run(
            [ffmpeg_bin, "-i", audio_path,
             "-af", f"rubberband=pitch={2**(semitones/12):.6f}",
             "-ar", "16000", "-ac", "1",
             out_path, "-y"],
            capture_output=True, check=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        return f"Success: {out_path}"
    except subprocess.CalledProcessError as e:
        return f"Pitch shift failed: {e.stderr.decode() if e.stderr else str(e)}"


@tool
def mix_audio(
    vocal_path: str,
    bgm_path: str,
    vocal_volume: float = 0.8,
    bgm_volume: float = 0.3,
) -> str:
    """Mix vocals and accompaniment/background music together.
    Use this as the final step of song cover creation.

    Args:
        vocal_path: Path to the vocal audio file (WAV)
        bgm_path: Path to the background music / accompaniment file (WAV/MP3)
        vocal_volume: Vocal volume multiplier (0.0 to 1.5). Default 0.8.
        bgm_volume: Background music volume multiplier (0.0 to 1.5). Default 0.3.

    Returns:
        Path to the mixed output WAV file, or error message.
    """
    import numpy as np
    import soundfile as sf

    for p in [vocal_path, bgm_path]:
        if not os.path.exists(p):
            return f"Audio file not found: {p}"

    try:
        vocal, sr1 = sf.read(vocal_path)
        bgm, sr2 = sf.read(bgm_path)

        # Ensure mono
        if vocal.ndim > 1:
            vocal = vocal.mean(axis=1)
        if bgm.ndim > 1:
            bgm = bgm.mean(axis=1)

        # Resample bgm if needed
        if sr1 != sr2:
            import av
            resampler = av.AudioResampler(format="flt", layout="mono", rate=sr1)
            # Write bgm to temp, resample via av
            tmp_bgm = os.path.join(os.path.dirname(vocal_path), "_mix_tmp_bgm.wav")
            sf.write(tmp_bgm, bgm, sr2)
            container = av.open(tmp_bgm)
            frames = []
            for frame in container.decode(audio=0):
                for f in resampler.resample(frame):
                    frames.append(f.to_ndarray())
            container.close()
            os.unlink(tmp_bgm)
            if frames:
                bgm = np.concatenate(frames, axis=1).flatten()
            else:
                bgm = np.zeros(len(vocal), dtype=np.float32)

        # Match lengths
        target_len = max(len(vocal), len(bgm))
        if len(vocal) < target_len:
            vocal = np.pad(vocal, (0, target_len - len(vocal)))
        if len(bgm) < target_len:
            bgm = np.pad(bgm, (0, target_len - len(bgm)))

        # Mix
        mixed = (vocal.astype(np.float64) * vocal_volume +
                 bgm.astype(np.float64) * bgm_volume)

        # Normalize
        amax = np.abs(mixed).max()
        if amax > 0:
            mixed = mixed / amax * 0.95

        out_dir = os.path.join(PROJECT_ROOT, "output", "agent", "mix")
        os.makedirs(out_dir, exist_ok=True)
        ts = int(time.time() * 1000)
        out_path = os.path.join(out_dir, f"mix_{ts}.wav")

        sf.write(out_path, mixed.astype(np.float32), sr1)
        return f"Success: {out_path}"
    except Exception as e:
        return f"Mix failed: {e}"


# ══════════════════════════════════════════════════════════════
#  Training tools
# ══════════════════════════════════════════════════════════════

@tool
def analyze_training_audio(audio_dir: str) -> str:
    """Analyze audio files in a directory for RVC model training suitability.
    Checks file count, total duration, sample rate, channels, and recommends
    training parameters (epochs, batch_size, save_every).

    Args:
        audio_dir: Path to a directory containing training audio files (.wav/.mp3/.flac etc.)

    Returns:
        Analysis report with stats, quality issues, and recommended training config.
    """
    import soundfile as sf

    if not os.path.isdir(audio_dir):
        return f"Directory not found: {audio_dir}"

    valid_ext = {".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aac"}
    files = []
    for f in sorted(os.listdir(audio_dir)):
        if os.path.splitext(f)[1].lower() in valid_ext:
            files.append(os.path.join(audio_dir, f))

    if not files:
        return f"No audio files found in {audio_dir}"

    durations = []
    sample_rates = []
    channels_list = []
    warnings = []
    errors = []

    for fp in files:
        try:
            info = sf.info(fp)
            d = info.duration
            durations.append(d)
            sample_rates.append(info.samplerate)
            channels_list.append(info.channels)
            name = os.path.basename(fp)
            if d < 1.0:
                warnings.append(f"{name}: 时长过短 ({d:.1f}s)，建议 ≥2s")
            elif d > 300:
                warnings.append(f"{name}: 时长过长 ({d/60:.0f}min)，建议切分")
            if info.samplerate < 16000:
                errors.append(f"{name}: 采样率过低 ({info.samplerate}Hz)")
            if info.channels > 2:
                warnings.append(f"{name}: 多声道 ({info.channels}ch)，将被转单声道")
        except Exception:
            errors.append(f"{os.path.basename(fp)}: 无法读取，格式可能不支持")

    n = len(files)
    total_dur = sum(durations)
    avg_dur = total_dur / n if n else 0
    min_sr = min(sample_rates) if sample_rates else 0
    max_sr = max(sample_rates) if sample_rates else 0

    # Training parameter recommendations
    if n < 5:
        rec_epochs = 400
        rec_bs = 4
        rec_save = 10
        quality = "素材较少，建议增加到 ≥10 条以获得可用的模型"
    elif n < 15:
        rec_epochs = 250
        rec_bs = 8
        rec_save = 10
        quality = "素材量适中，基本可用，增加到 20+ 条效果更好"
    elif n < 30:
        rec_epochs = 200
        rec_bs = 8
        rec_save = 10
        quality = "素材量良好，训练效果预计不错"
    else:
        rec_epochs = 150
        rec_bs = 16
        rec_save = 20
        quality = "素材量充足，建议开启数据增强进一步提升"

    if avg_dur < 2:
        rec_epochs = int(rec_epochs * 1.3)
    elif avg_dur > 30:
        rec_bs = max(4, rec_bs - 4)

    if errors:
        quality = f"存在 {len(errors)} 个文件错误，请先处理后再训练"

    lines = [
        f"📊 训练素材分析 ({audio_dir})",
        f"  文件数: {n}",
        f"  总时长: {total_dur/60:.1f} 分钟 ({total_dur:.0f}s)",
        f"  平均时长: {avg_dur:.1f}s",
        f"  采样率范围: {min_sr/1000:.0f}-{max_sr/1000:.0f}kHz",
        "",
        f"🎯 质量评估: {quality}",
        f"🔧 推荐参数:",
        f"  epochs: {rec_epochs}",
        f"  batch_size: {rec_bs}",
        f"  save_every: {rec_save}",
        f"  sample_rate: 48k (v2)",
    ]

    if warnings:
        lines.append("")
        lines.append(f"⚠️ 注意事项 ({len(warnings)}):")
        lines.extend(f"  • {w}" for w in warnings)
    if errors:
        lines.append("")
        lines.append(f"❌ 错误 ({len(errors)}):")
        lines.extend(f"  • {e}" for e in errors)

    return "\n".join(lines)


@tool
def get_training_loss(exp_name: str = "") -> str:
    """Get training loss values and progress from a running or completed RVC training job.
    Reads the training log file and parses loss data for analysis.

    Args:
        exp_name: Training experiment name. If empty, lists available training runs.

    Returns:
        Loss statistics and training progress, or list of available runs.
    """
    import glob as _glob
    import re as _re

    from config import EXTERNAL_RVC
    logs_root = os.path.join(EXTERNAL_RVC, "logs")

    if not exp_name:
        runs = []
        if os.path.isdir(logs_root):
            for d in sorted(os.listdir(logs_root)):
                dpath = os.path.join(logs_root, d)
                if not os.path.isdir(dpath):
                    continue
                log_file = os.path.join(dpath, "train.log")
                if os.path.exists(log_file):
                    size_kb = os.path.getsize(log_file) / 1024
                    runs.append(f"  {d} (log: {size_kb:.0f}KB)")
                elif os.path.exists(os.path.join(dpath, "0_gt_wavs")):
                    runs.append(f"  {d} (已预处理，未训练)")
                else:
                    runs.append(f"  {d} (空)")
        if not runs:
            return "暂无训练记录"
        return "可用训练实验:\n" + "\n".join(runs[:20])

    exp_dir = os.path.join(logs_root, exp_name)
    if not os.path.isdir(exp_dir):
        return f"实验目录不存在: {exp_dir}"

    # Prefer worker-captured log (flushed each line) over RVC's buffered log
    captured_log = os.path.join(exp_dir, "train_captured.log")
    rvc_log = os.path.join(exp_dir, "train.log")
    if os.path.exists(captured_log) and os.path.getsize(captured_log) > 0:
        log_file = captured_log
    elif os.path.exists(rvc_log) and os.path.getsize(rvc_log) > 0:
        log_file = rvc_log
    elif os.path.exists(captured_log):
        log_file = captured_log
    elif os.path.exists(rvc_log):
        log_file = rvc_log
    else:
        return f"训练日志不存在（训练还未开始或已完成但未保留日志）"

    with open(log_file, "r", encoding="utf-8", errors="replace") as f:
        lines = f.readlines()[-500:]  # last 500 lines

    epoch_re = _re.compile(r"(?:epoch[s]?\s*(\d+)\s*/\s*(\d+)|Train\s+Epoch:\s*(\d+)|====>\s*Epoch:\s*(\d+))", _re.IGNORECASE)
    loss_re = _re.compile(r"(?:loss_gen|g_loss|loss_g|generator_loss|g_total)\s*[=:]\s*([\d.]+)", _re.IGNORECASE)
    dl_re = _re.compile(r"(?:loss_disc|d_loss|loss_d|discriminator_loss)\s*[=:]\s*([\d.]+)", _re.IGNORECASE)

    current_epoch = 0
    total_epochs = 0
    losses_g = []
    losses_d = []

    for line in lines:
        em = epoch_re.search(line)
        if em:
            if em.group(1):
                current_epoch = int(em.group(1))
                total_epochs = max(total_epochs, int(em.group(2)))
            elif em.group(3):
                current_epoch = int(em.group(3))
            elif em.group(4):
                current_epoch = int(em.group(4))
        lm = loss_re.search(line)
        if lm:
            losses_g.append(float(lm.group(1)))
        dm = dl_re.search(line)
        if dm:
            losses_d.append(float(dm.group(1)))

    # If total_epochs still unknown, try config.json
    if total_epochs == 0:
        config_path = os.path.join(exp_dir, "config.json")
        if os.path.exists(config_path):
            try:
                with open(config_path, "r", encoding="utf-8") as f:
                    cfg = json.loads(f.read())
                total_epochs = cfg.get("train", {}).get("epochs", 0)
            except Exception:
                pass

    if not losses_g and current_epoch == 0:
        for line in lines:
            nums = _re.findall(r"\b(\d+\.\d{2,4})\b", line)
            if len(nums) >= 3:
                losses_g.extend(float(x) for x in nums[::2])
                losses_d.extend(float(x) for x in nums[1::2])

    if total_epochs == 0:
        return f"训练日志解析: 未检测到 epoch 进度信息。最后 {len(lines)} 行已读取。"

    pct = current_epoch / total_epochs * 100 if total_epochs else 0
    recent_g = losses_g[-10:] if losses_g else []
    recent_d = losses_d[-10:] if losses_d else []

    lines_out = [
        f"📈 训练进度: {exp_name}",
        f"  Epoch: {current_epoch}/{total_epochs} ({pct:.0f}%)",
    ]

    if recent_g:
        avg = sum(recent_g) / len(recent_g)
        trend = ""
        if len(recent_g) >= 5:
            first_half = sum(recent_g[:5]) / 5
            second_half = sum(recent_g[-5:]) / 5
            drop = (first_half - second_half) / first_half * 100 if first_half else 0
            if drop > 5:
                trend = f"下降中 (↓{drop:.0f}%)"
            elif drop < -3:
                trend = f"上升中 (↑{-drop:.0f}%) ⚠️ 可能有异常"
            else:
                trend = "趋于平稳"
        lines_out.append(f"  G Loss (近10): avg={avg:.4f} {trend}")
        if recent_g:
            lines_out.append(f"    值: [{', '.join(f'{x:.4f}' for x in recent_g[-5:])}]")

    if recent_d:
        avg_d = sum(recent_d) / len(recent_d)
        lines_out.append(f"  D Loss (近10): avg={avg_d:.4f}")

    if total_epochs - current_epoch > 0:
        lines_out.append(f"  剩余: {total_epochs - current_epoch} epochs")

    # Interpretation
    lines_out.append("")
    if recent_g:
        if len(recent_g) >= 10 and (recent_g[-1] < recent_g[0]):
            lines_out.append("💡 趋势良好，loss 持续下降，模型仍在收敛")
        elif len(recent_g) >= 5:
            last_5 = recent_g[-5:]
            if max(last_5) - min(last_5) < 0.01:
                lines_out.append(
                    f"💡 loss 已稳定超过 5 个 epoch，可能已收敛。"
                    f"当前 {current_epoch}/{total_epochs}，可考虑提前停止")
        if total_epochs - current_epoch > 0 and pct > 60:
            plateau = len(recent_g) >= 8 and (max(recent_g[-8:]) - min(recent_g[-8:])) < 0.02
            if plateau:
                lines_out.append(
                    "⚠️ loss 接近平台期，继续训练收益不大。建议 stop 并构建索引评估效果")

    return "\n".join(lines_out)


# ══════════════════════════════════════════════════════════════
#  Tool registry
# ══════════════════════════════════════════════════════════════

ALL_TOOLS = [
    search_voices,
    list_engines,
    recommend_cover_voice,
    synthesize_tts,
    synthesize_rvc,
    synthesize_gsv,
    synthesize_moss,
    separate_vocals,
    pitch_shift,
    mix_audio,
    analyze_song_audio,
    analyze_training_audio,
    get_training_loss,
]
