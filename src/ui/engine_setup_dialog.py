"""Engine setup dialog — shown when user clicks a unavailable engine dot."""
import os
import json
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QFileDialog, QMessageBox,
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtCore import QUrl

from config import _ROOT

SETTINGS_PATH = os.path.join(_ROOT, "settings.json")

# Per-engine install guides (URLs + steps)
ENGINE_GUIDES = {
    "rvc": {
        "title": "RVC — Retrieval-based Voice Conversion",
        "desc": "基于检索的声音转换引擎，支持 11 种动漫角色音色转换、翻唱合成、实时变声。",
        "steps": [
            "1. 下载 RVC WebUI 完整包（含预训练权重）：",
            "   https://github.com/RVC-Project/Retrieval-based-Voice-Conversion-WebUI",
            "2. 解压到 MokaStudio/external/RVC/ 目录下",
            "3. 确保以下文件存在：",
            "   • assets/hubert/hubert_base.pt",
            "   • assets/weights/ 下有 .pth 预训练权重",
            "4. 或者在下方选择已有的 RVC 安装目录",
        ],
        "setting_key": "rvc_dir",
    },
    "gsv": {
        "title": "GPT-SoVITS — Few-shot Voice Cloning",
        "desc": "5 秒参考音频即可克隆任意声音，支持多语言混合输入，含 S1 GPT + S2 SoVITS 两阶段训练。",
        "steps": [
            "1. 下载 GPT-SoVITS v2Pro 完整包：",
            "   https://github.com/RVC-Boss/GPT-SoVITS",
            "2. 下载 v2Pro 预训练权重到 pretrained_models/ 目录",
            "3. 解压到 MokaStudio/external/GSV/ 目录下",
            "4. 确保 pretrained_models/v2Pro/ 下有 s2Gv2ProPlus.pth 和 s2Dv2ProPlus.pth",
            "5. 或者在下方选择已有的 GPT-SoVITS 安装目录",
        ],
        "setting_key": "gsv_dir",
    },
    "moss": {
        "title": "MOSS-TTS-Nano — Zero-shot Voice Cloning",
        "desc": "0.1B 参数，纯 CPU 可运行，48kHz 立体声。一段参考音频即可零样本克隆任意声音。",
        "steps": [
            "1. 克隆 MOSS-TTS-Nano 仓库到 MokaStudio/ 目录：",
            "   git clone https://github.com/astral-sh/MOSS-TTS-Nano.git",
            "2. 克隆 moss_audio_tokenizer：",
            "   git clone https://github.com/astral-sh/moss_audio_tokenizer.git",
            "3. 首次运行时模型权重会自动从 HuggingFace 下载",
            "4. 如果已安装在别处，请在下方选择目录",
        ],
        "setting_key": None,  # MOSS uses convention path, not configurable
    },
}


class EngineSetupDialog(QDialog):
    """Modal dialog with install guide and optional path override for an engine."""

    def __init__(self, engine_id: str, display_name: str, missing: list, hints: list, parent=None):
        super().__init__(parent)
        self._engine_id = engine_id
        self._display_name = display_name
        self._guide = ENGINE_GUIDES.get(engine_id, {})
        self._selected_path = None
        self._build(missing, hints)

    def _build(self, missing, hints):
        self.setWindowTitle(f"安装 {self._display_name} 引擎")
        self.setMinimumWidth(520)
        self.setMaximumWidth(560)
        self.setStyleSheet("""
            QDialog {
                background-color: #14141a;
                border: 1px solid #2a2a35;
                border-radius: 10px;
            }
            QLabel {
                background: transparent;
                border: none;
            }
            QFrame#status_frame {
                background-color: #1a1a24;
                border: 1px solid #2a2a35;
                border-radius: 8px;
            }
            QFrame#guide_frame {
                background-color: #1a1a24;
                border: 1px solid #2a2a35;
                border-radius: 8px;
            }
            QPushButton {
                background-color: #2a2a3a;
                color: #e0e0e0;
                border: 1px solid #3a3a4a;
                border-radius: 6px;
                padding: 8px 16px;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: #3a3a4a;
                border-color: #4a4a5a;
            }
            QPushButton#primary_btn {
                background-color: #5b5bdf;
                color: white;
                border: none;
                font-weight: bold;
            }
            QPushButton#primary_btn:hover {
                background-color: #6b6bef;
            }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)

        # ── Title ──
        title = QLabel(self._guide.get("title", self._display_name))
        title.setStyleSheet("font-size: 16px; font-weight: bold; color: #ffffff;")
        layout.addWidget(title)

        desc = QLabel(self._guide.get("desc", ""))
        desc.setWordWrap(True)
        desc.setStyleSheet("color: #999; font-size: 12px;")
        layout.addWidget(desc)

        # ── Status ──
        status_frame = QFrame()
        status_frame.setObjectName("status_frame")
        status_layout = QVBoxLayout(status_frame)
        status_layout.setContentsMargins(14, 12, 14, 12)
        status_layout.setSpacing(4)

        status_title = QLabel("当前状态：不可用")
        status_title.setStyleSheet("color: #f59e0b; font-weight: bold; font-size: 13px;")
        status_layout.addWidget(status_title)

        for m in missing:
            ml = QLabel(f"  ✗ {m}")
            ml.setStyleSheet("color: #d97a7a; font-size: 12px;")
            status_layout.addWidget(ml)

        layout.addWidget(status_frame)

        # ── Install guide ──
        guide_frame = QFrame()
        guide_frame.setObjectName("guide_frame")
        guide_layout = QVBoxLayout(guide_frame)
        guide_layout.setContentsMargins(14, 12, 14, 12)
        guide_layout.setSpacing(6)

        guide_title = QLabel("安装步骤")
        guide_title.setStyleSheet("color: #60a5fa; font-weight: bold; font-size: 13px;")
        guide_layout.addWidget(guide_title)

        for step in self._guide.get("steps", hints):
            step_label = QLabel(step)
            step_label.setWordWrap(True)
            step_label.setStyleSheet("color: #bbb; font-size: 12px;")
            step_label.setTextFormat(Qt.RichText)
            guide_layout.addWidget(step_label)

        layout.addWidget(guide_frame)

        # ── Path override ──
        setting_key = self._guide.get("setting_key")
        if setting_key:
            path_row = QHBoxLayout()
            path_label = QLabel("已有安装目录？")
            path_label.setStyleSheet("color: #999; font-size: 12px;")
            path_row.addWidget(path_label)

            browse_btn = QPushButton("浏览...")
            browse_btn.clicked.connect(self._browse_path)
            path_row.addWidget(browse_btn)

            path_row.addStretch()
            layout.addLayout(path_row)

        # ── Buttons ──
        btn_row = QHBoxLayout()
        btn_row.addStretch()

        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(self.reject)
        btn_row.addWidget(close_btn)

        if setting_key:
            save_btn = QPushButton("保存路径")
            save_btn.setObjectName("primary_btn")
            save_btn.clicked.connect(self._save_path)
            save_btn.setEnabled(False)
            self._save_btn = save_btn
            btn_row.addWidget(save_btn)

        layout.addLayout(btn_row)

    def _browse_path(self):
        path = QFileDialog.getExistingDirectory(
            self, f"选择 {self._display_name} 安装目录")
        if not path:
            return
        self._selected_path = os.path.normpath(path)
        self._save_btn.setEnabled(True)
        self._save_btn.setText(f"保存路径 → {os.path.basename(self._selected_path)}")

    def _save_path(self):
        if not self._selected_path:
            return
        key = self._guide["setting_key"]
        try:
            data = {}
            if os.path.exists(SETTINGS_PATH):
                with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
                    data = json.load(f)
            data[key] = self._selected_path
            with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        except (IOError, json.JSONDecodeError):
            QMessageBox.warning(self, "错误", f"无法写入 {SETTINGS_PATH}")
            return

        QMessageBox.information(
            self, "已保存",
            f"{self._display_name} 路径已更新。\n重启后生效。"
        )
        self.accept()
