"""
Moka Studio GUI — desktop voice synthesis tool.
Legacy tkinter backup, replaced by PySide6 app.py.
"""

import sys, os, threading, asyncio

os.chdir(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import ctypes
from ctypes import wintypes

# ── Config ────────────────────────────────────────────

from config import EXTERNAL_RVC as RVC_DIR

VOICES = {
    "湊友希那 Yukina": {
        "model": "Yukina_v2.pth",
        "index": r"logs\Yukina_v2\added_IVF256_Flat_nprobe_1_Yukina_v2_v2.index",
    },
    "青叶摩卡 Moca": {
        "model": "Moca_v2_48k.pth",
        "index": r"logs\Moca_v2_48k\added_IVF256_Flat_nprobe_1_Moca_v2_48k_v2.index",
    },
    "千早爱音 Anon": {
        "model": "Anon-local.pth",
        "index": r"logs\Anon-local\added_IVF256_Flat_nprobe_1_Anon-local_v2.index",
    },
    "要楽奈 Rana": {
        "model": "rana-cloud.pth",
        "index": r"logs\rana-cloud\added_IVF1021_Flat_nprobe_1_rana-cloud_v2.index",
    },
    "椎名立希 Taki": {
        "model": "Taki-local.pth",
        "index": r"logs\Taki-local\added_IVF3752_Flat_nprobe_1_Taki-local_v2.index",
    },
    "長崎そよ Soyo": {
        "model": "Soyo-normal-local.pth",
        "index": r"logs\Soyo-normal-local\added_IVF2071_Flat_nprobe_1_Soyo-normal-local_v2.index",
    },
    "高松燈 Tomori (说话)": {
        "model": "tomori-speak-local.pth",
        "index": r"logs\tomori-speak-local\added_IVF3156_Flat_nprobe_1_tomori-speak_v2.index",
    },
    "高松燈 Tomori (唱歌)": {
        "model": "tomori-sing-cloud.pth",
        "index": r"logs\tomori-sing-cloud\added_IVF1180_Flat_nprobe_1_tomori-sing-cloud_v2.index",
    },
    "初音未来 Miku": {
        "model": "infamous_miku_v2.pth",
        "index": r"logs\infamous_miku_v2\added_IVF2983_Flat_nprobe_1_infamous_miku_v2_v2.index",
    },
    "東海帝王 Tokai Teio": {
        "model": "uma-Tokai_Teio.pth",
        "index": r"logs\uma-Tokai_Teio\added_IVF256_Flat_nprobe_1_uma-Tokai_Teio_v2.index",
    },
    "钟离 Zhongli": {
        "model": "zhongli_rmvpe.pth",
        "index": r"logs\zhongli_rmvpe\added_IVF1059_Flat_nprobe_1_zhongli_rmvpe_v2.index",
    },
}

F0_METHODS = ["rmvpe", "harvest", "crepe", "fcpe"]
TTS_VOICES = [
    "zh-CN-XiaoxiaoNeural",
    "zh-CN-YunxiNeural",
    "zh-CN-XiaoyiNeural",
    "zh-CN-YunjianNeural",
]

# ── Lazy RVC loader ───────────────────────────────────

_vc = None
_vc_lock = threading.Lock()
_current_model = None


def _get_vc():
    """Lazy-load RVC modules. Heavy imports happen once on first call."""
    global _vc
    if _vc is not None:
        return _vc
    with _vc_lock:
        if _vc is not None:
            return _vc
        sys.argv = ["ykn-gui.py"]
        os.chdir(RVC_DIR)
        sys.path.insert(0, RVC_DIR)
        os.environ["weight_root"] = "assets/weights"
        os.environ["index_root"] = "logs"
        os.environ["rmvpe_root"] = "assets/rmvpe"
        os.environ["weight_uvr5_root"] = "assets/uvr5_weights"
        os.environ["outside_index_root"] = "assets/indices"
        from dotenv import load_dotenv
        load_dotenv()
        from configs.config import Config
        from infer.modules.vc.modules import VC
        cfg = Config()
        _vc = VC(cfg)
        _vc.hubert_model = None
        return _vc


# ── Audio helpers ─────────────────────────────────────

def _tts_to_wav(text, voice, out_wav, rate="+0%"):
    """Run edge-tts + PyAv decode, return 16kHz mono WAV path."""
    import edge_tts

    tmp_mp3 = os.path.join(os.getcwd(), "_gui_tts.mp3")

    async def run():
        comm = edge_tts.Communicate(text, voice, rate=rate)
        await comm.save(tmp_mp3)

    asyncio.run(run())

    import av
    import numpy as np

    resampler = av.AudioResampler(format="flt", layout="mono", rate=16000)
    container = av.open(tmp_mp3)
    frames = []
    for frame in container.decode(audio=0):
        for f in resampler.resample(frame):
            frames.append(f.to_ndarray())
    container.close()
    os.unlink(tmp_mp3)

    if not frames:
        raise RuntimeError("TTS 输出无音频数据")

    audio = np.concatenate(frames, axis=1).flatten()
    amax = np.abs(audio).max()
    if amax > 0:
        audio = audio / amax * 0.95

    import soundfile as sf
    sf.write(out_wav, audio.astype(np.float32), 16000)
    return out_wav


def _prepare_audio(src_path, out_wav):
    """Convert any audio to 16kHz mono WAV for RVC input."""
    import av
    import numpy as np
    import soundfile as sf

    resampler = av.AudioResampler(format="flt", layout="mono", rate=16000)
    container = av.open(src_path)
    frames = []
    for frame in container.decode(audio=0):
        for f in resampler.resample(frame):
            frames.append(f.to_ndarray())
    container.close()

    if not frames:
        raise RuntimeError("无法解码音频文件")

    audio = np.concatenate(frames, axis=1).flatten()
    amax = np.abs(audio).max()
    if amax > 0:
        audio = audio / amax * 0.95

    sf.write(out_wav, audio.astype(np.float32), 16000)
    return out_wav


def _run_uvr(src_path, out_dir):
    """Separate vocals from audio using demucs. Returns path to vocals.wav."""
    import subprocess

    demucs_bin = os.path.join(
        os.path.dirname(sys.executable), "Scripts", "demucs.exe")
    if not os.path.exists(demucs_bin):
        demucs_bin = "demucs"

    subprocess.run(
        [demucs_bin, "--two-stems", "vocals", src_path, "-o", out_dir],
        check=True, capture_output=True)

    stem_dir = os.path.join(out_dir, "htdemucs",
                            os.path.splitext(os.path.basename(src_path))[0])
    vocals = os.path.join(stem_dir, "vocals.wav")
    if not os.path.exists(vocals):
        raise RuntimeError(f"UVR 输出未找到: {vocals}")
    return vocals


def _trim_media(src_path, start, end, out_path):
    """Trim audio/video to [start, end] segment using ffmpeg. Output as 44.1kHz WAV."""
    import subprocess

    ffmpeg_bin = os.path.join(os.path.dirname(sys.executable), "Scripts", "ffmpeg.exe")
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


# ── Waveform helpers ─────────────────────────────────

def _fmt_time(seconds):
    """Format seconds as mm:ss."""
    if seconds < 0:
        seconds = 0
    m = int(seconds // 60)
    s = int(seconds % 60)
    return f"{m:02d}:{s:02d}"


def _load_audio_mono(filepath, target_sr=8000):
    """Extract mono float32 audio from audio/video file for waveform display."""
    import numpy as np
    import soundfile as sf
    import av

    ext = os.path.splitext(filepath)[1].lower()

    if ext in {'.wav', '.flac', '.ogg'}:
        audio, sr = sf.read(filepath, dtype='float32')
        if audio.ndim > 1:
            audio = audio.mean(axis=1)
    elif ext in {'.mp3', '.m4a', '.mp4', '.avi', '.mkv', '.mov', '.webm',
                 '.flv', '.wmv', '.m4v'}:
        resampler = av.AudioResampler(format="flt", layout="mono", rate=target_sr)
        container = av.open(filepath)
        frames = []
        for frame in container.decode(audio=0):
            for f in resampler.resample(frame):
                frames.append(f.to_ndarray())
        container.close()
        if not frames:
            raise RuntimeError("文件无音频流")
        audio = np.concatenate(frames, axis=1).flatten().astype(np.float32)
        return audio, target_sr
    else:
        audio, sr = sf.read(filepath, dtype='float32')
        if audio.ndim > 1:
            audio = audio.mean(axis=1)

    if sr != target_sr:
        n = int(len(audio) * target_sr / sr)
        indices = np.linspace(0, len(audio) - 1, n)
        audio = np.interp(indices, np.arange(len(audio)), audio)
    return audio.astype(np.float32), target_sr


# ── WaveformEditor widget ─────────────────────────────

class WaveformEditor(tk.Frame):
    """Audio waveform canvas with draggable start/end time sliders."""

    def __init__(self, parent, start_var, end_var, bg="#ffffff",
                 accent="#7c3aed", muted="#8884a8", fg="#1e1b4b"):
        super().__init__(parent, bg=bg)
        self._start_var = start_var
        self._end_var = end_var
        self._accent = accent
        self._bg = bg
        self._muted = muted
        self._fg = fg

        self._audio = None
        self._sr = 0
        self._duration = 0.0
        self._start_frac = 0.0
        self._end_frac = 1.0
        self._dragging = None
        self._playing = False
        self._volume = 0.8
        self._stream = None

        self._build()

    def _build(self):
        # Duration label
        dur_f = tk.Frame(self, bg=self._bg)
        dur_f.pack(fill=tk.X, padx=4, pady=(4, 0))
        self._dur_label = tk.Label(dur_f, text="总时长: --:--",
                                    bg=self._bg, fg=self._muted,
                                    font=("Consolas", 9))
        self._dur_label.pack(side=tk.LEFT)

        # Canvas
        self._canvas = tk.Canvas(self, bg="#f4f3fa", height=100,
                                  highlightthickness=0, relief=tk.FLAT)
        self._canvas.pack(fill=tk.X, padx=4, pady=(2, 0))
        self._canvas.bind("<Button-1>", self._on_mouse_down)
        self._canvas.bind("<B1-Motion>", self._on_mouse_move)
        self._canvas.bind("<ButtonRelease-1>", self._on_mouse_up)
        self._canvas.bind("<Configure>", lambda e: self._redraw())

        # Time range
        time_f = tk.Frame(self, bg=self._bg)
        time_f.pack(fill=tk.X, padx=4)
        self._range_label = tk.Label(time_f, text="00:00 — 结束",
                                      bg=self._bg, fg=self._fg,
                                      font=("Consolas", 9, "bold"))
        self._range_label.pack(side=tk.LEFT)

        # Playback controls
        ctrl = tk.Frame(self, bg=self._bg)
        ctrl.pack(fill=tk.X, padx=4, pady=(2, 4))
        tk.Label(ctrl, text="🔊", bg=self._bg, font=("", 8)).pack(side=tk.LEFT)
        self._vol_scale = ttk.Scale(ctrl, from_=0, to=100, value=80,
                                     command=self._on_volume, length=80)
        self._vol_scale.pack(side=tk.LEFT, padx=(2, 8))
        self._play_btn = ttk.Button(ctrl, text="▶ 播放",
                                     command=self._toggle_play, width=8)
        self._play_btn.pack(side=tk.LEFT)
        self._prog_label = tk.Label(ctrl, text="0:00 / 0:00",
                                     bg=self._bg, fg=self._muted,
                                     font=("Consolas", 9))
        self._prog_label.pack(side=tk.RIGHT)

    # ── Public API ──

    def load(self, filepath):
        """Load audio from file and redraw waveform."""
        try:
            audio, sr = _load_audio_mono(filepath, target_sr=8000)
            if len(audio) == 0:
                raise ValueError("音频为空")
            self._audio = audio
            self._sr = sr
            self._duration = len(audio) / sr
            self._start_frac = 0.0
            self._end_frac = 1.0
            self._update_vars()
            self._redraw()
        except Exception:
            self._audio = None
            self._sr = 0
            self._duration = 0.0
            self._canvas.delete("all")
            self._dur_label.configure(text="总时长: --:--")
            self._range_label.configure(text="无法加载音频")

    def clear(self):
        """Clear waveform display."""
        self._audio = None
        self._sr = 0
        self._duration = 0.0
        self._start_frac = 0.0
        self._end_frac = 1.0
        self._update_vars()
        self._canvas.delete("all")
        self._dur_label.configure(text="总时长: --:--")
        self._range_label.configure(text="00:00 — 结束")

    # ── Drawing ──

    def _redraw(self, *args):
        import numpy as np
        c = self._canvas
        c.delete("all")
        w = c.winfo_width()
        h = c.winfo_height()
        if w < 10 or h < 10 or self._audio is None:
            return

        audio = self._audio
        n = len(audio)
        n_points = min(w * 2, max(w, 200))
        bucket = n // n_points
        if bucket < 2:
            indices = np.linspace(0, n - 1, n_points).astype(int)
            peaks = np.abs(audio[indices])
        else:
            trunc = audio[:bucket * n_points].reshape(n_points, bucket)
            peaks = np.abs(trunc).max(axis=1)

        pmax = peaks.max()
        if pmax > 0:
            peaks = peaks / pmax

        mid = h // 2
        scale = mid - 4

        # Waveform polygon
        pts = []
        for i, p in enumerate(peaks):
            x = i * w / n_points
            pts.extend([x, mid - p * scale])
        for i in range(n_points - 1, -1, -1):
            x = i * w / n_points
            pts.extend([x, mid + peaks[i] * scale])

        if pts:
            c.create_polygon(pts, fill=self._accent, outline="", tags="wave")

        # Selected region overlay
        x1 = self._start_frac * w
        x2 = self._end_frac * w
        c.create_rectangle(x1, 0, x2, h, fill=self._accent,
                          stipple="gray25", outline="", tags="sel")

        # Handles
        self._draw_handle(x1, "start")
        self._draw_handle(x2, "end")

        # Duration + range labels
        self._dur_label.configure(text=f"总时长: {_fmt_time(self._duration)}")
        st = self._start_frac * self._duration
        et = self._end_frac * self._duration
        end_text = "结束" if self._end_frac >= 0.999 else _fmt_time(et)
        self._range_label.configure(text=f"{_fmt_time(st)} — {end_text}")

    def _draw_handle(self, x, which):
        c = self._canvas
        h = c.winfo_height()
        color = "#10893e" if which == "start" else "#e81123"
        tag = f"h_{which}"
        c.delete(tag)
        c.create_line(x, 0, x, h, fill=color, width=2, tags=tag)
        sz = 6
        c.create_polygon(x, 0, x - sz, sz, x + sz, sz,
                        fill=color, outline="", tags=tag)

    # ── Mouse interaction ──

    def _on_mouse_down(self, event):
        if self._audio is None:
            return
        w = self._canvas.winfo_width()
        if w < 1:
            return

        sx = self._start_frac * w
        ex = self._end_frac * w

        if abs(event.x - sx) <= 8:
            self._dragging = "start"
        elif abs(event.x - ex) <= 8:
            self._dragging = "end"
        else:
            xf = event.x / w
            if abs(xf - self._start_frac) <= abs(xf - self._end_frac):
                self._start_frac = max(0.0, min(xf, self._end_frac - 0.005))
                self._dragging = "start"
            else:
                self._end_frac = min(1.0, max(xf, self._start_frac + 0.005))
                self._dragging = "end"
            self._update_vars()
            self._redraw()

    def _on_mouse_move(self, event):
        if self._dragging is None or self._audio is None:
            return
        w = self._canvas.winfo_width()
        if w < 1:
            return
        xf = event.x / w
        if self._dragging == "start":
            self._start_frac = max(0.0, min(xf, self._end_frac - 0.005))
        else:
            self._end_frac = min(1.0, max(xf, self._start_frac + 0.005))
        self._update_vars()
        self._redraw()

    def _on_mouse_up(self, event):
        self._dragging = None

    def _update_vars(self):
        st = self._start_frac * self._duration
        et = self._end_frac * self._duration
        self._start_var.set(_fmt_time(st))
        if self._end_frac >= 0.999:
            self._end_var.set("")
        else:
            self._end_var.set(_fmt_time(et))

    # ── Playback ──

    def _on_volume(self, val):
        self._volume = float(val) / 100.0

    def _toggle_play(self):
        if self._playing:
            self._stop_playback()
        else:
            self._start_playback()

    def _start_playback(self):
        if self._audio is None:
            return
        import sounddevice as sd
        import numpy as np

        start_idx = int(self._start_frac * len(self._audio))
        end_idx = min(start_idx + int(5 * self._sr), len(self._audio))
        chunk = self._audio[start_idx:end_idx].copy()
        chunk *= self._volume
        chunk = np.clip(chunk, -1.0, 1.0)

        self._playing = True
        self._play_btn.configure(text="⏹ 停止")

        idx = [0]

        def callback(outdata, frames, time_info, status):
            remaining = len(chunk) - idx[0]
            if remaining <= 0:
                raise sd.CallbackStop()
            n = min(frames, remaining)
            outdata[:n, 0] = chunk[idx[0]:idx[0] + n]
            if n < frames:
                outdata[n:, 0] = 0
            idx[0] += n
            t = idx[0] / self._sr
            total_t = len(chunk) / self._sr
            self._prog_label.configure(
                text=f"{_fmt_time(t)} / {_fmt_time(total_t)}")

        def finished():
            self._prog_label.configure(text="0:00 / 0:00")
            self.root.after(0, self._stop_playback)

        self._stream = sd.OutputStream(
            samplerate=self._sr, channels=1, callback=callback,
            callback_blocksize=1024,
            finished_callback=finished)
        self._stream.start()

    def _stop_playback(self):
        import sounddevice as sd
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None
        self._playing = False
        self._play_btn.configure(text="▶ 播放")
        try:
            sd.stop()
        except Exception:
            pass

    def destroy(self):
        self._stop_playback()
        super().destroy()


# ── GUI Application ───────────────────────────────────

class YknTtsApp:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("ykn TTS 语音合成")
        self.root.geometry("620x780")
        self.root.minsize(560, 700)

        self._busy = False
        self._last_output = None
        self._advanced_visible = False

        self._setup_theme()

        # Variables
        self.voice_var = tk.StringVar(value=list(VOICES.keys())[0])
        self.mode_var = tk.StringVar(value="text")
        self.audio_path_var = tk.StringVar()
        self.tts_voice_var = tk.StringVar(value=TTS_VOICES[0])
        self.speed_var = tk.IntVar(value=0)
        self.pitch_var = tk.IntVar(value=0)
        self.f0_method_var = tk.StringVar(value="rmvpe")
        self.index_path_var = tk.StringVar()
        self.index_rate_var = tk.DoubleVar(value=0.85)
        self.filter_radius_var = tk.IntVar(value=2)
        self.resample_sr_var = tk.StringVar(value="0")
        self.rms_mix_var = tk.DoubleVar(value=0.2)
        self.protect_var = tk.DoubleVar(value=0.25)
        self.out_dir_var = tk.StringVar(
            value=os.path.join(PROJECT_ROOT, "output"))
        self.uvr_var = tk.BooleanVar(value=False)
        self.start_time_var = tk.StringVar(value="")
        self.end_time_var = tk.StringVar(value="")
        self.out_name_var = tk.StringVar(value="yukina_tts.wav")
        self.status_var = tk.StringVar(value="就绪")

        self._build_ui()

        self.voice_var.trace_add("write", self._on_voice_change)
        self.audio_path_var.trace_add("write", self._gen_output_name)
        self.uvr_var.trace_add("write", self._gen_output_name)
        self._on_voice_change()
        self._on_mode_change()
        self._setup_drag_drop()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _on_voice_change(self, *args):
        v = VOICES.get(self.voice_var.get(), {})
        idx = v.get("index", "")
        if idx and not os.path.isabs(idx):
            idx = os.path.join(RVC_DIR, idx)
        self.index_path_var.set(idx)
        self._gen_output_name()

    def _gen_output_name(self, *args):
        voice_name = self.voice_var.get()
        eng = voice_name.split()[-1].lower() if voice_name else "yukina"
        tag = eng

        is_cover = self.uvr_var.get() and self.mode_var.get() == "audio"
        mode_prefix = "cover_" if is_cover else ""

        if self.mode_var.get() == "text":
            text = self.text_input.get("1.0", tk.END).strip()
            prefix = text[:5].replace("\n", "").replace("\r", "") if text else "tts"
            suffix = ""
        else:
            ap = self.audio_path_var.get().strip()
            prefix = os.path.splitext(os.path.basename(ap))[0][:5] if ap else "audio"
            if is_cover:
                suffix = ""
            else:
                ext = os.path.splitext(ap)[1].lower()
                suffix = "_视频转" if ext in self.VIDEO_EXTS else "_音频转"
        self.out_name_var.set(f"{mode_prefix}{tag}_{prefix}{suffix}.wav")

    # ── Theme ──────────────────────────────────────────

    def _setup_theme(self):
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except Exception:
            pass

        BG = "#f8f7fc"
        FG = "#1e1b4b"
        ACCENT = "#7c3aed"
        ACCENT_DARK = "#6d28d9"
        SURFACE = "#ffffff"
        BORDER = "#e2e0f0"
        MUTED = "#8884a8"

        self.root.configure(bg=BG)

        style.configure(".", background=BG, foreground=FG, font=("Microsoft YaHei", 9))
        style.configure("Title.TLabel", font=("Microsoft YaHei", 16, "bold"),
                        foreground=ACCENT_DARK, background=BG)
        style.configure("Subtitle.TLabel", font=("Microsoft YaHei", 9),
                        foreground=MUTED, background=BG)
        style.configure("Card.TFrame", background=SURFACE, relief="solid",
                        borderwidth=1)
        style.configure("Card.TLabelframe", background=SURFACE, relief="solid",
                        borderwidth=1)
        style.configure("Card.TLabelframe.Label", background=SURFACE,
                        foreground=ACCENT_DARK, font=("Microsoft YaHei", 10, "bold"))
        style.configure("Section.TLabel", font=("Microsoft YaHei", 10, "bold"),
                        foreground=FG, background=BG)
        style.configure("Muted.TLabel", foreground=MUTED, background=BG,
                        font=("Microsoft YaHei", 8))

        # Buttons
        style.configure("Primary.TButton", background=ACCENT,
                        foreground="white", borderwidth=0, padding=(24, 6),
                        font=("Microsoft YaHei", 10, "bold"))
        style.map("Primary.TButton",
                  background=[("active", ACCENT_DARK), ("disabled", "#c4b5fd")],
                  foreground=[("disabled", "#e8e5f8")])
        style.configure("TButton", padding=(8, 4))

        # Combobox
        style.configure("TCombobox", fieldbackground=SURFACE,
                        selectbackground=ACCENT, selectforeground="white")

        # Progressbar
        style.configure("TProgressbar", troughcolor=BG,
                        background=ACCENT, bordercolor=BG, thickness=6)

        # Checkbutton
        style.configure("TCheckbutton", background=BG)

        # Radiobutton
        style.configure("TRadiobutton", background=BG)

        self._theme = {"bg": BG, "fg": FG, "accent": ACCENT,
                       "surface": SURFACE, "border": BORDER, "muted": MUTED}

    # ── UI helpers ────────────────────────────────────

    def _toggle_advanced(self):
        if self._advanced_visible:
            self._advanced_frame.pack_forget()
            self._toggle_btn.configure(text="展开 ▼")
        else:
            self._advanced_frame.pack(fill=tk.X, padx=4, pady=(0, 8),
                                       after=self._toggle_bar)
            self._toggle_btn.configure(text="收起 ▲")
        self._advanced_visible = not self._advanced_visible

    def _build_ui(self):
        t = self._theme
        main = tk.Frame(self.root, bg=t["bg"])
        main.pack(fill=tk.BOTH, expand=True)

        # ── Header ──
        hdr = tk.Frame(main, bg=t["bg"])
        hdr.pack(fill=tk.X, padx=16, pady=(14, 0))
        ttk.Label(hdr, text="ykn TTS 语音合成", style="Title.TLabel").pack(anchor=tk.W)
        ttk.Label(hdr, text="多角色 AI 音色转换 · 11 音色 · TTS + 歌曲翻唱",
                  style="Subtitle.TLabel").pack(anchor=tk.W, pady=(2, 0))

        # ── Card 1: Voice ──
        vc = tk.Frame(main, bg=t["surface"], highlightthickness=1,
                      highlightbackground=t["border"], highlightcolor=t["border"])
        vc.pack(fill=tk.X, padx=12, pady=(12, 6))
        vch = tk.Frame(vc, bg=t["surface"])
        vch.pack(fill=tk.X, padx=14, pady=(10, 4))
        ttk.Label(vch, text="🎤 音色选择", style="Section.TLabel").pack(anchor=tk.W)
        ttk.Combobox(vch, textvariable=self.voice_var,
                     values=list(VOICES.keys()), state="readonly",
                     font=("Microsoft YaHei", 12)).pack(fill=tk.X, pady=(6, 8))

        # ── Card 2: Input ──
        ic = tk.Frame(main, bg=t["surface"], highlightthickness=1,
                      highlightbackground=t["border"], highlightcolor=t["border"])
        ic.pack(fill=tk.X, padx=12, pady=(0, 6))

        # Mode selector
        mf = tk.Frame(ic, bg=t["surface"])
        mf.pack(fill=tk.X, padx=14, pady=(10, 6))
        ttk.Label(mf, text="输入模式", style="Section.TLabel").pack(side=tk.LEFT)
        ttk.Radiobutton(mf, text="📝 文本", variable=self.mode_var, value="text",
                        command=self._on_mode_change).pack(side=tk.LEFT, padx=(12, 8))
        ttk.Radiobutton(mf, text="🎵 音视频", variable=self.mode_var, value="audio",
                        command=self._on_mode_change).pack(side=tk.LEFT)

        sep = tk.Frame(ic, bg=t["border"], height=1)
        sep.pack(fill=tk.X, padx=14)

        # Text input area
        self.text_frame = tk.Frame(ic, bg=t["surface"])
        self.text_input = tk.Text(self.text_frame, height=4,
                                  font=("Microsoft YaHei", 10),
                                  wrap=tk.WORD, relief=tk.FLAT, borderwidth=0,
                                  bg="#f4f3fa", fg=t["fg"],
                                  insertbackground=t["accent"],
                                  selectbackground=t["accent"],
                                  selectforeground="white",
                                  padx=8, pady=8)
        self.text_input.pack(fill=tk.BOTH, expand=True, padx=14, pady=(8, 0))
        self.text_input.bind("<KeyRelease>", self._gen_output_name)
        tcf = tk.Frame(self.text_frame, bg=t["surface"])
        tcf.pack(fill=tk.X, padx=14, pady=(6, 10))
        ttk.Label(tcf, text="语音:").pack(side=tk.LEFT)
        ttk.Combobox(tcf, textvariable=self.tts_voice_var,
                     values=TTS_VOICES, state="readonly",
                     width=26).pack(side=tk.LEFT, padx=(6, 10))
        ttk.Label(tcf, text="语速:").pack(side=tk.LEFT)
        ttk.Scale(tcf, from_=-50, to=100, variable=self.speed_var,
                  command=lambda v: self.speed_var.set(int(round(float(v))))).pack(
            side=tk.LEFT, fill=tk.X, expand=True, padx=(6, 4))
        self.speed_label = ttk.Label(tcf, text="正常", width=6, anchor=tk.E,
                                     style="Muted.TLabel")
        self.speed_label.pack(side=tk.RIGHT)
        self.speed_var.trace_add("write",
            lambda *a: self.speed_label.configure(
                text=f"{self.speed_var.get():+d}%" if self.speed_var.get() != 0 else "正常"))

        # Audio/Video input area
        self.audio_frame = tk.Frame(ic, bg=t["surface"])
        # File row
        afr = tk.Frame(self.audio_frame, bg=t["surface"])
        afr.pack(fill=tk.X, padx=14, pady=(8, 0))
        self._drop_label = tk.Label(afr, text="拖拽音频/视频文件到此处，或点击浏览",
                                    bg="#f4f3fa", fg=t["muted"],
                                    font=("Microsoft YaHei", 9),
                                    anchor=tk.CENTER, height=2)
        self._drop_label.pack(fill=tk.X)
        self._drop_label.bind("<Button-1>", lambda e: self._browse_audio())
        # File path display (shown after file selected)
        self._file_path_label = tk.Label(afr, text="", bg=t["surface"],
                                         fg=t["fg"], font=("Consolas", 9, "bold"),
                                         anchor=tk.W)
        ttk.Button(afr, text="浏览...", command=self._browse_audio).pack(
            side=tk.RIGHT, padx=(6, 0))

        # Options row
        optf = tk.Frame(self.audio_frame, bg=t["surface"])
        optf.pack(fill=tk.X, padx=14, pady=(6, 2))
        ttk.Checkbutton(optf, text="人声分离 (UVR) — 去 BGM / 背景音乐",
                        variable=self.uvr_var).pack(side=tk.LEFT)

        # Waveform editor
        wf = tk.Frame(self.audio_frame, bg=t["surface"])
        wf.pack(fill=tk.X, padx=14, pady=(0, 6))
        ttk.Label(wf, text="📈 时间段选择", style="Muted.TLabel").pack(anchor=tk.W, pady=(0, 2))
        self._waveform = WaveformEditor(
            wf,
            start_var=self.start_time_var,
            end_var=self.end_time_var,
            bg=t["surface"], accent=t["accent"],
            muted=t["muted"], fg=t["fg"],
        )
        self._waveform.pack(fill=tk.X)

        # ── Card 3: Advanced (collapsible) ──
        ac = tk.Frame(main, bg=t["surface"], highlightthickness=1,
                      highlightbackground=t["border"], highlightcolor=t["border"])
        ac.pack(fill=tk.X, padx=12, pady=(0, 6))
        self._toggle_bar = tk.Frame(ac, bg=t["surface"])
        self._toggle_bar.pack(fill=tk.X, padx=14, pady=(10, 10))
        ttk.Label(self._toggle_bar, text="⚙ 高级参数",
                  style="Section.TLabel").pack(side=tk.LEFT)
        self._toggle_btn = ttk.Button(self._toggle_bar, text="展开 ▼",
                                      command=self._toggle_advanced, width=8)
        self._toggle_btn.pack(side=tk.RIGHT)

        self._advanced_frame = ttk.Frame(ac)

        # Inner card for params
        pf = ttk.Frame(self._advanced_frame)
        pf.pack(fill=tk.X, padx=14, pady=(0, 10))

        self._slider(pf, "音高偏移", self.pitch_var, -24, 24, 1,
                     lambda v: f"{int(float(v)):+d}")
        self._combo(pf, "F0 算法", self.f0_method_var, F0_METHODS)
        self._path_row(pf, "索引文件", self.index_path_var, self._browse_index)
        self._slider(pf, "Index 比率", self.index_rate_var, 0, 1, 0.05,
                     lambda v: f"{v:.2f}")
        self._slider(pf, "滤波半径", self.filter_radius_var, 0, 10, 1,
                     lambda v: str(int(float(v))))
        self._combo(pf, "重采样率(0=不变)", self.resample_sr_var,
                   ["0", "16000", "22050", "24000", "32000", "44100", "48000"])
        self._slider(pf, "RMS 混合", self.rms_mix_var, 0, 1, 0.05,
                     lambda v: f"{v:.2f}")
        self._slider(pf, "清音保护", self.protect_var, 0, 0.5, 0.05,
                     lambda v: f"{v:.2f}")

        # ── Card 4: Output ──
        oc = tk.Frame(main, bg=t["surface"], highlightthickness=1,
                      highlightbackground=t["border"], highlightcolor=t["border"])
        oc.pack(fill=tk.X, padx=12, pady=(0, 6))
        och = tk.Frame(oc, bg=t["surface"])
        och.pack(fill=tk.X, padx=14, pady=(10, 4))
        ttk.Label(och, text="输出设置", style="Section.TLabel").pack(anchor=tk.W)
        of = tk.Frame(oc, bg=t["surface"])
        of.pack(fill=tk.X, padx=14, pady=(2, 6))

        ttk.Label(of, text="目录:").pack(side=tk.LEFT)
        ttk.Entry(of, textvariable=self.out_dir_var,
                  font=("Consolas", 9)).pack(side=tk.LEFT, fill=tk.X,
                                              expand=True, padx=(6, 4))
        ttk.Button(of, text="浏览...", command=self._browse_output_dir).pack(side=tk.RIGHT)
        nf = tk.Frame(oc, bg=t["surface"])
        nf.pack(fill=tk.X, padx=14, pady=(0, 8))
        ttk.Label(nf, text="文件:", style="Muted.TLabel").pack(side=tk.LEFT)
        ttk.Label(nf, textvariable=self.out_name_var,
                  font=("Consolas", 9, "bold"),
                  foreground=t["fg"], background=t["surface"]).pack(
            side=tk.LEFT, padx=(6, 0))

        # ── Actions ──
        bf = tk.Frame(main, bg=t["bg"])
        bf.pack(fill=tk.X, padx=12, pady=(4, 6))
        self.convert_btn = ttk.Button(bf, text="开始合成",
                                      command=self._start_conversion,
                                      style="Primary.TButton")
        self.convert_btn.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
        self.play_btn = ttk.Button(bf, text="▶ 播放",
                                   command=self._play, state=tk.DISABLED)
        self.play_btn.pack(side=tk.RIGHT)

        # Progress
        pf = tk.Frame(main, bg=t["bg"])
        pf.pack(fill=tk.X, padx=12, pady=(0, 2))
        self.progress = ttk.Progressbar(pf, mode="indeterminate")
        self.progress.pack(fill=tk.X)

        # Status
        self.status_label = tk.Label(main, textvariable=self.status_var,
                                     font=("Microsoft YaHei", 8),
                                     fg=t["muted"], bg=t["bg"], anchor=tk.W)
        self.status_label.pack(fill=tk.X, padx=16, pady=(2, 0))

        # ── Log ──
        lc = tk.Frame(main, bg=t["surface"], highlightthickness=1,
                      highlightbackground=t["border"], highlightcolor=t["border"])
        lc.pack(fill=tk.BOTH, expand=True, padx=12, pady=(4, 8))
        lch = tk.Frame(lc, bg=t["surface"])
        lch.pack(fill=tk.X, padx=14, pady=(8, 4))
        ttk.Label(lch, text="运行日志", style="Section.TLabel").pack(anchor=tk.W)
        log_container = tk.Frame(lc, bg="#1e1e1e")
        log_container.pack(fill=tk.BOTH, expand=True, padx=14, pady=(0, 8))
        self.log_text = tk.Text(log_container, height=6,
                                font=("Consolas", 9),
                                state=tk.DISABLED,
                                bg="#1e1e1e", fg="#d4d4d4",
                                wrap=tk.WORD, relief=tk.FLAT, borderwidth=0)
        log_scroll = ttk.Scrollbar(log_container, command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=log_scroll.set)
        self.log_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        log_scroll.pack(side=tk.RIGHT, fill=tk.Y)

    def _slider(self, parent, label, var, lo, hi, step, fmt):
        row = ttk.Frame(parent)
        row.pack(fill=tk.X, pady=1)
        ttk.Label(row, text=label, width=20, anchor=tk.W).pack(side=tk.LEFT)

        def snap(val):
            v = float(val)
            if step >= 1:
                var.set(int(round(v)))
            else:
                var.set(round(v / step) * step)

        ttk.Scale(row, from_=lo, to=hi, variable=var,
                  command=snap).pack(side=tk.LEFT, fill=tk.X,
                                     expand=True, padx=(4, 4))
        lbl = ttk.Label(row, width=7, anchor=tk.E)
        lbl.pack(side=tk.RIGHT)

        def update(*a):
            lbl.configure(text=fmt(var.get()))
        var.trace_add("write", update)
        update()

    def _combo(self, parent, label, var, values):
        row = ttk.Frame(parent)
        row.pack(fill=tk.X, pady=1)
        ttk.Label(row, text=label, width=20, anchor=tk.W).pack(side=tk.LEFT)
        ttk.Combobox(row, textvariable=var, values=values,
                     state="readonly", width=14).pack(side=tk.LEFT, padx=(4, 0))

    def _path_row(self, parent, label, var, browse_cmd):
        row = ttk.Frame(parent)
        row.pack(fill=tk.X, pady=1)
        ttk.Label(row, text=label, width=20, anchor=tk.W).pack(side=tk.LEFT)
        ttk.Entry(row, textvariable=var,
                  font=("Consolas", 9)).pack(side=tk.LEFT, fill=tk.X,
                                              expand=True, padx=(4, 4))
        ttk.Button(row, text="浏览...", command=browse_cmd).pack(side=tk.RIGHT)

    # ── Mode switching ───────────────────────────────

    def _on_mode_change(self):
        if self.mode_var.get() == "text":
            self.audio_frame.pack_forget()
            self.text_frame.pack(fill=tk.BOTH, expand=True)
        else:
            self.text_frame.pack_forget()
            self.audio_frame.pack(fill=tk.X)
            self._update_drop_display()
        self._gen_output_name()

    # ── File dialogs ─────────────────────────────────

    VIDEO_EXTS = {'.mp4', '.avi', '.mkv', '.mov', '.webm', '.flv', '.wmv', '.m4v'}

    def _browse_audio(self):
        path = filedialog.askopenfilename(
            title="选择音频或视频文件",
            filetypes=[("音视频文件", "*.wav *.mp3 *.flac *.ogg *.m4a *.mp4 *.avi *.mkv *.mov *.webm *.flv"),
                       ("音频文件", "*.wav *.mp3 *.flac *.ogg *.m4a"),
                       ("视频文件", "*.mp4 *.avi *.mkv *.mov *.webm *.flv"),
                       ("所有文件", "*.*")])
        if path:
            self.audio_path_var.set(path)
            self._update_drop_display()

    def _handle_drop_file(self, filepath):
        """Handle a file dropped onto the window via native DnD."""
        self.audio_path_var.set(filepath)
        self._update_drop_display()
        if self.mode_var.get() == "text":
            self.mode_var.set("audio")

    def _update_drop_display(self):
        path = self.audio_path_var.get().strip()
        if path and os.path.exists(path):
            basename = os.path.basename(path)
            self._drop_label.configure(text=basename, fg=self._theme["fg"])
            if hasattr(self, '_waveform'):
                self._waveform.load(path)
        else:
            self._drop_label.configure(
                text="拖拽音频/视频文件到此处，或点击浏览",
                fg=self._theme["muted"])
            if hasattr(self, '_waveform'):
                self._waveform.clear()

    def _setup_drag_drop(self):
        """Register Windows native file-drop (WM_DROPFILES) via ctypes."""
        if sys.platform != "win32":
            return

        self.root.update_idletasks()
        hwnd = int(self.root.winfo_id())
        if not hwnd:
            self.root.after(100, self._setup_drag_drop)
            return

        user32 = ctypes.windll.user32
        shell32 = ctypes.windll.shell32
        WM_DROPFILES = 0x0233
        GWL_WNDPROC = -4

        WNDPROC_T = ctypes.CFUNCTYPE(
            ctypes.c_longlong, ctypes.c_void_p, ctypes.c_uint,
            ctypes.c_void_p, ctypes.c_void_p)

        user32.GetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int]
        user32.GetWindowLongPtrW.restype = ctypes.c_longlong
        user32.SetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int, WNDPROC_T]
        user32.SetWindowLongPtrW.restype = WNDPROC_T
        user32.CallWindowProcW.argtypes = [WNDPROC_T, ctypes.c_void_p, ctypes.c_uint,
                                           ctypes.c_void_p, ctypes.c_void_p]
        user32.CallWindowProcW.restype = ctypes.c_longlong

        shell32.DragAcceptFiles.argtypes = [ctypes.c_void_p, ctypes.c_bool]
        shell32.DragAcceptFiles.restype = None
        shell32.DragQueryFileW.argtypes = [ctypes.c_void_p, ctypes.c_uint,
                                           ctypes.c_wchar_p, ctypes.c_uint]
        shell32.DragQueryFileW.restype = ctypes.c_uint
        shell32.DragFinish.argtypes = [ctypes.c_void_p]
        shell32.DragFinish.restype = None

        old_val = user32.GetWindowLongPtrW(ctypes.c_void_p(hwnd), GWL_WNDPROC)

        def wnd_proc(hwnd_p, msg, wparam, lparam):
            if msg == WM_DROPFILES:
                n = shell32.DragQueryFileW(wparam, 0xFFFFFFFF, None, 0)
                if n > 0:
                    buf = ctypes.create_unicode_buffer(260)
                    shell32.DragQueryFileW(wparam, 0, buf, 260)
                    if os.path.exists(buf.value):
                        self.root.after(0, lambda: self._handle_drop_file(buf.value))
                shell32.DragFinish(wparam)
                return 0
            return user32.CallWindowProcW(WNDPROC_T(old_val), hwnd_p, msg, wparam, lparam)

        self._dnd_cb = WNDPROC_T(wnd_proc)
        user32.SetWindowLongPtrW(ctypes.c_void_p(hwnd), GWL_WNDPROC, self._dnd_cb)
        shell32.DragAcceptFiles(ctypes.c_void_p(hwnd), True)

    def _browse_index(self):
        initial = os.path.join(RVC_DIR, "logs")
        path = filedialog.askopenfilename(
            title="选择索引文件", initialdir=initial,
            filetypes=[("Index 文件", "*.index"), ("所有文件", "*.*")])
        if path:
            self.index_path_var.set(path)

    def _browse_output_dir(self):
        path = filedialog.askdirectory(
            title="选择输出文件夹",
            initialdir=self.out_dir_var.get())
        if path:
            self.out_dir_var.set(path)

    # ── Logging ──────────────────────────────────────

    def _log(self, msg):
        self.root.after(0, lambda: self._append_log(msg))

    def _append_log(self, msg):
        self.log_text.configure(state=tk.NORMAL)
        self.log_text.insert(tk.END, msg + "\n")
        self.log_text.see(tk.END)
        self.log_text.configure(state=tk.DISABLED)

    def _status(self, msg, color="#8884a8"):
        self.root.after(0, lambda: (
            self.status_var.set(msg),
            self.status_label.configure(fg=color)
        ))

    # ── Conversion (in-process, model stays loaded) ──

    def _start_conversion(self):
        if self._busy:
            return

        if self.mode_var.get() == "text":
            text = self.text_input.get("1.0", tk.END).strip()
            if not text:
                messagebox.showwarning("输入为空", "请输入要合成的文本。")
                return
            audio_path = ""
        else:
            audio_path = self.audio_path_var.get().strip()
            if not audio_path:
                messagebox.showwarning("未选择文件", "请选择输入文件。")
                return
            if not os.path.exists(audio_path):
                messagebox.showwarning("文件不存在",
                                       f"文件不存在:\n{audio_path}")
                return
            text = ""

        out_dir = self.out_dir_var.get().strip()
        if not out_dir:
            messagebox.showwarning("输出路径", "请选择输出文件夹。")
            return
        os.makedirs(out_dir, exist_ok=True)
        out_path = os.path.join(out_dir, self.out_name_var.get())

        v = VOICES[self.voice_var.get()]
        index_path = self.index_path_var.get().strip()

        try:
            resample_sr = int(self.resample_sr_var.get())
        except (ValueError, tk.TclError):
            resample_sr = 0

        # Clear log
        self.log_text.configure(state=tk.NORMAL)
        self.log_text.delete("1.0", tk.END)
        self.log_text.configure(state=tk.DISABLED)

        self._set_busy(True)
        self._status("正在合成...", "#0078d4")
        self.play_btn.configure(state=tk.DISABLED)

        params = dict(
            mode=self.mode_var.get(),
            text=text,
            audio_path=audio_path,
            out_path=out_path,
            model_name=v["model"],
            index_path=index_path,
            pitch=self.pitch_var.get(),
            f0_method=self.f0_method_var.get(),
            index_rate=self.index_rate_var.get(),
            filter_radius=self.filter_radius_var.get(),
            resample_sr=resample_sr,
            rms_mix_rate=self.rms_mix_var.get(),
            protect=self.protect_var.get(),
            tts_voice=self.tts_voice_var.get(),
            tts_speed=self.speed_var.get(),
            uvr_enabled=self.mode_var.get() == "audio" and self.uvr_var.get(),
            start_time=self.start_time_var.get().strip(),
            end_time=self.end_time_var.get().strip(),
        )
        threading.Thread(target=self._run_conversion, args=(params,),
                         daemon=True).start()

    def _run_conversion(self, p):
        """Run full TTS+RVC pipeline in-process. Model stays loaded between calls."""
        import time
        import soundfile as sf

        tmp_wav = None
        try:
            t0 = time.time()

            # ── Step 1 & 2: Get 16kHz mono WAV ──
            if p["mode"] == "text":
                self._log("=" * 50)
                self._log(f"TTS 输入: {p['text'][:50]}...")
                self._status("TTS 语音合成中...", "#0078d4")
                tmp_wav = os.path.join(os.getcwd(), "_gui_input.wav")
                rate_str = f"{p.get('tts_speed', 0):+d}%"
                _tts_to_wav(p["text"], p["tts_voice"], tmp_wav, rate=rate_str)
                self._log(f"[1/2] TTS 完成 ({time.time() - t0:.1f}s)")
            else:
                self._log("=" * 50)
                ext = os.path.splitext(p["audio_path"])[1].lower()
                is_video = ext in self.VIDEO_EXTS
                file_type = "视频" if is_video else "音频"
                self._log(f"加载{file_type}: {p['audio_path']}")
                self._status("预处理中...", "#0078d4")

                # Determine source path (may be trimmed)
                src_path = p["audio_path"]
                has_trim = bool(p.get("start_time") or p.get("end_time"))
                has_uvr = p.get("uvr_enabled")
                trimmed_wav = None

                if has_trim:
                    trimmed_wav = os.path.join(os.getcwd(), "_gui_trimmed.wav")
                    trim_start = p["start_time"]
                    trim_end = p["end_time"]
                    self._log(f"  裁剪: {trim_start or '00:00'} → {trim_end or '结尾'}")
                    _trim_media(src_path, trim_start, trim_end, trimmed_wav)
                    src_path = trimmed_wav

                if has_uvr:
                    total_steps = 3 + (1 if has_trim else 0)
                    self._log(f"[1/{total_steps}] 人声分离 (UVR)...")
                    self._status("UVR 人声分离中...", "#0078d4")
                    uvr_dir = os.path.join(os.getcwd(), "_gui_uvr")
                    vocals_path = _run_uvr(src_path, uvr_dir)
                    self._log(f"  人声提取完成 ({time.time() - t0:.1f}s)")
                    tmp_wav = os.path.join(os.getcwd(), "_gui_input.wav")
                    _prepare_audio(vocals_path, tmp_wav)
                    self._log(f"[2/{total_steps}] 音频预处理完成 ({time.time() - t0:.1f}s)")
                else:
                    total_steps = 2 + (1 if has_trim else 0)
                    step = 2 if has_trim else 1
                    tmp_wav = os.path.join(os.getcwd(), "_gui_input.wav")
                    _prepare_audio(src_path, tmp_wav)
                    self._log(f"[{step}/{total_steps}] 音频预处理完成 ({time.time() - t0:.1f}s)")

            # ── Step 3: RVC voice conversion ──
            global _current_model

            has_trim_final = bool(p.get("start_time") or p.get("end_time"))
            has_uvr_final = p.get("uvr_enabled")
            if has_uvr_final:
                step_tag = f"{3 + (1 if has_trim_final else 0)}/{3 + (1 if has_trim_final else 0)}"
            else:
                step_tag = f"{2 + (1 if has_trim_final else 0)}/{2 + (1 if has_trim_final else 0)}"
            self._status("加载 RVC 模型...", "#0078d4")
            self._log(f"[{step_tag}] 加载 RVC 模型...")
            vc = _get_vc()

            if _current_model != p["model_name"]:
                self._log(f"  切换模型: {p['model_name']}")
                vc.get_vc(p["model_name"])
                _current_model = p["model_name"]
                self._log(f"  模型加载完成 ({time.time() - t0:.1f}s)")

            # Resolve index
            idx = p["index_path"]
            if idx and not os.path.isabs(idx):
                idx = os.path.join(RVC_DIR, idx)
            if not os.path.exists(idx):
                self._log(f"  WARNING: index 不存在: {idx}")
                idx = ""

            self._log(f"  参数: pitch={p['pitch']} f0={p['f0_method']} "
                      f"idx_rate={p['index_rate']} filter={p['filter_radius']} "
                      f"rms={p['rms_mix_rate']} protect={p['protect']}")
            self._status("RVC 音色转换中...", "#0078d4")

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
            self._log(f"  推理: {infer_time:.1f}s | 总耗时: {total_t:.1f}s")
            self._log(f"  输出: {p['out_path']} ({sr}Hz, {dur:.1f}s)")
            self._log("=" * 50)

            self._status(f"合成完成! ({total_t:.0f}s)", "#10893e")
            self._last_output = p["out_path"]
            self.root.after(0,
                lambda: self.play_btn.configure(state=tk.NORMAL))

        except Exception as e:
            self._log(f"ERROR: {e}")
            self._status(f"错误: {e}", "#e81123")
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
            self._set_busy(False)

    # ── Play ──────────────────────────────────────────

    def _play(self):
        target = self._last_output
        if target and os.path.exists(target):
            os.startfile(target)
        else:
            messagebox.showwarning("文件不存在", "请先完成一次合成。")

    # ── UI state ─────────────────────────────────────

    def _set_busy(self, busy):
        self.root.after(0, lambda: self._do_set_busy(busy))

    def _do_set_busy(self, busy):
        self._busy = busy
        self.convert_btn.configure(state=tk.DISABLED if busy else tk.NORMAL)
        if busy:
            self.progress.start(10)
        else:
            self.progress.stop()

    def _on_close(self):
        if self._busy:
            if not messagebox.askyesno("正在运行", "合成尚未完成，确定要退出吗？"):
                return
        self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    YknTtsApp().run()
