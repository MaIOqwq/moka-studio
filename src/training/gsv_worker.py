"""GsvTrainingWorker — QThread for GPT-SoVITS two-stage training pipeline.

Stage 1: Data preprocessing (BERT → HuBERT → semantic tokens)
Stage 2: S1 GPT training (text → semantic tokens, AR model)
Stage 3: S2 SoVITS training (semantic tokens → audio, vocoder/GAN)
Stage 4: Package output model
"""

import os
import sys
import json
import shutil
import subprocess
import re
import time
import threading

from PySide6.QtCore import QThread, Signal

# ── GSV paths ───────────────────────────────────
from config import (
    GSV_GSV_DIR as _GSV_DIR,
    GSV_MODULE as _GSV_MODULE,
    PYTHON_RUNTIME as _GSV_PYTHON,
    MODELS_GSV as _GSV_MODELS_DIR,
    GSV_PRETRAINED as _PRETRAINED,
    GSV_S1_PRETRAINED as _S1_PRETRAINED,
    GSV_S2G_PRETRAINED as _S2G_PRETRAINED,
    GSV_S2D_PRETRAINED as _S2D_PRETRAINED,
    GSV_BERT_DIR as _BERT_DIR,
    GSV_CNHUBERT_DIR as _CNHUBERT_DIR,
    GSV_SV_PRETRAINED as _SV_PRETRAINED,
    GSV_S2_CONFIG_TEMPLATE as _S2_CONFIG_TEMPLATE,
    GSV_S1_CONFIG_TEMPLATE as _S1_CONFIG_TEMPLATE,
)

# Ensure we can import GSV modules
if _GSV_DIR not in sys.path:
    sys.path.insert(0, _GSV_DIR)
if _GSV_MODULE not in sys.path:
    sys.path.insert(0, _GSV_MODULE)


def _detect_gpu():
    """Detect GPU for GSV training. Returns (has_gpu, vram_mb)."""
    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=10,
        )
        if result.returncode == 0:
            vram_mb = float(result.stdout.strip().split("\n")[0])
            return True, vram_mb
    except Exception:
        pass
    return False, 0


def _verify_pretrained():
    """Check that all required pretrained models exist."""
    missing = []
    for path, name in [
        (_S1_PRETRAINED, "S1 GPT pretrained (s1v3.ckpt)"),
        (_S2G_PRETRAINED, "S2 Generator pretrained (s2Gv2ProPlus.pth)"),
        (_S2D_PRETRAINED, "S2 Discriminator pretrained (s2Dv2ProPlus.pth)"),
        (_BERT_DIR, "BERT model (chinese-roberta-wwm-ext-large)"),
        (_CNHUBERT_DIR, "CN-HuBERT model"),
    ]:
        if not os.path.exists(path):
            missing.append(name)
    return missing


class GsvTrainingWorker(QThread):
    """Runs the GSV training pipeline in a background thread.

    Config dict keys:
        model_name: str      — experiment name
        list_file: str       — path to .list file (audio_path|text or audio_path|text|lang)
        audio_dir: str       — directory containing audio files
        gpt_epochs: int      — S1 GPT training epochs (default 15)
        sovits_epochs: int   — S2 SoVITS training epochs (default 8)
        batch_size: int      — per-GPU batch size (default 1 for GSV)
        learning_rate: float — learning rate (default 0.0001)
    """

    stage_changed = Signal(str)
    log_message = Signal(str)
    progress = Signal(int)
    loss_update = Signal(float, float)  # s1_loss, s2_loss (or g_loss, d_loss)
    finished = Signal(dict)
    error_occurred = Signal(str)

    def __init__(self, config: dict, parent=None):
        super().__init__(parent)
        self._cfg = config
        self._cancelled = False
        self._gsv_python = _GSV_PYTHON if os.path.exists(_GSV_PYTHON) else sys.executable

    def run(self):
        try:
            self._do_run()
        except InterruptedError:
            self._emit_log("训练已取消")
        except Exception as e:
            import traceback
            tb = traceback.format_exc()
            self.error_occurred.emit(f"{e}\n{tb}")

    def cancel(self):
        self._cancelled = True

    def _emit_log(self, msg):
        self.log_message.emit(str(msg))

    def _check_cancelled(self):
        if self._cancelled:
            raise InterruptedError("Training cancelled by user")

    # ── Main pipeline ────────────────────────────────

    def _do_run(self):
        cfg = self._cfg
        name = cfg["model_name"]
        list_file = cfg["list_file"]
        audio_dir = cfg.get("audio_dir", os.path.dirname(list_file))
        gpt_epochs = int(cfg.get("gpt_epochs", 15))
        sovits_epochs = int(cfg.get("sovits_epochs", 8))
        batch_size = int(cfg.get("batch_size", 1))
        learning_rate = float(cfg.get("learning_rate", 0.0001))

        # Verify prerequisites
        missing = _verify_pretrained()
        if missing:
            self.error_occurred.emit(
                f"缺少预训练模型:\n" + "\n".join(f"  - {m}" for m in missing) +
                "\n\n请先下载预训练模型到:\n" + _PRETRAINED
            )
            return

        has_gpu, vram_mb = _detect_gpu()
        if not has_gpu:
            self.error_occurred.emit("GSV 训练需要 NVIDIA GPU，未检测到可用 GPU")
            return

        # Auto-adjust batch size based on VRAM
        if vram_mb < 6144:  # < 6GB
            batch_size = 1
        elif vram_mb < 12288:  # 6-12GB
            batch_size = min(batch_size, 2)
        # else: 12GB+ can handle larger

        self._emit_log(f"=== GSV 训练: {name} ===")
        self._emit_log(f"GPU: {vram_mb:.0f} MiB VRAM")
        self._emit_log(f"S1 epochs: {gpt_epochs}, S2 epochs: {sovits_epochs}")
        self._emit_log(f"Batch size: {batch_size}, LR: {learning_rate}")

        # Set up experiment directories
        exp_dir = os.path.join(_GSV_MODULE, "logs", name)
        opt_dir = os.path.join(_GSV_MODULE, "logs", f"{name}_data")
        os.makedirs(exp_dir, exist_ok=True)
        os.makedirs(opt_dir, exist_ok=True)

        # ── Stage 1: Data preprocessing ──────────────
        self._check_cancelled()
        self.stage_changed.emit("预处理")
        self._emit_log("[1/4] 数据预处理...")
        self._run_preprocessing(list_file, audio_dir, name, opt_dir)
        self._emit_log("[1/4] 预处理完成")

        # ── Stage 2: S1 GPT training ─────────────────
        self._check_cancelled()
        self.stage_changed.emit("S1 训练")
        self._emit_log(f"[2/4] S1 GPT 训练 ({gpt_epochs} epochs)...")
        s1_ckpt = self._run_s1_train(name, opt_dir, gpt_epochs, batch_size, learning_rate)
        self._emit_log(f"[2/4] S1 训练完成: {s1_ckpt}")

        # ── Stage 3: S2 SoVITS training ──────────────
        self._check_cancelled()
        self.stage_changed.emit("S2 训练")
        self._emit_log(f"[3/4] S2 SoVITS 训练 ({sovits_epochs} epochs)...")
        s2_ckpt = self._run_s2_train(name, opt_dir, sovits_epochs, batch_size, learning_rate)
        self._emit_log(f"[3/4] S2 训练完成: {s2_ckpt}")

        # ── Stage 4: Package model ───────────────────
        self._check_cancelled()
        self.stage_changed.emit("打包模型")
        self._emit_log("[4/4] 打包模型...")
        model_dir = self._package_model(name, exp_dir)
        self._emit_log(f"[4/4] 模型打包完成: {model_dir}")

        self.progress.emit(100)
        self._emit_log(f"=== GSV 训练完成: {name} ===")

        self.finished.emit({
            "model_name": name,
            "model_dir": model_dir,
            "exp_dir": exp_dir,
            "gpt_ckpt": s1_ckpt,
            "sovits_ckpt": s2_ckpt,
        })

    # ── Stage 1: Data Preprocessing ──────────────────

    def _run_preprocessing(self, list_file, audio_dir, exp_name, opt_dir):
        """Run the 3-step GSV preprocessing pipeline."""
        # Generate 4-column input file from user's .list
        inp_text_path = self._generate_gsv_input(list_file, audio_dir, opt_dir)

        env = os.environ.copy()
        env["PYTHONPATH"] = _GSV_MODULE + os.pathsep + _GSV_DIR
        env["inp_text"] = inp_text_path
        env["inp_wav_dir"] = audio_dir
        env["exp_name"] = exp_name
        env["i_part"] = "0"
        env["all_parts"] = "1"
        env["opt_dir"] = opt_dir
        env["bert_pretrained_dir"] = _BERT_DIR
        env["cnhubert_base_dir"] = _CNHUBERT_DIR
        env["is_half"] = "True"
        env["pretrained_s2G"] = _S2G_PRETRAINED
        env["s2config_path"] = _S2_CONFIG_TEMPLATE
        env["sv_path"] = _SV_PRETRAINED
        if "_CUDA_VISIBLE_DEVICES" in env:
            del env["_CUDA_VISIBLE_DEVICES"]

        cwd = _GSV_MODULE

        # Step 1: BERT text features
        self._check_cancelled()
        self._emit_log("  1/3 提取 BERT 文本特征...")
        self._run_gsv_script("prepare_datasets/1-get-text.py", env, cwd,
                            log_name="prep1_bert")

        # Step 2a: HuBERT audio features + wav32k
        self._check_cancelled()
        self._emit_log("  2a/4 提取 HuBERT 音频特征...")
        self._run_gsv_script("prepare_datasets/2-get-hubert-wav32k.py", env, cwd,
                            log_name="prep2_hubert")

        # Step 2b: Speaker verification (content vector for v2ProPlus)
        # NOTE: 2-get-sv.py expects cwd to be _GSV_DIR (it appends
        # cwd/GPT_SoVITS/eres2net to sys.path internally)
        self._check_cancelled()
        self._emit_log("  2b/4 提取声纹特征...")
        self._run_gsv_script("prepare_datasets/2-get-sv.py", env, _GSV_DIR,
                            log_name="prep2_sv")

        # Step 3: Semantic tokens
        self._check_cancelled()
        self._emit_log("  3/4 提取语义 Token...")
        self._run_gsv_script("prepare_datasets/3-get-semantic.py", env, cwd,
                            log_name="prep3_semantic")

        # Verify outputs
        for required in [
            os.path.join(opt_dir, "2-name2text-0.txt"),
            os.path.join(opt_dir, "4-cnhubert"),
            os.path.join(opt_dir, "5-wav32k"),
            os.path.join(opt_dir, "6-name2semantic-0.tsv"),
            os.path.join(opt_dir, "7-sv_cn"),
        ]:
            if not os.path.exists(required):
                raise RuntimeError(f"预处理输出缺失: {required}")

        # Rename 2-name2text-0.txt → 2-name2text.txt (s2_train expects this)
        name2text_src = os.path.join(opt_dir, "2-name2text-0.txt")
        name2text_dst = os.path.join(opt_dir, "2-name2text.txt")
        if not os.path.exists(name2text_dst):
            shutil.copy(name2text_src, name2text_dst)

    def _generate_gsv_input(self, list_file, audio_dir, opt_dir):
        """Convert user's .list (audio|text or audio|text|lang) to GSV 4-column format.

        GSV expects: wav_name|spk_name|language|text
        """
        # Try loading fast_langdetect for auto-detection
        lang_detect = None
        try:
            sys.path.insert(0, os.path.join(_PRETRAINED, "fast_langdetect"))
            import fast_langdetect
            lang_detect = fast_langdetect
        except Exception:
            pass

        # Language detection heuristic (fallback)
        def detect_lang(text):
            if lang_detect:
                try:
                    result = lang_detect.detect(text)
                    lang = result.get("lang", "zh") if isinstance(result, dict) else "zh"
                    return lang if lang in ("zh", "ja", "en", "ko", "yue") else "zh"
                except Exception:
                    pass
            # Heuristic: check for CJK characters
            cjk = sum(1 for c in text if '一' <= c <= '鿿' or '぀' <= c <= 'ヿ')
            if cjk > len(text) * 0.3:
                return "zh"
            # Check for Japanese kana
            kana = sum(1 for c in text if '぀' <= c <= 'ヿ')
            if kana > len(text) * 0.1:
                return "ja"
            # Check for Korean
            hangul = sum(1 for c in text if '가' <= c <= '힯')
            if hangul > len(text) * 0.1:
                return "ko"
            return "en"

        lines_out = []
        with open(list_file, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                parts = line.split("|")
                if len(parts) >= 4:
                    # Already in GSV format
                    lines_out.append(line)
                elif len(parts) >= 3:
                    # audio|text|lang
                    audio_path, text, lang = parts[0], parts[1], parts[2]
                    wav_name = os.path.basename(audio_path)
                    lines_out.append(f"{wav_name}|speaker|{lang}|{text}")
                elif len(parts) >= 2:
                    # audio|text — auto-detect language
                    audio_path, text = parts[0], parts[1]
                    wav_name = os.path.basename(audio_path)
                    lang = detect_lang(text)
                    lines_out.append(f"{wav_name}|speaker|{lang}|{text}")
                else:
                    audio_path = parts[0]
                    wav_name = os.path.basename(audio_path)
                    lines_out.append(f"{wav_name}|speaker|zh|")

        if not lines_out:
            raise RuntimeError("列表文件中未找到有效条目")

        out_path = os.path.join(opt_dir, "gsv_input.txt")
        with open(out_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines_out) + "\n")

        self._emit_log(f"  生成输入文件: {len(lines_out)} 条")
        return out_path

    def _run_gsv_script(self, script_rel, env, cwd, log_name=""):
        """Run a GSV preprocessing script via subprocess."""
        script_path = os.path.join(_GSV_MODULE, script_rel)
        log_path = os.path.join(
            os.environ.get("TEMP", os.getcwd()),
            f"gsv_{log_name}_{int(time.time())}.log",
        )

        with open(log_path, "w", encoding="utf-8", errors="replace") as lf:
            proc = subprocess.run(
                [self._gsv_python, "-u", script_path],
                cwd=cwd,
                env=env,
                stdout=lf,
                stderr=subprocess.STDOUT,
                timeout=600,
            )

        if proc.returncode != 0:
            tail = self._read_tail(log_path)
            raise RuntimeError(
                f"预处理脚本 {script_rel} 失败 (exit {proc.returncode}):\n{tail}"
            )

        # Cleanup
        try:
            os.remove(log_path)
        except OSError:
            pass

    # ── Stage 2: S1 GPT Training ────────────────────

    def _run_s1_train(self, exp_name, opt_dir, epochs, batch_size, lr):
        """Run S1 GPT training. Returns path to best checkpoint."""
        s1_dir = os.path.join(_GSV_MODULE, "logs", f"s1_{exp_name}")
        os.makedirs(s1_dir, exist_ok=True)

        # Generate S1 config
        s1_config = self._generate_s1_config(exp_name, opt_dir, s1_dir,
                                             epochs, batch_size, lr)

        semantic_path = os.path.join(opt_dir, "6-name2semantic-0.tsv")
        phoneme_path = os.path.join(opt_dir, "2-name2text-0.txt")

        if not os.path.exists(semantic_path):
            raise FileNotFoundError(f"语义文件不存在: {semantic_path}")
        if not os.path.exists(phoneme_path):
            raise FileNotFoundError(f"音素文件不存在: {phoneme_path}")

        # Build and run s1_train.py
        cmd = [
            self._gsv_python, "-u",
            os.path.join(_GSV_MODULE, "s1_train.py"),
            "-c", s1_config,
        ]

        self._emit_log(f"  配置: {os.path.basename(s1_config)}")
        self._emit_log(f"  语义: {os.path.basename(semantic_path)}")
        self._emit_log(f"  音素: {os.path.basename(phoneme_path)}")

        # Patch s1_train to use our data paths
        env = os.environ.copy()
        env["PYTHONPATH"] = _GSV_MODULE + os.pathsep + _GSV_DIR
        env["USE_LIBUV"] = "0"
        env["CUDA_VISIBLE_DEVICES"] = "0"
        env["PYTHONIOENCODING"] = "utf-8"

        self._run_training_process(cmd, _GSV_MODULE, env, s1_dir,
                                   total_epochs=epochs, stage="S1")

        # Find best checkpoint
        ckpt_dir = os.path.join(s1_dir, "ckpt")
        ckpts = []
        if os.path.exists(ckpt_dir):
            ckpts = sorted([f for f in os.listdir(ckpt_dir) if f.endswith(".ckpt")])
        if not ckpts:
            raise RuntimeError(f"S1 训练未生成 checkpoint: {ckpt_dir}")

        return os.path.join(ckpt_dir, ckpts[-1])

    def _generate_s1_config(self, exp_name, opt_dir, s1_dir, epochs, batch_size, lr):
        """Generate S1 training YAML config."""
        import yaml

        # Read template
        if os.path.exists(_S1_CONFIG_TEMPLATE):
            with open(_S1_CONFIG_TEMPLATE, "r") as f:
                config = yaml.safe_load(f)
        else:
            # Default S1 config
            config = {
                "train": {
                    "seed": 1234, "epochs": epochs, "batch_size": batch_size,
                    "save_every_n_epoch": 1, "precision": "16-mixed", "gradient_clip": 1.0,
                    "if_save_latest": True, "if_save_every_weights": True,
                    "half_weights_save_dir": s1_dir, "exp_name": exp_name,
                },
                "optimizer": {
                    "lr": lr, "lr_init": 0.00001, "lr_end": 0.0001,
                    "warmup_steps": 2000, "decay_steps": 40000,
                },
                "data": {
                    "max_eval_sample": 8, "max_sec": 54, "num_workers": 1, "pad_val": 1024,
                },
                "model": {
                    "vocab_size": 1025, "phoneme_vocab_size": 512, "embedding_dim": 512,
                    "hidden_dim": 512, "head": 16, "linear_units": 2048, "n_layer": 24,
                    "dropout": 0, "EOS": 1024, "random_bert": 0,
                },
                "inference": {"top_k": 5},
            }

        config["train"]["epochs"] = epochs
        config["train"]["batch_size"] = batch_size
        config["optimizer"]["lr"] = lr
        config["train"]["exp_name"] = exp_name
        config["train"]["half_weights_save_dir"] = s1_dir
        config["train"].setdefault("if_save_latest", True)
        config["train"].setdefault("if_save_every_weights", True)
        config["output_dir"] = s1_dir
        # Paths to preprocessed data
        config["train_semantic_path"] = os.path.join(opt_dir, "6-name2semantic-0.tsv")
        config["train_phoneme_path"] = os.path.join(opt_dir, "2-name2text-0.txt")

        config_path = os.path.join(s1_dir, "config.yaml")
        with open(config_path, "w") as f:
            yaml.dump(config, f, default_flow_style=False, allow_unicode=True)

        return config_path

    # ── Stage 3: S2 SoVITS Training ──────────────────

    def _run_s2_train(self, exp_name, opt_dir, epochs, batch_size, lr):
        """Run S2 SoVITS training. Returns path to G checkpoint."""
        s2_dir = os.path.join(_GSV_MODULE, "logs", f"s2_{exp_name}")
        os.makedirs(s2_dir, exist_ok=True)

        # Load template config
        with open(_S2_CONFIG_TEMPLATE, "r") as f:
            s2_config = json.load(f)

        # Customize for this experiment
        s2_config["train"]["epochs"] = epochs
        s2_config["train"]["batch_size"] = batch_size
        s2_config["train"]["learning_rate"] = lr
        s2_config["train"]["fp16_run"] = True
        s2_config["train"]["save_every_epoch"] = 1
        s2_config["train"]["if_save_latest"] = False
        s2_config["train"]["if_save_every_weights"] = True
        s2_config["train"]["pretrained_s2G"] = _S2G_PRETRAINED
        s2_config["train"]["pretrained_s2D"] = _S2D_PRETRAINED
        s2_config["train"]["gpu_numbers"] = "0"
        s2_config["data"]["exp_dir"] = opt_dir
        s2_config["data"]["training_files"] = os.path.join(opt_dir, "gsv_input.txt")
        s2_config["s2_ckpt_dir"] = s2_dir
        # Model version
        s2_config["model"]["version"] = "v2ProPlus"
        s2_config["name"] = exp_name

        config_path = os.path.join(s2_dir, "config.json")
        with open(config_path, "w") as f:
            json.dump(s2_config, f, indent=2)

        # S2 saves checkpoints to exp_dir/logs_s2_{version}/, but
        # utils.my_save doesn't create directories — pre-create it.
        ckpt_dir = os.path.join(opt_dir, f"logs_s2_{s2_config['model']['version']}")
        os.makedirs(ckpt_dir, exist_ok=True)

        cmd = [
            self._gsv_python, "-u",
            os.path.join(_GSV_MODULE, "s2_train.py"),
            "-c", config_path,
        ]

        self._emit_log(f"  配置: config.json")
        self._emit_log(f"  预训练 G: {os.path.basename(_S2G_PRETRAINED)}")
        self._emit_log(f"  预训练 D: {os.path.basename(_S2D_PRETRAINED)}")

        env = os.environ.copy()
        env["PYTHONPATH"] = _GSV_MODULE + os.pathsep + _GSV_DIR
        env["USE_LIBUV"] = "0"
        env["PYTHONIOENCODING"] = "utf-8"

        self._run_training_process(cmd, _GSV_MODULE, env, s2_dir,
                                   total_epochs=epochs, stage="S2")

        # S2 saves checkpoints to exp_dir/logs_s2_{version}/, not s2_dir
        g_files = []
        if os.path.exists(ckpt_dir):
            g_files = [f for f in os.listdir(ckpt_dir)
                       if f.startswith("G_") and f.endswith(".pth")]
        if not g_files:
            raise RuntimeError(f"S2 训练未生成 G checkpoint")

        g_files.sort(key=lambda x: int(re.search(r"G_(\d+)", x).group(1))
                    if re.search(r"G_(\d+)", x) else 0, reverse=True)
        return os.path.join(ckpt_dir, g_files[0])

    # ── Stage 4: Package Model ──────────────────────

    def _package_model(self, exp_name, exp_dir):
        """Package trained model for inference use."""
        model_dir = os.path.join(_GSV_MODELS_DIR, exp_name)
        os.makedirs(model_dir, exist_ok=True)

        # Find the latest checkpoints
        s1_dir = os.path.join(_GSV_MODULE, "logs", f"s1_{exp_name}")
        s2_dir = os.path.join(_GSV_MODULE, "logs", f"s2_{exp_name}")
        opt_dir = os.path.join(_GSV_MODULE, "logs", f"{exp_name}_data")

        # Copy S1 GPT checkpoint
        if os.path.exists(s1_dir):
            half_weights = [f for f in os.listdir(s1_dir) if f.endswith(".ckpt")]
            if half_weights:
                half_weights.sort()
                gpt_src = os.path.join(s1_dir, half_weights[-1])
                gpt_dst = os.path.join(model_dir, f"{exp_name}_gpt.ckpt")
                shutil.copy2(gpt_src, gpt_dst)
                self._emit_log(f"  GPT 模型: {gpt_dst}")

        # Copy S2 SoVITS checkpoint (saved in opt_dir, not s2_dir)
        logs_s2_dir = os.path.join(opt_dir, f"logs_s2_v2ProPlus")
        if os.path.exists(logs_s2_dir):
            g_files = [f for f in os.listdir(logs_s2_dir)
                       if f.startswith("G_") and f.endswith(".pth")]
            if g_files:
                g_files.sort(key=lambda x: int(re.search(r"G_(\d+)", x).group(1))
                            if re.search(r"G_(\d+)", x) else 0)
                sovits_src = os.path.join(logs_s2_dir, g_files[-1])
                sovits_dst = os.path.join(model_dir, f"{exp_name}_sovits.pth")
                shutil.copy2(sovits_src, sovits_dst)
                self._emit_log(f"  SoVITS 模型: {sovits_dst}")

        # Copy reference audio
        ref_dir = os.path.join(model_dir, "refs")
        os.makedirs(ref_dir, exist_ok=True)
        wav32k_dir = os.path.join(opt_dir, "5-wav32k")
        if os.path.exists(wav32k_dir):
            wavs = sorted([f for f in os.listdir(wav32k_dir) if f.endswith(".wav")])
            for w in wavs[:3]:  # Copy first 3 as references
                shutil.copy2(os.path.join(wav32k_dir, w),
                           os.path.join(ref_dir, w))

        # Update weight.json
        weight_json = os.path.join(_GSV_DIR, "weight.json")
        if os.path.exists(weight_json):
            with open(weight_json, "r") as f:
                weights = json.load(f)
        else:
            weights = {"GPT": {}, "SoVITS": {}}

        gpt_ckpt = os.path.join(model_dir, f"{exp_name}_gpt.ckpt")
        sovits_pth = os.path.join(model_dir, f"{exp_name}_sovits.pth")

        import datetime
        if os.path.exists(gpt_ckpt):
            weights["GPT"][exp_name] = gpt_ckpt
        if os.path.exists(sovits_pth):
            weights["SoVITS"][exp_name] = sovits_pth

        with open(weight_json, "w") as f:
            json.dump(weights, f, ensure_ascii=False, indent=2)

        self._emit_log(f"  已注册到 weight.json")

        return model_dir

    # ── Helpers ──────────────────────────────────────

    @staticmethod
    def _read_tail(path, n=20):
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                lines = f.readlines()
                return "".join(lines[-n:])
        except Exception:
            return "(无法读取日志)"

    def _run_training_process(self, cmd, cwd, env, log_dir, total_epochs, stage):
        """Run a training script as detached subprocess, monitor logs."""
        log_path = os.path.join(log_dir, f"train_{stage.lower()}.log")
        exit_path = os.path.join(log_dir, f"_exit_{stage.lower()}.txt")
        ps_path = os.path.join(log_dir, f"_run_{stage.lower()}.ps1")

        # Clean stale markers
        for p in [exit_path, ps_path]:
            try:
                os.remove(p)
            except OSError:
                pass

        # Build command line
        arg_parts = []
        for a in cmd[1:]:
            if any(c in a for c in (' ', '|', '&', '>', '<')):
                arg_parts.append(f'"{a}"')
            else:
                arg_parts.append(a)
        cmd_tail = ' '.join(arg_parts)

        python_exe = cmd[0]

        # Env var setup
        env_lines = []
        for k, v in env.items():
            if k != "PATH" and k != "PYTHONPATH":
                env_lines.append(f'$env:{k} = "{v}"')

        ps_content = (
            f'$env:PYTHONPATH = "{_GSV_MODULE};{_GSV_DIR}"\n'
            + '\n'.join(env_lines) + '\n'
            f'Set-Location "{cwd}"\n'
            f'& "{python_exe}" {cmd_tail} 2>&1 > "{log_path}"\n'
            f'$LASTEXITCODE | Out-File -FilePath "{exit_path}" -NoNewline\n'
        )

        with open(ps_path, 'w', encoding='utf-8') as f:
            f.write(ps_content)

        self._emit_log(f"  启动{stage}训练进程...")

        subprocess.Popen(
            ['cmd.exe', '/c', 'start', '', '/min',
             'powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass',
             '-File', ps_path],
            shell=False,
        )

        # Poll for completion
        last_size = 0
        while not self._cancelled:
            time.sleep(2)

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
                        f"{stage}训练进程退出码: {code}\n最后日志:\n{tail}")
                break

            if os.path.exists(log_path):
                cur_size = os.path.getsize(log_path)
                if cur_size > last_size:
                    self._parse_training_log(log_path, total_epochs, stage)
                    last_size = cur_size

        if self._cancelled:
            self._kill_training(stage)
            raise InterruptedError("Training cancelled by user")

        # Final parse
        if os.path.exists(log_path):
            self._parse_training_log(log_path, total_epochs, stage)

        # Cleanup
        for p in [ps_path, exit_path]:
            try:
                os.remove(p)
            except OSError:
                pass

    def _parse_training_log(self, log_path, total_epochs, stage):
        """Parse training log for progress and loss values."""
        epoch_re = re.compile(
            r"(?:Epoch\s+(\d+)/(\d+)|====>\s*Epoch:\s*(\d+)|epoch[=:\s]*(\d+))",
            re.IGNORECASE,
        )
        # S1: PyTorch Lightning logs to CSV; S2: loss values in text
        loss_s2_re = re.compile(r"loss_disc=([\d.]+).*loss_gen=([\d.]+)")
        loss_s2_v2_re = re.compile(
            r"\[([\d.]+),\s*([\d.]+),\s*([\d.]+),\s*([\d.]+),\s*([\d.]+),\s*([\d.]+)\]"
        )
        # S1 total_loss from tqdm/tensorboard
        loss_s1_re = re.compile(r"(?:total_loss|train_loss)[=:\s]*([\d.]+)")

        try:
            with open(log_path, "r", encoding="utf-8", errors="replace") as f:
                for line in f:
                    line = line.rstrip("\n\r")
                    if not line:
                        continue

                    # Emit interesting lines
                    if any(k in line for k in ("Epoch", "epoch", "loss", "saving", "Saving")):
                        if len(line) < 250:
                            self._emit_log(f"  [{stage}] {line}")

                    if total_epochs:
                        m = epoch_re.search(line)
                        if m:
                            current = None
                            for g in m.groups():
                                if g and g.isdigit():
                                    current = int(g)
                                    break
                            if current and current <= total_epochs:
                                pct = min(int(current / total_epochs * 100), 99)
                                self.progress.emit(pct)

                    # Loss parsing
                    if stage == "S2":
                        m = loss_s2_re.search(line)
                        if m:
                            try:
                                self.loss_update.emit(
                                    float(m.group(2)), float(m.group(1)))
                            except ValueError:
                                pass
                    elif stage == "S1":
                        m = loss_s1_re.search(line)
                        if m:
                            try:
                                self.loss_update.emit(float(m.group(1)), 0.0)
                            except ValueError:
                                pass
        except Exception:
            pass

    @staticmethod
    def _kill_training(stage):
        """Kill orphan training process."""
        try:
            subprocess.run(
                ['taskkill', '/f', '/fi', 'windowtitle eq *train*'],  # noqa
                capture_output=True, timeout=10,
            )
        except Exception:
            pass
