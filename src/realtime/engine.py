"""RealtimeEngine — callback+queue+thread pipeline, auto GPU/CPU.

InputStream callback → in_queue → process thread (GPU or CPU) → out_queue → OutputStream callback.
GPU: no thread limit needed (CUDA doesn't use OpenMP).
CPU: torch.set_num_threads(1) to avoid OpenMP × PortAudio WASAPI crash.
"""
import time
import queue
import threading
import numpy as np
import sounddevice as sd

from .pipeline import RVCBlockProcessor
from .utils import find_input_device, find_output_device


def _cuda_available():
    try:
        import torch
        return torch.cuda.is_available()
    except Exception:
        return False


class RealtimeEngine:
    """Manages the realtime voice conversion audio pipeline.

    Uses separate InputStream + OutputStream (not full-duplex) so that
    input and output devices can live on different WASAPI hardware.
    """

    def __init__(
        self,
        voice_pth,
        voice_index=None,
        input_device=None,
        output_device=None,
        block_size=2048,
        sample_rate=48000,
    ):
        self.sample_rate = sample_rate
        self.block_size = block_size
        self._running = False
        self._in_stream = None
        self._out_stream = None
        self._process_thread = None

        self._use_gpu = _cuda_available()

        # Init RVC processor (auto GPU/CPU)
        try:
            self.processor = RVCBlockProcessor(
                pth_path=voice_pth,
                index_path=voice_index,
                f0_method="fcpe",
                device="cuda" if self._use_gpu else "cpu",
            )
        except Exception as e:
            raise RuntimeError(
                f"RVC 模型加载失败: {e}\n"
                "请确认模型文件完整，且 torchfcpe 已安装 (pip install torchfcpe)")
        self.tgt_sr = self.processor.tgt_sr

        # Resamplers (lazy init)
        self._resample_in = None
        self._resample_out = None
        self._resample_in_sr = None
        self._resample_out_sr = None

        # Device IDs — resolve name or index
        if isinstance(input_device, str):
            input_device = find_input_device(input_device)
        if isinstance(output_device, str):
            output_device = find_output_device(output_device)
        self._input_device = input_device
        self._output_device = output_device

        # Queues between input → process → output
        self._in_queue = queue.Queue(maxsize=8)
        self._out_queue = queue.Queue(maxsize=8)

        # SOLA crossfade state
        self._crossover_size = min(block_size // 4, 256)
        self._prev_tail = np.zeros(0, dtype=np.float32)

        # VAD state
        self._vad_threshold = 0.01
        self._vad_silence_ms = 600
        self._silence_counter = 0
        self._vad_active = False

        # Monitor toggle
        self._monitor_enabled = True

        # Monitoring (read by UI timer)
        self._last_rms = 0.0
        self._last_latency_ms = 0.0

    # ── Public API ──────────────────────────────────────

    @property
    def device_info(self):
        return "GPU (CUDA)" if self._use_gpu else "CPU"

    def start(self):
        if self._running:
            return
        self._running = True

        # Input stream: mic → queue
        self._in_stream = sd.InputStream(
            samplerate=self.sample_rate,
            blocksize=self.block_size,
            device=self._input_device,
            channels=1,
            dtype="float32",
            callback=self._input_callback,
            latency="low",
        )

        # Output stream: queue → speaker
        self._out_stream = sd.OutputStream(
            samplerate=self.sample_rate,
            blocksize=self.block_size,
            device=self._output_device,
            channels=1,
            dtype="float32",
            callback=self._output_callback,
            latency="low",
        )

        # Processing thread: in_queue → RVC → out_queue
        self._process_thread = threading.Thread(
            target=self._process_loop, daemon=True)
        self._process_thread.start()

        self._in_stream.start()
        self._out_stream.start()

    def stop(self):
        self._running = False
        # Drain queues to unblock threads
        for q in (self._in_queue, self._out_queue):
            while not q.empty():
                try:
                    q.get_nowait()
                except queue.Empty:
                    break
        if self._in_stream is not None:
            self._in_stream.stop()
            self._in_stream.close()
            self._in_stream = None
        if self._out_stream is not None:
            self._out_stream.stop()
            self._out_stream.close()
            self._out_stream = None
        self._prev_tail = np.zeros(0, dtype=np.float32)

    def set_param(self, name, value):
        if name == "pitch":
            self.processor.set_pitch(int(value))
        elif name == "index_rate":
            self.processor.set_index_rate(float(value) / 100.0)
        elif name == "vad_threshold":
            self._vad_threshold = float(value) / 100.0 * 0.1
        elif name == "vad_silence":
            self._vad_silence_ms = int(value)

    def set_monitor(self, enabled):
        self._monitor_enabled = bool(enabled)

    # ── Stream callbacks (PortAudio C thread, must be fast) ──

    def _input_callback(self, indata, _frames, _time_info, status):
        if not self._running:
            raise sd.CallbackStop()
        try:
            self._in_queue.put_nowait(indata[:, 0].copy())
        except queue.Full:
            pass  # drop block if processor can't keep up

    def _output_callback(self, outdata, _frames, _time_info, status):
        if not self._running:
            raise sd.CallbackStop()
        try:
            block = self._out_queue.get_nowait()
            n = min(len(block), len(outdata))
            outdata[:n, 0] = block[:n]
            if n < len(outdata):
                outdata[n:, 0] = 0.0
        except queue.Empty:
            outdata[:, 0] = 0.0

    # ── Processing loop (background thread) ──────────────

    def _process_loop(self):
        import torch
        if not self._use_gpu:
            # Prevent PyTorch OpenMP thread pool from conflicting with
            # PortAudio WASAPI callback threads on Windows.
            torch.set_num_threads(1)
            torch.set_num_interop_threads(1)

        while self._running:
            try:
                raw = self._in_queue.get(timeout=0.1)
            except queue.Empty:
                continue

            t0 = time.perf_counter()
            rms = float(np.sqrt(np.mean(raw ** 2)))
            self._last_rms = rms

            # VAD gating
            if rms < self._vad_threshold:
                self._silence_counter += len(raw)
                block_s = self.block_size / self.sample_rate
                silence_limit = int(self._vad_silence_ms / 1000 / block_s)
                if self._silence_counter > silence_limit:
                    self._vad_active = False
                    if self._monitor_enabled:
                        try:
                            self._out_queue.put_nowait(
                                np.zeros(self.block_size, dtype=np.float32))
                        except queue.Full:
                            pass
                    continue
            else:
                self._silence_counter = 0
                self._vad_active = True

            try:
                # Resample input: device SR → 16000
                x16 = self._resample_to(raw, self.sample_rate, 16000, "_resample_in")

                # Process through RVC pipeline
                proc_block = self.processor.process_block(
                    x16,
                    pitch_shift=getattr(self.processor, "_pitch_shift", 0),
                    index_rate=getattr(self.processor, "_index_rate", 0.5),
                )

                # Resample output: tgt_sr → device SR
                converted = self._resample_to(
                    proc_block, self.tgt_sr, self.sample_rate, "_resample_out")

                # SOLA crossfade
                output = self._sola_crossfade(converted)

                if self._monitor_enabled:
                    try:
                        self._out_queue.put_nowait(output)
                    except queue.Full:
                        self._out_queue.get_nowait()  # drop oldest
                        self._out_queue.put_nowait(output)
            except Exception:
                pass

            self._last_latency_ms = (time.perf_counter() - t0) * 1000

    # ── Internals ───────────────────────────────────────

    def _resample_to(self, audio, src_sr, dst_sr, attr_name):
        if src_sr == dst_sr:
            return audio

        import torch
        from torchaudio.transforms import Resample

        resampler = getattr(self, attr_name, None)
        if resampler is None or getattr(self, f"{attr_name}_sr", None) != (src_sr, dst_sr):
            resampler = Resample(
                orig_freq=src_sr, new_freq=dst_sr, dtype=torch.float32
            )
            setattr(self, attr_name, resampler)
            setattr(self, f"{attr_name}_sr", (src_sr, dst_sr))

        t = torch.from_numpy(audio).float().unsqueeze(0)
        return resampler(t).squeeze(0).numpy().astype(np.float32)

    def _sola_crossfade(self, block):
        cross = min(self._crossover_size, len(self._prev_tail), len(block))
        if cross <= 0:
            self._prev_tail = block.copy()
            return block.copy()

        fade_in = np.sin(np.linspace(0, np.pi / 2, cross)) ** 2
        fade_out = np.cos(np.linspace(0, np.pi / 2, cross)) ** 2

        output = np.concatenate([
            self._prev_tail[:-cross] if len(self._prev_tail) >= cross else np.zeros(0, dtype=np.float32),
            self._prev_tail[-cross:] * fade_out + block[:cross] * fade_in,
            block[cross:],
        ])

        self._prev_tail = block.copy()
        return output
