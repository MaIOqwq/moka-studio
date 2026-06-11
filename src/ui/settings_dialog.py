"""Settings dialog — API config, preferences, about."""
import os
import json
import threading
import keyring
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QWidget, QStackedWidget, QFormLayout,
    QGraphicsDropShadowEffect, QCheckBox, QSpinBox,
)
from PySide6.QtCore import Qt

SETTINGS_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                             "..", "settings.json")

KEYRING_SERVICE = "MokaStudio"
KEYRING_ACCOUNT = "deepseek-api-key"

DEFAULTS = {
    "api_key": "",
    "api_base_url": "https://api.deepseek.com",
    "api_model": "deepseek-chat",
    "output_dir": "",
    "auto_play": True,
    "default_seed": 42,
}


def load_settings():
    data = dict(DEFAULTS)
    if os.path.exists(SETTINGS_PATH):
        try:
            with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
                file_data = json.load(f)
            data.update(file_data)
        except (json.JSONDecodeError, IOError, ValueError):
            pass
    # API key is stored encrypted in system keyring, not in settings.json
    try:
        stored_key = keyring.get_password(KEYRING_SERVICE, KEYRING_ACCOUNT)
        if stored_key:
            data["api_key"] = stored_key
    except Exception:
        pass
    return data


def save_settings(data):
    os.makedirs(os.path.dirname(SETTINGS_PATH), exist_ok=True)
    # Store API key in system keyring; never write it to plaintext JSON
    api_key = data.pop("api_key", "")
    with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    try:
        if api_key:
            keyring.set_password(KEYRING_SERVICE, KEYRING_ACCOUNT, api_key)
        else:
            try:
                keyring.delete_password(KEYRING_SERVICE, KEYRING_ACCOUNT)
            except Exception:
                pass
    except Exception:
        pass
    data["api_key"] = api_key


def get_api_key():
    key = os.environ.get("DEEPSEEK_API_KEY", "")
    if key:
        return key
    settings = load_settings()
    return settings.get("api_key", "")


_FAKE_KEY_PATTERNS = [
    "sk-test", "sk-xxx", "sk-123", "sk-your", "sk-key",
    "your-key", "your-api", "placeholder", "change-me",
    "sk-abc", "sk-000", "sk-demo", "sk-sample", "sk-example",
]


def _is_valid_key(key):
    if not key:
        return False
    key = key.strip()
    if len(key) < 20:
        return False
    lower = key.lower()
    for pattern in _FAKE_KEY_PATTERNS:
        if pattern in lower:
            return False
    return key.startswith("sk-")


def has_api_key():
    return _is_valid_key(get_api_key())


class _SideButton(QPushButton):
    def __init__(self, text, idx, parent=None):
        super().__init__(text, parent)
        self._idx = idx
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(36)
        self.setStyleSheet(
            "QPushButton {"
            "background: transparent; color: rgba(255,255,255,0.5);"
            "border: none; border-radius: 6px;"
            "font-size: 12px; text-align: left; padding: 6px 12px;"
            "}"
            "QPushButton:checked {"
            "background: rgba(99,102,241,0.15); color: #a5b4fc; font-weight: bold;"
            "}"
            "QPushButton:hover { color: rgba(255,255,255,0.8); }"
        )


class SettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._settings = load_settings()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(560, 440)
        self._drag_pos = None
        self._build()
        self._on_category(0)

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        outer = QWidget()
        outer.setStyleSheet(
            "QWidget {"
            "background-color: #14142b;"
            "border: 1px solid rgba(255,255,255,0.08);"
            "border-radius: 12px;"
            "}")
        ol = QVBoxLayout(outer)
        ol.setContentsMargins(0, 0, 0, 0)
        ol.setSpacing(0)

        ol.addWidget(self._build_title_bar())

        body = QWidget()
        body.setStyleSheet("background: transparent; border: none;")
        bl = QHBoxLayout(body)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(0)
        bl.addWidget(self._build_sidebar())

        self._stack = QStackedWidget()
        self._stack.setStyleSheet("background: transparent; border: none;")
        self._stack.addWidget(self._build_api_page())
        self._stack.addWidget(self._build_general_page())
        self._stack.addWidget(self._build_about_page())
        bl.addWidget(self._stack, 1)
        ol.addWidget(body, 1)
        root.addWidget(outer)

    def _build_title_bar(self):
        tb = QWidget()
        tb.setFixedHeight(42)
        tb.setStyleSheet(
            "background: transparent; border-bottom: 1px solid rgba(255,255,255,0.06);")
        tl = QHBoxLayout(tb)
        tl.setContentsMargins(16, 0, 8, 0)
        tl.setSpacing(0)

        lbl = QLabel("设置")
        lbl.setStyleSheet(
            "color: #e8e5f8; font-size: 13px; font-weight: bold;"
            " background: transparent; border: none;")
        tl.addWidget(lbl)
        tl.addStretch()

        cls_btn = QPushButton("✕")
        cls_btn.setFixedSize(28, 28)
        cls_btn.setCursor(Qt.PointingHandCursor)
        cls_btn.setStyleSheet(
            "QPushButton { background: transparent; color: rgba(255,255,255,0.4);"
            "border: none; border-radius: 6px; font-size: 13px; }"
            "QPushButton:hover { background: rgba(255,255,255,0.06); color: white; }")
        cls_btn.clicked.connect(self.reject)
        tl.addWidget(cls_btn)
        return tb

    def _build_sidebar(self):
        sidebar = QWidget()
        sidebar.setFixedWidth(130)
        sidebar.setStyleSheet(
            "background: transparent; border-right: 1px solid rgba(255,255,255,0.06);")
        sl = QVBoxLayout(sidebar)
        sl.setContentsMargins(8, 12, 8, 12)
        sl.setSpacing(4)

        self._side_btns = []
        for i, text in enumerate(["API 配置", "通用设置", "关于"]):
            btn = _SideButton(text, i)
            btn.clicked.connect(lambda checked, idx=i: self._on_category(idx))
            self._side_btns.append(btn)
            sl.addWidget(btn)
        sl.addStretch()
        return sidebar

    def _on_category(self, idx):
        self._stack.setCurrentIndex(idx)
        for i, btn in enumerate(self._side_btns):
            btn.setChecked(i == idx)

    # ── helpers ──

    def _label(self, text, color="rgba(255,255,255,0.6)"):
        lbl = QLabel(text)
        lbl.setStyleSheet(
            f"color: {color}; background: transparent; border: none; font-size: 11px;")
        return lbl

    def _input(self, placeholder="", is_password=False):
        le = QLineEdit()
        le.setPlaceholderText(placeholder)
        if is_password:
            le.setEchoMode(QLineEdit.Password)
        le.setStyleSheet(
            "QLineEdit {"
            "background-color: rgba(255,255,255,0.04); color: #e8e5f8;"
            "border: 1px solid rgba(255,255,255,0.1); border-radius: 6px;"
            "padding: 7px 10px; font-size: 12px;"
            "}"
            "QLineEdit:focus { border-color: #6366f1; }"
        )
        return le

    def _primary_btn(self, text):
        btn = QPushButton(text)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setMinimumHeight(36)
        btn.setStyleSheet(
            "QPushButton {"
            "background-color: #6366f1; color: white; border: none;"
            "border-radius: 8px; font-size: 13px; font-weight: bold;"
            "}"
            "QPushButton:hover { background-color: #5558e3; }"
            "QPushButton:disabled { background: rgba(255,255,255,0.06);"
            " color: rgba(255,255,255,0.25); }"
        )
        return btn

    def _outline_btn(self, text):
        btn = QPushButton(text)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setMinimumHeight(32)
        btn.setStyleSheet(
            "QPushButton {"
            "background: transparent; color: rgba(255,255,255,0.6);"
            "border: 1px solid rgba(255,255,255,0.15); border-radius: 6px;"
            "font-size: 11px; padding: 4px 12px;"
            "}"
            "QPushButton:hover { color: white; border-color: rgba(255,255,255,0.3); }"
        )
        return btn

    # ── API page ──

    def _build_api_page(self):
        page = QWidget()
        page.setStyleSheet("background: transparent; border: none;")
        pl = QVBoxLayout(page)
        pl.setContentsMargins(24, 20, 24, 20)
        pl.setSpacing(14)

        # Status indicator row
        status_row = QHBoxLayout()
        self._api_status = QLabel("● 未配置")
        self._api_status.setStyleSheet(
            "color: rgba(255,255,255,0.3); font-size: 11px;"
            " background: transparent; border: none;")
        status_row.addWidget(self._api_status)
        status_row.addStretch()
        # Get key link
        get_key = QPushButton("获取 API Key →")
        get_key.setCursor(Qt.PointingHandCursor)
        get_key.setStyleSheet(
            "QPushButton { background: transparent; color: #6366f1;"
            "border: none; font-size: 11px; }"
            "QPushButton:hover { color: #a5b4fc; }")
        get_key.clicked.connect(
            lambda: __import__("webbrowser").open("https://platform.deepseek.com/api_keys"))
        status_row.addWidget(get_key)
        pl.addLayout(status_row)

        form = QFormLayout()
        form.setSpacing(10)

        self._api_key_input = self._input("sk-...", is_password=True)
        self._api_key_input.setText(self._settings.get("api_key", ""))
        self._api_key_input.textChanged.connect(lambda: self._update_api_status(""))
        form.addRow(self._label("API Key"), self._api_key_input)

        self._api_url_input = self._input()
        self._api_url_input.setText(self._settings.get("api_base_url", DEFAULTS["api_base_url"]))
        form.addRow(self._label("Base URL"), self._api_url_input)

        self._api_model_input = self._input()
        self._api_model_input.setText(self._settings.get("api_model", DEFAULTS["api_model"]))
        form.addRow(self._label("模型"), self._api_model_input)

        pl.addLayout(form)

        # Buttons row: test + save
        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        self._test_btn = self._outline_btn("测试连接")
        self._test_btn.clicked.connect(self._test_connection)
        btn_row.addWidget(self._test_btn)

        save_btn = self._primary_btn("保存")
        save_btn.setFixedWidth(100)
        save_btn.clicked.connect(self._save_api)
        btn_row.addWidget(save_btn)
        pl.addLayout(btn_row)

        pl.addStretch()

        # Init status
        self._update_api_status("")
        return page

    def _update_api_status(self, _text):
        key = self._api_key_input.text().strip()
        if key:
            self._api_status.setText("● 已填写")
            self._api_status.setStyleSheet(
                "color: #f59e0b; font-size: 11px; background: transparent; border: none;")
            self._test_btn.setEnabled(True)
        else:
            self._api_status.setText("● 未配置")
            self._api_status.setStyleSheet(
                "color: rgba(255,255,255,0.3); font-size: 11px;"
                " background: transparent; border: none;")
            self._test_btn.setEnabled(False)

    def _save_api(self):
        key = self._api_key_input.text().strip()
        self._settings["api_key"] = key
        self._settings["api_base_url"] = self._api_url_input.text().strip()
        self._settings["api_model"] = self._api_model_input.text().strip()
        save_settings(self._settings)

        if key:
            self._api_status.setText("● 已保存")
            self._api_status.setStyleSheet(
                "color: #22c55e; font-size: 11px; background: transparent; border: none;")
        else:
            self._api_status.setText("● 未配置")
            self._api_status.setStyleSheet(
                "color: rgba(255,255,255,0.3); font-size: 11px;"
                " background: transparent; border: none;")

    def _test_connection(self):
        key = self._api_key_input.text().strip()
        url = self._api_url_input.text().strip()
        if not key:
            return

        self._test_btn.setEnabled(False)
        self._test_btn.setText("测试中...")
        self._api_status.setText("● 检测中...")
        self._api_status.setStyleSheet(
            "color: #f59e0b; font-size: 11px; background: transparent; border: none;")

        def _test():
            import urllib.request, urllib.error
            try:
                req = urllib.request.Request(
                    f"{url}/v1/models",
                    headers={"Authorization": f"Bearer {key}"},
                )
                urllib.request.urlopen(req, timeout=10)
                ok = True
            except Exception:
                ok = False

            def _cb():
                self._test_btn.setEnabled(True)
                self._test_btn.setText("测试连接")
                if ok:
                    self._api_status.setText("● 连接成功")
                    self._api_status.setStyleSheet(
                        "color: #22c55e; font-size: 11px; background: transparent; border: none;")
                else:
                    self._api_status.setText("● 连接失败 — 请检查 Key 和 URL")
                    self._api_status.setStyleSheet(
                        "color: #ef4444; font-size: 11px; background: transparent; border: none;")
            # Must call UI updates from any thread — Qt will queue it
            _cb()

        threading.Thread(target=_test, daemon=True).start()

    # ── General page ──

    def _build_general_page(self):
        page = QWidget()
        page.setStyleSheet("background: transparent; border: none;")
        pl = QVBoxLayout(page)
        pl.setContentsMargins(24, 20, 24, 20)
        pl.setSpacing(16)

        desc = self._label("调整默认行为，新设置将在下次合成时生效。",
                           "rgba(255,255,255,0.35)")
        desc.setWordWrap(True)
        pl.addWidget(desc)

        form = QFormLayout()
        form.setSpacing(12)

        self._output_dir_input = self._input("默认: output/ 目录")
        self._output_dir_input.setText(self._settings.get("output_dir", ""))
        form.addRow(self._label("默认输出目录"), self._output_dir_input)

        self._auto_play_cb = QCheckBox("合成后自动播放")
        self._auto_play_cb.setChecked(self._settings.get("auto_play", True))
        self._auto_play_cb.setCursor(Qt.PointingHandCursor)
        self._auto_play_cb.setStyleSheet(
            "QCheckBox { color: rgba(255,255,255,0.7); font-size: 12px;"
            " background: transparent; border: none; spacing: 8px; }"
            "QCheckBox::indicator { width: 16px; height: 16px;"
            " border: 1px solid rgba(255,255,255,0.2); border-radius: 4px;"
            " background: transparent; }"
            "QCheckBox::indicator:checked { background: #6366f1; border-color: #6366f1; }"
        )
        form.addRow(self._label("播放"), self._auto_play_cb)

        self._seed_sp = QSpinBox()
        self._seed_sp.setRange(0, 99999)
        self._seed_sp.setValue(self._settings.get("default_seed", 42))
        self._seed_sp.setSpecialValueText("随机")
        self._seed_sp.setMinimumHeight(30)
        self._seed_sp.setCursor(Qt.PointingHandCursor)
        self._seed_sp.setStyleSheet(
            "QSpinBox {"
            "background-color: rgba(255,255,255,0.04); color: #e8e5f8;"
            "border: 1px solid rgba(255,255,255,0.1); border-radius: 6px;"
            "padding: 4px 8px; font-size: 12px;"
            "}"
            "QSpinBox:focus { border-color: #6366f1; }"
        )
        form.addRow(self._label("默认随机种子\n0 = 每次随机"), self._seed_sp)

        pl.addLayout(form)
        pl.addStretch()

        save_btn = self._primary_btn("保存设置")
        save_btn.clicked.connect(self._save_general)
        pl.addWidget(save_btn)

        return page

    def _save_general(self):
        self._settings["output_dir"] = self._output_dir_input.text().strip()
        self._settings["auto_play"] = self._auto_play_cb.isChecked()
        self._settings["default_seed"] = self._seed_sp.value()
        save_settings(self._settings)

    # ── About page ──

    def _build_about_page(self):
        page = QWidget()
        page.setStyleSheet("background: transparent; border: none;")
        pl = QVBoxLayout(page)
        pl.setContentsMargins(24, 20, 24, 20)
        pl.setSpacing(8)

        name = QLabel("Moka Studio")
        name.setStyleSheet(
            "color: #e8e5f8; font-size: 18px; font-weight: bold;"
            " background: transparent; border: none;")
        pl.addWidget(name)

        ver = QLabel("v2.0.0")
        ver.setStyleSheet(
            "color: #6366f1; font-size: 12px; font-weight: bold;"
            " background: transparent; border: none;")
        pl.addWidget(ver)

        desc = QLabel("AI 语音合成工作站 — 五引擎桌面应用")
        desc.setWordWrap(True)
        desc.setStyleSheet(
            "color: rgba(255,255,255,0.5); font-size: 12px;"
            " background: transparent; border: none;")
        pl.addWidget(desc)

        pl.addSpacing(12)

        tech = QLabel(
            "技术栈\n"
            "Python 3.10 · PySide 6 · PyTorch 2.5 · LangGraph\n"
            "RVC v2 · Edge-TTS · GPT-SoVITS · MOSS-TTS-Nano\n"
            "DeepSeek API · ChromaDB · FAISS · sounddevice"
        )
        tech.setWordWrap(True)
        tech.setStyleSheet(
            "color: rgba(255,255,255,0.3); font-size: 11px;"
            " background: rgba(255,255,255,0.02); border-radius: 8px;"
            " padding: 12px; border: none;")
        pl.addWidget(tech)

        pl.addSpacing(8)

        cr = QLabel("© 2026 Moka Studio. 仅供学习研究使用。")
        cr.setStyleSheet(
            "color: rgba(255,255,255,0.2); font-size: 10px;"
            " background: transparent; border: none;")
        pl.addWidget(cr)

        pl.addStretch()
        return page

    # ── dragging ──

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_pos is not None:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_pos = None
        super().mouseReleaseEvent(event)
