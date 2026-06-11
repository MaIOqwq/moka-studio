"""Per-block RVC inference for realtime voice conversion.

Based on the original RVC realtime infer (rtrvc.py) pattern,
simplified for CPU-only single-process use.
"""
import os
import sys
import numpy as np
import torch
import torch.nn.functional as F
import faiss

# Fix PyTorch 2.6+ weights_only default incompatible with fairseq checkpoints
_orig_load = torch.load


def _patched_load(*args, **kwargs):
    kwargs.setdefault("weights_only", False)
    return _orig_load(*args, **kwargs)

# RVC libs on path
from config import EXTERNAL_RVC as _RVC_DIR
if _RVC_DIR not in sys.path:
    sys.path.insert(0, _RVC_DIR)
_orig_cwd = os.getcwd()
os.chdir(_RVC_DIR)
try:
    from infer.lib.jit.get_synthesizer import get_synthesizer
finally:
    os.chdir(_orig_cwd)


class RVCBlockProcessor:
    """Loads RVC model once, processes audio blocks. PortAudio-safe (no Qt)."""

    def __init__(self, pth_path, index_path=None, f0_method="fcpe", device=None):
        if device is None:
            device = "cuda" if torch.cuda.is_available() else "cpu"
        self.device = torch.device(device)
        self._is_gpu = (self.device.type == "cuda")
        self.f0_method = f0_method
        self.sample_rate = 16000
        self.window = 160
        self.tgt_sr = None
        self.version = "v1"
        self.use_f0 = True
        self.dtype = torch.float32

        # Patch torch.load for fairseq compatibility (PyTorch 2.6+),
        # then restore so other code isn't affected.
        torch.load = _patched_load
        try:
            # --- Load RVC synthesizer ---
            cpt = torch.load(pth_path, map_location="cpu")
            self.net_g, cpt = get_synthesizer(pth_path, self.device)
            self.tgt_sr = cpt["config"][-1]
            self.use_f0 = cpt.get("f0", 1)
            self.version = cpt.get("version", "v1")
            self.net_g = self.net_g.to(self.dtype)
            self.net_g.eval()

            # --- Load HuBERT ---
            import fairseq
            hubert_path = os.path.join(_RVC_DIR, "assets", "hubert", "hubert_base.pt")
            models, _cfg, _task = fairseq.checkpoint_utils.load_model_ensemble_and_task(
                [hubert_path], suffix=""
            )
            self.hubert = models[0].to(self.device).float()
            self.hubert.eval()
        finally:
            torch.load = _orig_load

        # --- Load FAISS index ---
        self.index = None
        self.big_npy = None
        if index_path and os.path.exists(index_path):
            try:
                self.index = faiss.read_index(index_path)
                self.big_npy = self.index.reconstruct_n(0, self.index.ntotal)
            except Exception as e:
                import logging
                logging.getLogger("moka.realtime").warning(
                    "FAISS index load failed for %s: %s", index_path, e)

        # --- Load FCPE F0 extractor ---
        self.f0_model = None
        try:
            from torchfcpe import spawn_bundled_infer_model
            self.f0_model = spawn_bundled_infer_model(self.device)
        except ModuleNotFoundError:
            raise ModuleNotFoundError(
                "缺少 torchfcpe 依赖。请运行: pip install torchfcpe")
        except Exception as e:
            raise RuntimeError(f"FCPE 音高检测模型加载失败: {e}")

        # --- Pitch cache ---
        self.cache_pitch = torch.zeros(1024, device=self.device, dtype=torch.long)
        self.cache_pitchf = torch.zeros(1024, device=self.device, dtype=torch.float32)

        # --- Resample kernels ---
        self.resample_kernel = {}

        self._warmup()

    def _warmup(self):
        dummy = torch.randn(self.sample_rate, dtype=torch.float32)
        try:
            self.process_block(dummy.numpy().astype(np.float32), 0)
        except Exception:
            pass

    def set_pitch(self, semitones):
        self._pitch_shift = int(semitones)

    def set_index_rate(self, rate):
        self._index_rate = float(rate)

    def set_param(self, name, value):
        if name == "pitch":
            self.set_pitch(value)
        elif name == "index_rate":
            self.set_index_rate(value)

    # ── F0 extraction ──────────────────────────────────

    def _get_f0(self, x, f0_up_key=0):
        audio_np = x.cpu().numpy().astype(np.float32)
        f0 = self.f0_model.infer(
            torch.from_numpy(audio_np).to(self.device).unsqueeze(0),
            sr=self.sample_rate,
            decoder_mode="local_argmax",
            threshold=0.006,
        )
        f0 = f0.squeeze().float()
        f0 *= pow(2, f0_up_key / 12)

        f0_mel = 1127.0 * torch.log(1.0 + f0 / 700.0)
        f0_mel = torch.clip((f0_mel - 50.0) * 254 / (1100.0 - 50.0) + 1, 1, 255)
        f0_coarse = torch.round(f0_mel).long()
        return f0_coarse, f0

    # ── FAISS speaker embedding ────────────────────────

    def _retrieve_speaker_embeddings(self, skip_head, feats, index_rate):
        skip_offset = max(0, skip_head // 2)
        npy = feats[0][skip_offset:].cpu().numpy().astype(np.float32)
        if npy.shape[0] == 0:
            return feats
        score, ix = self.index.search(npy, k=8)
        if (ix < 0).any():
            return feats
        weight = np.square(1.0 / (score + 1e-8))
        weight /= weight.sum(axis=1, keepdims=True)
        npy = np.sum(self.big_npy[ix] * np.expand_dims(weight, axis=2), axis=1)
        feats[0][skip_offset:] = (
            torch.from_numpy(npy).to(self.device).float() * index_rate
            + (1 - index_rate) * feats[0][skip_offset:]
        )
        return feats

    # ── Main per-block conversion ──────────────────────

    def process_block(self, audio, pitch_shift=0, index_rate=0.5, protect=0.25):
        block_frame_16k = len(audio)
        p_len = block_frame_16k // self.window
        skip_head = max(1, p_len // 2)

        x = torch.from_numpy(audio).to(self.device).float()

        with torch.no_grad():
            # 1. HuBERT features
            feats = x.view(1, -1)
            padding_mask = torch.BoolTensor(feats.shape).to(self.device).fill_(False)
            inputs = {
                "source": feats,
                "padding_mask": padding_mask,
                "output_layer": 9 if self.version == "v1" else 12,
            }
            logits = self.hubert.extract_features(**inputs)
            feats = (
                self.hubert.final_proj(logits[0]) if self.version == "v1" else logits[0]
            )
            feats = torch.cat((feats, feats[:, -1:, :]), 1)

            # 2. FAISS speaker embedding
            if self.index is not None and index_rate > 0:
                try:
                    feats = self._retrieve_speaker_embeddings(skip_head, feats, index_rate)
                except Exception:
                    pass

            # 3. F0 extraction (on trailing window)
            if self.use_f0:
                f0_extractor_frame = block_frame_16k + 800
                f0_extractor_frame = min(f0_extractor_frame, block_frame_16k)

                pitch, pitchf = self._get_f0(x[-f0_extractor_frame:], pitch_shift)

                shift = block_frame_16k // self.window
                self.cache_pitch[:-shift] = self.cache_pitch[shift:].clone()
                self.cache_pitchf[:-shift] = self.cache_pitchf[shift:].clone()

                interior_coarse = pitch[3:-1] if pitch.shape[0] > 4 else pitch
                interior_f = pitchf[3:-1] if pitchf.shape[0] > 4 else pitchf
                self.cache_pitch[-interior_coarse.shape[0]:] = interior_coarse
                self.cache_pitchf[-interior_f.shape[0]:] = interior_f

                cache_pitch = self.cache_pitch[None, -p_len:]
                cache_pitchf = self.cache_pitchf[None, -p_len:]
            else:
                cache_pitch = None
                cache_pitchf = None

            # 4. Feature upsampling
            feats = F.interpolate(feats.permute(0, 2, 1), scale_factor=2).permute(0, 2, 1)
            feats = feats[:, :p_len, :]

            # 5. Synthesizer forward
            p_len_t = torch.tensor([p_len], device=self.device, dtype=torch.int64)
            sid = torch.tensor([0], device=self.device, dtype=torch.int64)
            skip_t = torch.tensor([skip_head], device=self.device, dtype=torch.int64)
            ret_t = torch.tensor([p_len], device=self.device, dtype=torch.int64)
            ret2_t = torch.tensor([p_len], device=self.device, dtype=torch.int64)

            if self.use_f0:
                infered_audio, _, _ = self.net_g.infer(
                    feats, p_len_t, cache_pitch, cache_pitchf, sid,
                    skip_t, ret_t, ret2_t,
                )
            else:
                infered_audio, _, _ = self.net_g.infer(
                    feats, p_len_t, sid, skip_t, ret_t, ret2_t,
                )

            infered_audio = infered_audio.squeeze().float()

            # 6. Resample if formant shift changes output rate
            upp_res = self.tgt_sr // 100
            if upp_res not in self.resample_kernel:
                from torchaudio.transforms import Resample
                self.resample_kernel[upp_res] = Resample(
                    orig_freq=upp_res, new_freq=upp_res, dtype=torch.float32
                ).to(self.device)

        return infered_audio.cpu().numpy().astype(np.float32)
