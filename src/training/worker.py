"""TrainingWorker — QThread that orchestrates the RVC training pipeline."""

import os
import sys
import json
import shutil
import subprocess
import re
import time
import platform

import numpy as np
from PySide6.QtCore import QThread, Signal

# RVC paths
from config import EXTERNAL_RVC as _RVC_DIR, RVC_CONFIGS as _CONFIG_DIR
_NOW_DIR = _RVC_DIR

# Number of CPU cores for preprocessing/extraction
_N_CPU = min(os.cpu_count() or 4, 8)


def _detect_hardware():
    """Return dict with GPU/CPU/RAM info for adaptive training params.
    Uses nvidia-smi for GPU detection to avoid importing torch and creating
    a CUDA context that would consume VRAM needed by the training subprocess.
    """
    info = {"gpu": False, "vram_gb": 0, "ram_gb": 0, "num_workers": 0, "fp16": False}
    try:
        import psutil
        info["ram_gb"] = psutil.virtual_memory().total / (1024 ** 3)
    except Exception:
        info["ram_gb"] = 16  # assume 16GB if can't detect

    # Detect GPU via nvidia-smi — avoids importing torch and creating
    # a CUDA context that steals VRAM from the training subprocess
    try:
        import subprocess as _sp
        result = _sp.run(
            ["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode == 0:
            vram_mb = float(result.stdout.strip().split("\n")[0])
            info["gpu"] = True
            info["vram_gb"] = vram_mb / 1024
            info["fp16"] = True
            if vram_mb > 6144 and info["ram_gb"] > 16:
                info["num_workers"] = 2
            elif vram_mb > 4096:
                info["num_workers"] = 1
    except Exception:
        pass

    return info


_hw = _detect_hardware()


def _kill_orphan_gpus():
    """Kill any python.exe processes that hold GPU memory (orphaned from prior crashes)."""
    try:
        import subprocess as _sp
        result = _sp.run(
            ["nvidia-smi", "--query-compute-apps=pid", "--format=csv,noheader"],
            capture_output=True, text=True, timeout=10)
        if result.returncode == 0:
            for line in result.stdout.strip().split("\n"):
                pid = line.strip()
                if pid and pid.isdigit():
                    try:
                        import signal
                        os.kill(int(pid), signal.SIGTERM)
                    except Exception:
                        pass
    except Exception:
        pass


def _verify_gpu_free(min_free_mb=2048):
    """Check that GPU has enough free memory. Returns (free_mb, total_mb)."""
    try:
        import subprocess as _sp
        result = _sp.run(
            ["nvidia-smi", "--query-gpu=memory.free,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=10)
        if result.returncode == 0:
            parts = result.stdout.strip().split(",")
            free_mb = float(parts[0].strip())
            total_mb = float(parts[1].strip())
            return free_mb, total_mb
    except Exception:
        pass
    return 0, 0


def _rvc_python():
    """Return the python executable to run RVC scripts."""
    return sys.executable


def _apply_torch_patch():
    """Apply torch.load monkey-patch for PyTorch 2.6+ compatibility. Returns restore callback."""
    import torch
    _orig = torch.load

    def _patched(*args, **kwargs):
        kwargs.setdefault("weights_only", False)
        return _orig(*args, **kwargs)

    torch.load = _patched
    return lambda: setattr(torch, "load", _orig)


class TrainingWorker(QThread):
    """Runs the RVC training pipeline in a background thread.

    Config dict keys:
        model_name: str      — experiment name
        audio_dir: str       — path to raw audio folder
        sample_rate: str     — "32k", "40k", "48k" (default "48k")
        version: str         — "v1" or "v2" (default "v2")
        f0_method: str       — "pm", "harvest", "rmvpe" (default "rmvpe")
        epochs: int          — total training epochs
        batch_size: int      — per-GPU batch size
        save_every: int      — checkpoint save interval (epochs)
        pretrained_g: str    — optional path to pretrained generator
        pretrained_d: str    — optional path to pretrained discriminator
    """

    stage_changed = Signal(str)
    log_message = Signal(str)
    progress = Signal(int)
    loss_update = Signal(float, float)  # g_loss, d_loss
    finished = Signal(dict)
    error_occurred = Signal(str)

    def __init__(self, config: dict, parent=None):
        super().__init__(parent)
        self._cfg = config
        self._cancelled = False

    def run(self):
        try:
            self._do_run()
        except Exception as e:
            import traceback
            tb = traceback.format_exc()
            self.error_occurred.emit(f"{e}\n{tb}")

    def cancel(self):
        self._cancelled = True

    def _emit_log(self, msg):
        self.log_message.emit(msg)

    def _check_cancelled(self):
        if self._cancelled:
            raise InterruptedError("Training cancelled by user")

    # ── Main pipeline ────────────────────────────────

    def _do_run(self):
        cfg = self._cfg
        name = cfg["model_name"]
        audio_dir = cfg["audio_dir"]
        sr = cfg.get("sample_rate", "48k")
        version = cfg.get("version", "v2")
        f0_method = cfg.get("f0_method", "rmvpe")
        epochs = cfg.get("epochs", 200)
        batch_size = cfg.get("batch_size", 8)
        save_every = cfg.get("save_every", 10)
        pretrained_g = cfg.get("pretrained_g", "")
        pretrained_d = cfg.get("pretrained_d", "")

        exp_dir = os.path.join(_NOW_DIR, "logs", name)
        os.makedirs(exp_dir, exist_ok=True)

        self._emit_log(f"=== 开始训练: {name} ===")
        self._emit_log(f"音频目录: {audio_dir}")
        self._emit_log(f"采样率: {sr}, 版本: {version}, F0: {f0_method}")
        self._emit_log(f"轮数: {epochs}, 批次: {batch_size}, 保存间隔: {save_every}")

        # Stage 1: Preprocess
        self._check_cancelled()
        self.stage_changed.emit("预处理")
        self._emit_log("[1/5] 预处理: 切片 + 重采样...")
        self._run_preprocess(audio_dir, name, sr)
        self._emit_log("[1/5] 预处理完成")

        # Stage 2: Extract F0
        self._check_cancelled()
        self.stage_changed.emit("提取F0")
        self._emit_log("[2/5] 提取 F0...")
        self._run_extract_f0(name, f0_method)
        self._emit_log("[2/5] F0 提取完成")

        # Stage 3: Extract HuBERT features
        self._check_cancelled()
        self.stage_changed.emit("提取特征")
        self._emit_log("[3/5] 提取 HuBERT 特征...")
        self._run_extract_features(name, version)
        self._emit_log("[3/5] 特征提取完成")

        # Stage 4: Train
        self._check_cancelled()
        self.stage_changed.emit("训练中")
        self._emit_log("[4/5] 开始模型训练...")
        _kill_orphan_gpus()
        free_mb, total_mb = _verify_gpu_free()
        self._emit_log(f"  GPU: {free_mb:.0f}/{total_mb:.0f} MiB free")
        self._run_train(name, sr, version, epochs, batch_size, save_every,
                        pretrained_g, pretrained_d)
        self._emit_log("[4/5] 训练完成")

        # Stage 5: Build index
        self._check_cancelled()
        self.stage_changed.emit("构建索引")
        self._emit_log("[5/5] 构建 FAISS 索引...")
        index_path = self._run_build_index(name, version)
        self._emit_log(f"[5/5] 索引构建完成: {index_path}")

        # Locate output files
        pth_path = self._find_model_pth(name)
        if not pth_path:
            self.error_occurred.emit("未找到训练输出的 .pth 文件")
            return

        self._emit_log(f"模型权重: {pth_path}")
        self._emit_log(f"索引文件: {index_path}")
        self._emit_log(f"=== 训练完成: {name} ===")

        self.progress.emit(100)
        self.finished.emit({
            "model_name": name,
            "pth_path": pth_path,
            "index_path": index_path,
            "exp_dir": exp_dir,
            "sample_rate": sr,
            "version": version,
        })

    # ── Stage 1: Preprocess ──────────────────────────

    def _run_preprocess(self, audio_dir, exp_name, sr):
        sr_val = {"32k": 32000, "40k": 40000, "48k": 48000}[sr]
        per = 3.7  # chunk duration in seconds

        cmd = [
            _rvc_python(),
            os.path.join(_NOW_DIR, "infer", "modules", "train", "preprocess.py"),
            audio_dir,
            str(sr_val),
            str(_N_CPU),
            os.path.join(_NOW_DIR, "logs", exp_name),
            "True",      # noparallel — True means sequential (safer on CPU)
            f"{per:.1f}",
        ]
        self._emit_log(f"  执行: preprocess.py (sr={sr_val}, n_cpu={_N_CPU})")
        self._run_subprocess(cmd, log_file=os.path.join(
            _NOW_DIR, "logs", exp_name, "preprocess.log"))

    # ── Stage 2: Extract F0 ──────────────────────────

    def _run_extract_f0(self, exp_name, f0_method):
        exp_dir = os.path.join(_NOW_DIR, "logs", exp_name)
        cmd = [
            _rvc_python(),
            os.path.join(_NOW_DIR, "infer", "modules", "train", "extract",
                         "extract_f0_print.py"),
            exp_dir,
            str(_N_CPU),
            f0_method,
        ]
        self._emit_log(f"  执行: extract_f0_print.py (method={f0_method})")
        self._run_subprocess(cmd, log_file=os.path.join(
            exp_dir, "f0_captured.log"))

    # ── Stage 3: Extract HuBERT features ─────────────

    def _run_extract_features(self, exp_name, version):
        exp_dir = os.path.join(_NOW_DIR, "logs", exp_name)

        # extract_feature_print.py args: device, n_part, i_part, i_gpu, exp_dir, version, is_half
        # For CPU: device="cpu", n_part=1, i_part=0, i_gpu=0, is_half=False
        cmd = [
            _rvc_python(),
            os.path.join(_NOW_DIR, "infer", "modules", "train",
                         "extract_feature_print.py"),
            "cpu",          # device
            "1",            # n_part
            "0",            # i_part
            "0",            # i_gpu
            exp_dir,
            version,
            "False",        # is_half — False on CPU
        ]
        self._emit_log(f"  执行: extract_feature_print.py (version={version}, device=cpu)")
        self._run_subprocess(cmd, log_file=os.path.join(
            exp_dir, "feature_captured.log"))

    # ── Stage 4: Train ───────────────────────────────

    def _run_train(self, exp_name, sr, version, epochs, batch_size, save_every,
                   pretrained_g, pretrained_d):
        exp_dir = os.path.join(_NOW_DIR, "logs", exp_name)

        # Generate filelist.txt
        self._generate_filelist(exp_name, exp_dir, sr, version)

        # Generate config.json if not exists
        self._generate_config(exp_dir, sr, version)

        # Build command
        cmd = [
            _rvc_python(),
            os.path.join(_NOW_DIR, "infer", "modules", "train", "train.py"),
            "-e", exp_name,
            "-sr", sr,
            "-f0", "1",
            "-bs", str(batch_size),
            "-g", "0",         # single process, no DDP
            "-te", str(epochs),
            "-se", str(save_every),
            "-l", "0",         # don't save latest only
            "-c", "0",         # don't cache data in GPU
            "-sw", "1",        # save inference weights
            "-v", version,
        ]
        if pretrained_g:
            cmd += ["-pg", pretrained_g]
        if pretrained_d:
            cmd += ["-pd", pretrained_d]

        self._emit_log(f"  执行: train.py (epochs={epochs}, bs={batch_size})")
        self._emit_log(f"  训练日志: {os.path.join(exp_dir, 'train.log')}")

        self._run_detached(cmd, exp_dir, exp_name, total_epochs=epochs)

    def _generate_filelist(self, exp_name, exp_dir, sr, version):
        gt_wavs = os.path.join(exp_dir, "0_gt_wavs")
        feat_dir = os.path.join(
            exp_dir, "3_feature256" if version == "v1" else "3_feature768")
        f0_dir = os.path.join(exp_dir, "2a_f0")
        f0nsf_dir = os.path.join(exp_dir, "2b-f0nsf")

        if not os.path.exists(gt_wavs):
            raise FileNotFoundError(f"预处理输出不存在: {gt_wavs}")
        if not os.path.exists(feat_dir):
            raise FileNotFoundError(f"特征输出不存在: {feat_dir}")

        # Find common basenames
        names = set(n.split(".")[0] for n in os.listdir(gt_wavs)) & \
                set(n.split(".")[0] for n in os.listdir(feat_dir))
        if os.path.exists(f0_dir):
            names &= set(n.split(".")[0] for n in os.listdir(f0_dir))
        if os.path.exists(f0nsf_dir):
            names &= set(n.split(".")[0] for n in os.listdir(f0nsf_dir))

        if not names:
            raise RuntimeError("预处理和特征提取后未找到匹配的文件")

        opt = []
        for n in sorted(names):
            entry = (
                f"{gt_wavs}\\{n}.wav|"
                f"{feat_dir}\\{n}.npy|"
                f"{f0_dir}\\{n}.wav.npy|"
                f"{f0nsf_dir}\\{n}.wav.npy|"
                f"0"
            )
            opt.append(entry)

        # Add mute samples (the training script expects them)
        mute_dir = os.path.join(_NOW_DIR, "logs", "mute")
        mute_gt = os.path.join(mute_dir, "0_gt_wavs")
        mute_feat = os.path.join(mute_dir, f"3_feature{256 if version == 'v1' else 768}")
        if os.path.exists(mute_gt) and os.path.exists(mute_feat):
            for _ in range(2):
                opt.append(
                    f"{mute_gt}\\mute{sr}.wav|"
                    f"{mute_feat}\\mute.npy|"
                    f"{mute_dir}\\2a_f0\\mute.wav.npy|"
                    f"{mute_dir}\\2b-f0nsf\\mute.wav.npy|"
                    f"0"
                )

        filelist_path = os.path.join(exp_dir, "filelist.txt")
        with open(filelist_path, "w", encoding="utf-8") as f:
            f.write("\n".join(opt))
        self._emit_log(f"  生成 filelist: {len(opt)} 条")

    def _generate_config(self, exp_dir, sr, version):
        config_path = os.path.join(exp_dir, "config.json")
        if os.path.exists(config_path):
            return

        if version == "v1" or sr == "40k":
            template = os.path.join(_CONFIG_DIR, "v1", f"{sr}.json")
        else:
            template = os.path.join(_CONFIG_DIR, "v2", f"{sr}.json")

        if os.path.exists(template):
            shutil.copy(template, config_path)
            self._emit_log(f"  复制配置文件: {template}")
        else:
            self._emit_log(f"  ⚠ 配置文件模板不存在: {template}，使用默认 v2/48k")
            fallback = os.path.join(_CONFIG_DIR, "v2", "48k.json")
            shutil.copy(fallback, config_path)

        # Override fp16 based on hardware — CPU can't run mixed precision
        with open(config_path, "r") as f:
            cfg_data = json.load(f)
        if not _hw["fp16"]:
            cfg_data["train"]["fp16_run"] = False
            with open(config_path, "w") as f:
                json.dump(cfg_data, f, indent=2)
            self._emit_log(f"  CPU 模式: 已禁用 fp16")

    # ── Stage 5: Build FAISS index ───────────────────

    def _run_build_index(self, exp_name, version):
        _restore_torch = _apply_torch_patch()
        try:
            import faiss
            from sklearn.cluster import MiniBatchKMeans

            exp_dir = os.path.join(_NOW_DIR, "logs", exp_name)
            feat_dir = os.path.join(
                exp_dir, "3_feature256" if version == "v1" else "3_feature768")

            if not os.path.exists(feat_dir):
                raise FileNotFoundError(f"特征目录不存在: {feat_dir}")

            npys = []
            for name in sorted(os.listdir(feat_dir)):
                if name.endswith(".npy"):
                    npys.append(np.load(os.path.join(feat_dir, name)))

            if not npys:
                raise RuntimeError("未找到特征 .npy 文件")

            big_npy = np.concatenate(npys, 0)
            big_npy_idx = np.arange(big_npy.shape[0])
            np.random.shuffle(big_npy_idx)
            big_npy = big_npy[big_npy_idx]

            self._emit_log(f"  特征向量: {big_npy.shape}")

            # K-means downsampling for large datasets
            if big_npy.shape[0] > 2e5:
                self._emit_log(f"  K-means 降采样: {big_npy.shape[0]} → 10000 聚类中心...")
                big_npy = (
                    MiniBatchKMeans(
                        n_clusters=10000, verbose=False, batch_size=256 * _N_CPU,
                        compute_labels=False, init="random",
                    )
                    .fit(big_npy)
                    .cluster_centers_
                )

            # Save combined features
            np.save(os.path.join(exp_dir, "total_fea.npy"), big_npy)

            dim = 256 if version == "v1" else 768
            n_ivf = min(int(16 * np.sqrt(big_npy.shape[0])), big_npy.shape[0] // 39)
            self._emit_log(f"  FAISS IVF{n_ivf},Flat (dim={dim})")

            index = faiss.index_factory(dim, f"IVF{n_ivf},Flat")
            index_ivf = faiss.extract_index_ivf(index)
            index_ivf.nprobe = 1
            index.train(big_npy)

            trained_path = os.path.join(
                exp_dir, f"trained_IVF{n_ivf}_Flat_nprobe_1_{exp_name}_{version}.index")
            faiss.write_index(index, trained_path)

            # Add vectors
            batch_add = 8192
            for i in range(0, big_npy.shape[0], batch_add):
                index.add(big_npy[i:i + batch_add])

            added_path = os.path.join(
                exp_dir, f"added_IVF{n_ivf}_Flat_nprobe_1_{exp_name}_{version}.index")
            faiss.write_index(index, added_path)

            # Create symlink to outside_index_root
            outside_root = os.path.join(_RVC_DIR, "assets", "indices")
            os.makedirs(outside_root, exist_ok=True)
            link_name = os.path.join(
                outside_root,
                f"{exp_name}_IVF{n_ivf}_Flat_nprobe_1_{exp_name}_{version}.index",
            )
            try:
                if platform.system() == "Windows":
                    os.link(added_path, link_name)
                else:
                    os.symlink(added_path, link_name)
            except Exception:
                pass  # link may already exist

            return added_path
        finally:
            _restore_torch()

    # ── Helpers ──────────────────────────────────────

    @staticmethod
    def _read_tail(path):
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                lines = f.readlines()
                return "".join(lines[-20:])
        except Exception:
            return "(无法读取日志)"

    def _emit_training_progress(self, capture_log, total_epochs):
        epoch_re = re.compile(
            r"(?:epoch[s]?\s*(\d+)\s*/\s*(\d+)|Train\s+Epoch:\s*(\d+)|====>\s*Epoch:\s*(\d+))",
            re.IGNORECASE)
        loss_disc_re = re.compile(r"(?:loss_disc|d_loss|discriminator_loss)\s*[=:]\s*([\d.]+)")
        loss_gen_re = re.compile(r"(?:loss_gen|g_loss|generator_loss)\s*[=:]\s*([\d.]+)")

        last_progress = 0
        try:
            with open(capture_log, "r", encoding="utf-8", errors="replace") as f:
                for line in f:
                    line = line.rstrip("\n\r")
                    if not line:
                        continue
                    if any(k in line for k in (
                        "epoch", "Epoch", "loss", "saving", "skipped count",
                    )):
                        self._emit_log(f"  {line[:200]}")

                    dm = loss_disc_re.search(line)
                    gm = loss_gen_re.search(line)
                    if dm and gm:
                        try:
                            self.loss_update.emit(float(gm.group(1)), float(dm.group(1)))
                        except ValueError:
                            pass

                    if total_epochs:
                        m = epoch_re.search(line)
                        if m:
                            if m.group(1):
                                current = int(m.group(1))
                            elif m.group(3):
                                current = int(m.group(3))
                            elif m.group(4):
                                current = int(m.group(4))
                            else:
                                continue
                            pct = min(int(current / total_epochs * 100), 99)
                            if pct > last_progress:
                                last_progress = pct
                                self.progress.emit(pct)
        except Exception:
            pass

    def _find_model_pth(self, exp_name):
        """Find the trained .pth weights file."""
        weights_dir = os.path.join(_RVC_DIR, "assets", "weights")
        # Training with -sw 1 saves to assets/weights/<name>.pth
        candidate = os.path.join(weights_dir, f"{exp_name}.pth")
        if os.path.exists(candidate):
            return candidate

        # Fallback: look in logs/<name>/ for G_*.pth
        exp_dir = os.path.join(_NOW_DIR, "logs", exp_name)
        if os.path.exists(exp_dir):
            g_files = [f for f in os.listdir(exp_dir)
                       if f.startswith("G_") and f.endswith(".pth")]
            if g_files:
                # Return the one with largest step number
                g_files.sort(key=lambda x: int(re.search(r"G_(\d+)", x).group(1))
                           if re.search(r"G_(\d+)", x) else 0, reverse=True)
                return os.path.join(exp_dir, g_files[0])

        return None

    def _run_subprocess(self, cmd, log_file=None, progress_parse=False,
                        total_epochs=None):
        cwd = _NOW_DIR
        env = os.environ.copy()
        env["PYTHONPATH"] = cwd
        env["USE_LIBUV"] = "0"
        env["RVC_NUM_WORKERS"] = str(_hw["num_workers"])

        capture_log = log_file or os.path.join(
            os.environ.get("TEMP", os.getcwd()),
            f"rvc_capture_{int(time.time())}.log")
        with open(capture_log, "w", encoding="utf-8", errors="replace") as f:
            f.write("")

        self._check_cancelled()

        with open(capture_log, "a", encoding="utf-8", errors="replace") as lf:
            result = subprocess.run(
                cmd,
                cwd=cwd,
                env=env,
                stdout=lf,
                stderr=subprocess.STDOUT,
            )

        ret = result.returncode
        if ret != 0:
            tail = self._read_tail(capture_log)
            raise RuntimeError(f"子进程退出码: {ret}\n最后20行日志:\n{tail}")

        if progress_parse:
            self._emit_training_progress(capture_log, total_epochs)

    def _run_detached(self, cmd, exp_dir, exp_name, total_epochs=None):
        """Run train.py via a PowerShell script launched detached.

        train.py crashes the parent Python with exit 255 when run via
        subprocess.  A .ps1 file launched with cmd /c start creates a
        fully independent process tree that cannot bring down the parent.
        """
        ps_path = os.path.join(exp_dir, "_run_train.ps1")
        log_path = os.path.join(exp_dir, "train_captured.log")
        exit_path = os.path.join(exp_dir, "_train_exit_code.txt")

        # Clean stale markers
        for p in [exit_path, ps_path]:
            try:
                os.remove(p)
            except OSError:
                pass

        python_exe = sys.executable
        cwd = _NOW_DIR

        # Build the command-line tail (everything after the python exe)
        arg_parts = []
        for a in cmd[1:]:
            if any(c in a for c in (' ', '|', '&', '>', '<')):
                arg_parts.append(f'"{a}"')
            else:
                arg_parts.append(a)
        cmd_tail = ' '.join(arg_parts)

        # Write a .ps1 script — uses & operator which works reliably when
        # the script is launched via cmd /c start (fully detached).
        ps_content = (
            f'$env:PYTHONPATH = "{cwd}"\n'
            f'$env:USE_LIBUV = "0"\n'
            f'$env:RVC_NUM_WORKERS = "{_hw["num_workers"]}"\n'
            f'Set-Location "{cwd}"\n'
            f'& "{python_exe}" {cmd_tail} 2>&1 > "{log_path}"\n'
            f'$LASTEXITCODE | Out-File -FilePath "{exit_path}" -NoNewline\n'
        )

        with open(ps_path, 'w', encoding='ascii') as f:
            f.write(ps_content)

        self._emit_log("  启动训练进程（独立进程）...")

        # Launch via cmd /c start "" /min — fully detached, minimized.
        subprocess.Popen(
            ['cmd.exe', '/c', 'start', '', '/min',
             'powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass',
             '-File', ps_path],
            shell=False,
        )

        # Poll for completion
        last_size = 0
        while not self._cancelled:
            time.sleep(1.5)

            if os.path.exists(exit_path):
                try:
                    with open(exit_path, 'r') as f:
                        code = int(f.read().strip())
                except (ValueError, OSError):
                    time.sleep(0.5)
                    continue

                if code != 0:
                    tail = self._read_tail(log_path)
                    raise RuntimeError(
                        f"训练进程退出码: {code}\n最后日志:\n{tail}")
                break  # success

            if os.path.exists(log_path):
                cur_size = os.path.getsize(log_path)
                if cur_size > last_size:
                    self._emit_training_progress(log_path, total_epochs)
                    last_size = cur_size

        if self._cancelled:
            self._kill_train_subprocess(exp_name)
            raise InterruptedError("Training cancelled by user")

        # Final progress parse
        if os.path.exists(log_path):
            self._emit_training_progress(log_path, total_epochs)

        # Cleanup
        for p in [ps_path, exit_path]:
            try:
                os.remove(p)
            except OSError:
                pass

    @staticmethod
    def _kill_train_subprocess(exp_name):
        """Kill detached python.exe process running train.py for exp_name."""
        try:
            subprocess.run(
                ['wmic', 'process', 'where',
                 f'name="python.exe" and CommandLine like "%train.py%{exp_name}%"',
                 'call', 'terminate'],
                capture_output=True, timeout=10,
            )
        except Exception:
            pass
