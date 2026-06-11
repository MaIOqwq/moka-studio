"""Song Cover Agent — specialized pipeline: UVR → pitch → RVC → mix."""
import os
import sys
import time
import threading
from datetime import datetime
from typing import Callable

_project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)


def _safe_name(s, maxlen=25):
    result = []
    for c in str(s):
        if c.isalnum() or c in "._- ":
            result.append(c)
        if len(result) >= maxlen:
            break
    return "".join(result).strip().replace(" ", "_") or "audio"

from engine import PROJECT_ROOT, run_uvr, run_conversion
from engines import EngineRegistry


class SongCoverAgent:
    """Orchestrates the full song cover pipeline step by step.

    Pipeline: Input audio → UVR (vocal sep) → Pitch shift → RVC (voice swap) → Mix

    Usage:
        agent = SongCoverAgent()
        agent.run(
            audio_path="song.mp3",
            voice_name="湊友希那 Yukina",
            pitch=0,
            vocal_volume=0.8,
            bgm_volume=0.3,
            progress_cb=lambda step, msg: print(f"[{step}] {msg}"),
        )
    """

    def __init__(self):
        self._cancelled = False
        self._current_step = ""

    def cancel(self):
        self._cancelled = True

    def run(
        self,
        audio_path: str,
        voice_name: str,
        pitch: int = 0,
        uvr_enabled: bool = True,
        mix_enabled: bool = True,
        vocal_volume: float = 0.8,
        bgm_volume: float = 0.3,
        index_rate: float = 0.85,
        f0_method: str = "rmvpe",
        progress_cb: Callable[[str, str], None] = None,
        log_cb: Callable[[str], None] = None,
        pre_vocal: str = "",
        pre_bgm: str = "",
    ) -> dict:
        """Run the full song cover pipeline synchronously.

        Returns:
            dict: {success: bool, output_path: str, steps: [{name, status, output}]}
        """
        import numpy as np
        import soundfile as sf

        self._cancelled = False
        steps_log = []

        def progress(step, msg):
            self._current_step = step
            steps_log.append({"name": step, "status": "running", "msg": msg})
            if progress_cb:
                progress_cb(step, msg)

        def log(msg):
            if log_cb:
                log_cb(msg)

        out_dir = os.path.join(PROJECT_ROOT, "output", "agent", "song_cover")
        os.makedirs(out_dir, exist_ok=True)
        ts = int(time.time() * 1000)
        song_name = _safe_name(os.path.splitext(os.path.basename(audio_path))[0])
        voice_slug = _safe_name(voice_name)
        cover_name = f"{voice_slug}_{song_name}_{datetime.now().strftime('%m%d_%H%M%S')}"

        current_audio = audio_path
        bgm_path = None  # will hold accompaniment if UVR was run
        vocal_path = None

        try:
            # ── Step 1: UVR vocal separation ──
            if uvr_enabled:
                if pre_vocal and os.path.exists(pre_vocal):
                    progress("UVR", "复用已缓存的人声分离结果")
                    log("=" * 50)
                    log("[1/4] UVR 人声分离 (缓存复用)...")
                    vocal_path = pre_vocal
                    bgm_path = pre_bgm if pre_bgm and os.path.exists(pre_bgm) else None
                    log(f"  人声: {vocal_path}")
                    if bgm_path:
                        log(f"  伴奏: {bgm_path}")
                    steps_log.append({"name": "UVR", "status": "done", "output": vocal_path, "msg": "缓存复用"})
                else:
                    if self._cancelled:
                        return {"success": False, "output_path": "", "steps": steps_log, "error": "Cancelled"}
                    progress("UVR", "人声分离中...")
                    log("=" * 50)
                    log("[1/4] UVR 人声分离...")

                    uvr_dir = os.path.join(out_dir, "uvr")
                    os.makedirs(uvr_dir, exist_ok=True)
                    vocal_path, acc_path = run_uvr(current_audio, uvr_dir)
                    log(f"  人声: {vocal_path}")
                    bgm_path = acc_path
                    log(f"  伴奏: {bgm_path}")
                    steps_log[-1]["status"] = "done"
                    steps_log[-1]["output"] = vocal_path

                current_audio = vocal_path
            else:
                # No UVR — just prepare the audio for RVC
                from engine import prepare_audio
                progress("Prepare", "预处理音频...")
                log("[1/3] 音频预处理...")
                prepared = os.path.join(out_dir, f"prepared_{ts}.wav")
                prepare_audio(current_audio, prepared)
                current_audio = prepared
                vocal_path = current_audio
                steps_log[-1]["status"] = "done"
                steps_log[-1]["output"] = current_audio

            # ── Step 2: Pitch shift ──
            if pitch != 0:
                if self._cancelled:
                    return {"success": False, "output_path": "", "steps": steps_log, "error": "Cancelled"}
                step_num = "2/4" if uvr_enabled else "2/3"
                progress("Pitch", f"变调 {pitch:+d} 半音...")
                log(f"[{step_num}] 变调: {pitch:+d} semitones...")

                import subprocess
                ffmpeg_bin = os.path.join(os.path.dirname(sys.executable), "Scripts", "ffmpeg.exe")
                if not os.path.exists(ffmpeg_bin):
                    ffmpeg_bin = "ffmpeg"

                pitched = os.path.join(out_dir, f"pitched_{ts}.wav")
                subprocess.run(
                    [ffmpeg_bin, "-i", current_audio,
                     "-af", f"rubberband=pitch={2**(pitch/12):.6f}",
                     "-ar", "16000", "-ac", "1",
                     pitched, "-y"],
                    capture_output=True, check=True,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
                log(f"  输出: {pitched}")
                current_audio = pitched
                steps_log[-1]["status"] = "done"
                steps_log[-1]["output"] = pitched

            # ── Step 3: RVC voice conversion ──
            if self._cancelled:
                return {"success": False, "output_path": "", "steps": steps_log, "error": "Cancelled"}
            step_num = f"{'3' if uvr_enabled else '2'}/{'4' if uvr_enabled else '3'}"
            progress("RVC", f"音色转换 → {voice_name}...")
            log(f"[{step_num}] RVC 音色转换 → {voice_name}...")

            rvc_voices = EngineRegistry.get("rvc").get_voices()
            voice_info = rvc_voices.get(voice_name, {})
            if not voice_info:
                return {"success": False, "output_path": "", "steps": steps_log,
                        "error": f"Voice '{voice_name}' not found"}

            idx_path = voice_info.get("index", "")
            if idx_path and not os.path.isabs(idx_path):
                from engine import RVC_DIR
                idx_path = os.path.join(RVC_DIR, idx_path)

            rvc_out = os.path.join(out_dir, f"rvc_{ts}.wav")
            params = dict(
                mode="audio",
                text="",
                audio_path=current_audio,
                out_path=rvc_out,
                model_name=voice_info.get("model", ""),
                index_path=idx_path,
                pitch=0,  # pitch already applied in step 2
                f0_method=f0_method,
                index_rate=index_rate,
                filter_radius=2,
                resample_sr=0,
                rms_mix_rate=0.2,
                protect=0.25,
                tts_voice="",
                tts_speed=0,
                uvr_enabled=False,
                start_time="",
                end_time="",
            )
            rvc_errors = []
            def _rvc_log(msg):
                log(msg)
                if "ERROR" in msg:
                    rvc_errors.append(msg)

            result = run_conversion(params, log_cb=_rvc_log, status_cb=progress)
            if not result:
                err = rvc_errors[-1] if rvc_errors else "RVC conversion failed"
                return {"success": False, "output_path": "", "steps": steps_log,
                        "error": err}
            log(f"  输出: {result}")
            current_audio = result
            steps_log[-1]["status"] = "done"
            steps_log[-1]["output"] = result

            # ── Step 4: Mix ──
            if self._cancelled:
                return {"success": False, "output_path": "", "steps": steps_log, "error": "Cancelled"}

            if mix_enabled:
                step_num = f"{'4' if uvr_enabled else '3'}/{'4' if uvr_enabled else '3'}"
                progress("Mix", "混音合并...")
                log(f"[{step_num}] 混音合并...")
            else:
                step_num = f"{'3' if uvr_enabled else '3'}/{'3' if uvr_enabled else '3'}"
                progress("Done", "跳过混音，输出干声...")
                log(f"[{step_num}] 跳过混音，输出干声")

            if mix_enabled and bgm_path and os.path.exists(bgm_path):
                vocals, sr1 = sf.read(current_audio)
                bgm, sr2 = sf.read(bgm_path)

                if vocals.ndim > 1:
                    vocals = vocals.mean(axis=1)
                if bgm.ndim > 1:
                    bgm = bgm.mean(axis=1)

                # Match sample rates
                if sr1 != sr2:
                    import av
                    resampler = av.AudioResampler(format="flt", layout="mono", rate=sr1)
                    tmp = os.path.join(out_dir, f"_tmp_bgm_{ts}.wav")
                    sf.write(tmp, bgm, sr2)
                    container = av.open(tmp)
                    frames = []
                    for frame in container.decode(audio=0):
                        for f in resampler.resample(frame):
                            frames.append(f.to_ndarray())
                    container.close()
                    os.unlink(tmp)
                    bgm = np.concatenate(frames, axis=1).flatten() if frames else np.zeros(len(vocals), dtype=np.float32)

                # Match lengths
                target_len = max(len(vocals), len(bgm))
                if len(vocals) < target_len:
                    vocals = np.pad(vocals, (0, target_len - len(vocals)))
                if len(bgm) < target_len:
                    bgm = np.pad(bgm, (0, target_len - len(bgm)))

                mixed = (vocals.astype(np.float64) * vocal_volume +
                         bgm.astype(np.float64) * bgm_volume)
                amax = np.abs(mixed).max()
                if amax > 0:
                    mixed = mixed / amax * 0.95

                final_path = os.path.join(out_dir, f"{cover_name}.wav")
                sf.write(final_path, mixed.astype(np.float32), sr1)
                log(f"  输出: {final_path}")
            else:
                # Mix disabled or no BGM — output RVC result directly
                final_path = current_audio
                if not mix_enabled:
                    log(f"  混音已关闭，输出干声: {final_path}")
                else:
                    log(f"  无伴奏，直接输出: {final_path}")

            steps_log[-1]["status"] = "done"
            steps_log[-1]["output"] = final_path

            log("=" * 50)
            progress("Done", f"翻唱完成! {final_path}")

            return {
                "success": True,
                "output_path": final_path,
                "steps": steps_log,
                "vocal_path": vocal_path,
                "bgm_path": bgm_path,
            }

        except Exception as e:
            log(f"ERROR: {e}")
            steps_log.append({"name": "Error", "status": "error", "msg": str(e)})
            return {
                "success": False,
                "output_path": "",
                "steps": steps_log,
                "error": str(e),
            }

    def run_async(
        self,
        audio_path: str,
        voice_name: str,
        pitch: int = 0,
        uvr_enabled: bool = True,
        mix_enabled: bool = True,
        vocal_volume: float = 0.8,
        bgm_volume: float = 0.3,
        index_rate: float = 0.85,
        f0_method: str = "rmvpe",
        progress_cb: Callable[[str, str], None] = None,
        log_cb: Callable[[str], None] = None,
        done_cb: Callable[[dict], None] = None,
        pre_vocal: str = "",
        pre_bgm: str = "",
    ):
        """Run the song cover pipeline in a background thread."""
        def _run():
            result = self.run(
                audio_path=audio_path,
                voice_name=voice_name,
                pitch=pitch,
                uvr_enabled=uvr_enabled,
                mix_enabled=mix_enabled,
                vocal_volume=vocal_volume,
                bgm_volume=bgm_volume,
                index_rate=index_rate,
                f0_method=f0_method,
                progress_cb=progress_cb,
                log_cb=log_cb,
                pre_vocal=pre_vocal,
                pre_bgm=pre_bgm,
            )
            if done_cb:
                done_cb(result)

        t = threading.Thread(target=_run, daemon=True)
        t.start()
        return t
