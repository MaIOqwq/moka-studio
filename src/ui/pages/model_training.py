"""Model Training page — RVC / GSV with AI and Manual modes."""
import os, sys
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QStackedWidget, QSplitter,
    QPushButton, QLabel, QGroupBox, QScrollArea, QFrame,
    QProgressBar, QLineEdit, QComboBox,
)
from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QPainterPath, QFont

from ..dialogs import frameless_dir_select, frameless_file_open, frameless_confirm
from ._shared import card_style, btn_primary, btn_outline, wrap_scroll, ModeToggle
_AGENT_HELPER = os.path.join(os.path.dirname(__file__), "..", "..", "training", "agent_helper.py")
_AGENT_HELPER = os.path.normpath(_AGENT_HELPER)
_PYTHON_EXE = os.path.join(os.path.dirname(sys.executable), "python.exe")
if not os.path.exists(_PYTHON_EXE):
    _PYTHON_EXE = sys.executable

def _run_tool_subprocess(tool_cmd, arg):
    """Run an agent tool in a subprocess to avoid GPU context clash."""
    import subprocess, json
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    proc = subprocess.run(
        [_PYTHON_EXE, "-u", _AGENT_HELPER, tool_cmd, arg],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=120, cwd=os.path.dirname(_AGENT_HELPER), env=env
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Agent tool '{tool_cmd}' failed: {proc.stderr or proc.stdout}")
    data = json.loads(proc.stdout.strip())
    if not data.get("success"):
        raise RuntimeError(data.get("error", "Unknown error"))
    return data["result"]

try:
    from training import TrainingWorker, GsvTrainingWorker
    _HAS_TRAINING = True
except ImportError:
    _HAS_TRAINING = False
    GsvTrainingWorker = None

try:
    from engine import RVC_DIR
except ImportError:
    RVC_DIR = ""

# ═══════════════════════════════════════════════
# _CurveWidget — real-time loss curve
# ═══════════════════════════════════════════════

class _CurveWidget(QWidget):
    """QPainter-based training loss curve. Supports single and dual curves."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._values = []       # primary curve (RVC loss / GSV GPT loss)
        self._values2 = []      # secondary curve (GSV SoVITS loss)
        self._show_dual = False
        self._label1 = "Loss"
        self._label2 = ""
        self._color1 = QColor("#6366f1")
        self._color2 = QColor("#22c55e")
        self.setMinimumHeight(180)
        self.setStyleSheet("background-color: #0d0d12; border: 1px solid #2a2850;"
                           " border-radius: 8px;")

    def set_dual(self, label1="GPT Loss", label2="SoVITS Loss"):
        self._show_dual = True
        self._label1 = label1
        self._label2 = label2

    def push(self, v1, v2=None):
        self._values.append(v1)
        if v2 is not None:
            self._values2.append(v2)
        self.update()

    def reset(self):
        self._values.clear()
        self._values2.clear()
        self.update()

    def paintEvent(self, event):
        if not self._values:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        mg = 40
        pw, ph = w - mg * 2, h - mg * 2

        # grid
        pen = QPen(QColor("#2a2850"))
        pen.setWidth(1)
        p.setPen(pen)
        for i in range(5):
            y = mg + ph * i / 4
            p.drawLine(int(mg), int(y), int(mg + pw), int(y))

        all_vals = self._values + self._values2
        vmin, vmax = min(all_vals), max(all_vals)
        if vmax == vmin:
            vmax = vmin + 1.0
        rg = vmax - vmin

        def to_pt(i, v):
            x = mg + pw * i / max(len(self._values) - 1, 1)
            y = mg + ph - ph * (v - vmin) / rg
            return x, y

        # draw curve(s)
        def draw_curve(vals, color, width=2):
            if len(vals) < 2:
                return
            path = QPainterPath()
            x0, y0 = to_pt(0, vals[0])
            path.moveTo(x0, y0)
            for i, v in enumerate(vals):
                x, y = to_pt(i, v)
                path.lineTo(x, y)
            pen2 = QPen(color)
            pen2.setWidth(width)
            p.setPen(pen2)
            p.drawPath(path)

        draw_curve(self._values, self._color1, 2)
        if self._show_dual and self._values2:
            draw_curve(self._values2, self._color2, 1.5)

        # legend
        p.setFont(QFont("Microsoft YaHei", 9))
        lx, ly = mg + 8, mg + 6
        p.setPen(self._color1)
        p.drawText(int(lx), int(ly), self._label1)
        if self._show_dual:
            lx += p.fontMetrics().horizontalAdvance(self._label1) + 16
            p.setPen(self._color2)
            p.drawText(int(lx), int(ly), self._label2)

        p.end()


# ═══════════════════════════════════════════════
# _AudioFileEntry — single file row with analysis
# ═══════════════════════════════════════════════

class _AudioFileEntry(QWidget):
    removed = Signal(object)

    def __init__(self, t, filepath, show_analysis=True, parent=None):
        super().__init__(parent)
        self._t = t
        self._path = filepath
        self._analyzed = False
        self._show_analysis = show_analysis
        self._build()

    def _build(self):
        t = self._t
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 4, 8, 4)
        lay.setSpacing(8)

        basename = os.path.basename(self._path)
        if len(basename) > 36:
            basename = basename[:33] + "…"

        name_lbl = QLabel(basename)
        name_lbl.setStyleSheet(
            f"color: {t.color_text}; background: transparent; border: none;"
            f"font-size: {t.font_size_md}pt;")
        lay.addWidget(name_lbl)

        lay.addStretch()

        self._status_icon = QLabel("⏳")
        self._status_icon.setStyleSheet("background: transparent; border: none; font-size: 10pt;")
        lay.addWidget(self._status_icon)

        self._detail = QLabel("等待分析")
        self._detail.setStyleSheet(
            f"color: {t.color_text_muted}; background: transparent; border: none;"
            f"font-size: {t.font_size_sm}pt;")
        lay.addWidget(self._detail)

        if not self._show_analysis:
            self._status_icon.hide()
            self._detail.hide()

        rm_btn = QPushButton("×")
        rm_btn.setFixedSize(20, 20)
        rm_btn.setCursor(Qt.PointingHandCursor)
        rm_btn.setStyleSheet(
            f"QPushButton {{ color: {t.color_text_muted}; background: transparent;"
            f"border: none; font-size: 14px; }}"
            f"QPushButton:hover {{ color: #ff5252; }}")
        rm_btn.clicked.connect(lambda: self.removed.emit(self))
        lay.addWidget(rm_btn)

    def set_result(self, status, detail):
        icons = {"pass": "✓", "fail": "✗", "warn": "⚠"}
        colors = {"pass": "#22c55e", "fail": "#ef4444", "warn": "#eab308"}
        self._status_icon.setText(icons.get(status, "?"))
        self._status_icon.setStyleSheet(
            f"color: {colors.get(status, 'gray')}; background: transparent;"
            f" border: none; font-size: 10pt; font-weight: bold;")
        self._detail.setText(detail)
        self._detail.setStyleSheet(
            f"color: {colors.get(status, self._t.color_text_muted)};"
            f" background: transparent; border: none; font-size: {self._t.font_size_sm}pt;")
        self._analyzed = True

    @property
    def path(self):
        return self._path

    @property
    def analyzed(self):
        return self._analyzed


# ═══════════════════════════════════════════════
# _ListFileEntry — GSV .list entry row
# ═══════════════════════════════════════════════

class _ListFileEntry(QWidget):
    removed = Signal(object)

    def __init__(self, t, audio_path, text_label, show_analysis=True, parent=None):
        super().__init__(parent)
        self._t = t
        self._audio_path = audio_path
        self._text = text_label
        self._analyzed = False
        self._show_analysis = show_analysis
        self._build()

    def _build(self):
        t = self._t
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 4, 8, 4)
        lay.setSpacing(8)

        basename = os.path.basename(self._audio_path)
        if len(basename) > 24:
            basename = basename[:21] + "…"

        name_lbl = QLabel(basename)
        name_lbl.setStyleSheet(
            f"color: {t.color_text}; background: transparent; border: none;"
            f"font-size: {t.font_size_md}pt;")
        lay.addWidget(name_lbl)

        text_preview = self._text[:18] + ("…" if len(self._text) > 18 else "")
        text_lbl = QLabel(f"「{text_preview}」")
        text_lbl.setStyleSheet(
            f"color: {t.color_text_secondary}; background: transparent; border: none;"
            f"font-size: {t.font_size_sm}pt;")
        lay.addWidget(text_lbl)

        lay.addStretch()

        self._status_icon = QLabel("⏳")
        self._status_icon.setStyleSheet("background: transparent; border: none; font-size: 10pt;")
        lay.addWidget(self._status_icon)

        self._detail = QLabel("等待分析")
        self._detail.setStyleSheet(
            f"color: {t.color_text_muted}; background: transparent; border: none;"
            f"font-size: {t.font_size_sm}pt;")
        lay.addWidget(self._detail)

        if not self._show_analysis:
            self._status_icon.hide()
            self._detail.hide()

        rm_btn = QPushButton("×")
        rm_btn.setFixedSize(20, 20)
        rm_btn.setCursor(Qt.PointingHandCursor)
        rm_btn.setStyleSheet(
            f"QPushButton {{ color: {t.color_text_muted}; background: transparent;"
            f"border: none; font-size: 14px; }}"
            f"QPushButton:hover {{ color: #ff5252; }}")
        rm_btn.clicked.connect(lambda: self.removed.emit(self))
        lay.addWidget(rm_btn)

    def set_result(self, status, detail):
        icons = {"pass": "✓", "fail": "✗", "warn": "⚠"}
        colors = {"pass": "#22c55e", "fail": "#ef4444", "warn": "#eab308"}
        self._status_icon.setText(icons.get(status, "?"))
        self._status_icon.setStyleSheet(
            f"color: {colors.get(status, 'gray')}; background: transparent;"
            f" border: none; font-size: 10pt; font-weight: bold;")
        self._detail.setText(detail)
        self._detail.setStyleSheet(
            f"color: {colors.get(status, self._t.color_text_muted)};"
            f" background: transparent; border: none; font-size: {self._t.font_size_sm}pt;")
        self._analyzed = True

    @property
    def path(self):
        return self._audio_path

    @property
    def text(self):
        return self._text

    @property
    def analyzed(self):
        return self._analyzed


# ═══════════════════════════════════════════════
# _OutputCard — right panel output
# ═══════════════════════════════════════════════

class _OutputCard(QWidget):
    play_clicked = Signal()
    save_clicked = Signal(str)    # path
    discard_clicked = Signal()
    synthesize_clicked = Signal(str)  # text

    def __init__(self, t, engine, mode="ai", parent=None):
        super().__init__(parent)
        self._t = t
        self._engine = engine     # "rvc" or "gsv"
        self._mode = mode         # "ai" or "manual"
        self._model_name = ""
        self._training_done = False
        self._preview_path = ""   # path to generated greeting WAV
        self._build()

    def _build(self):
        t = self._t
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # header
        hdr = QWidget()
        hdr.setStyleSheet(
            f"background-color: {t.color_surface};"
            f"border-bottom: 1px solid {t.color_border};")
        hdr.setFixedHeight(40)
        hdr_lay = QHBoxLayout(hdr)
        hdr_lay.setContentsMargins(12, 0, 12, 0)
        lbl = QLabel("训练输出")
        lbl.setStyleSheet(
            f"color: white; font-size: {t.font_size_lg}pt; font-weight: bold;"
            " background: transparent; border: none;")
        hdr_lay.addWidget(lbl)
        hdr_lay.addStretch()
        root.addWidget(hdr)

        # body
        body = QWidget()
        body.setStyleSheet(f"background-color: {t.color_bg};")
        body_lay = QVBoxLayout(body)
        body_lay.setContentsMargins(12, 12, 12, 12)
        body_lay.setSpacing(10)

        # empty state
        self._empty = QLabel("训练完成后\n此处将显示模型卡片")
        self._empty.setAlignment(Qt.AlignCenter)
        self._empty.setWordWrap(True)
        self._empty.setStyleSheet(
            f"color: {t.color_border_strong}; background: transparent;"
            f" border: 2px dashed {t.color_border}; border-radius: 8px;"
            f" padding: 40px 12px; font-size: {t.font_size_sm}pt;")
        body_lay.addWidget(self._empty)

        # model card (hidden until training done)
        self._card = self._build_card()
        self._card.hide()
        body_lay.addWidget(self._card)

        # save controls (hidden until training done)
        self._save_area = self._build_save_controls()
        self._save_area.hide()
        body_lay.addWidget(self._save_area)

        root.addWidget(body)

    def _build_card(self):
        t = self._t
        card = QWidget()
        card.setStyleSheet(card_style(t))
        card_lay = QVBoxLayout(card)
        card_lay.setContentsMargins(14, 12, 14, 14)
        card_lay.setSpacing(8)

        # name
        self._card_name = QLabel("")
        self._card_name.setStyleSheet(
            f"color: {t.color_text}; font-size: {t.font_size_xl}pt;"
            f"font-weight: bold; background: transparent; border: none;")
        card_lay.addWidget(self._card_name)

        # engine badge
        badges = {"rvc": ("RVC", "#6366f1"), "gsv": ("GSV", "#22c55e")}
        eng_text, eng_color = badges.get(self._engine, (self._engine.upper(), "#6366f1"))
        eng_lbl = QLabel(eng_text)
        eng_lbl.setStyleSheet(
            f"color: {eng_color}; background: rgba({','.join(str(int(eng_color[i:i+2], 16)) for i in range(1, 7, 2))},0.12);"
            f"border: 1px solid {eng_color}44; border-radius: 4px; padding: 2px 10px;"
            f"font-size: {t.font_size_xs}pt; font-weight: bold;")
        eng_lbl.setFixedHeight(20)
        card_lay.addWidget(eng_lbl)

        card_lay.addSpacing(4)

        if self._mode == "ai":
            # play greeting
            self._play_btn = QPushButton("▶ 你好啊，我是xxx")
            self._play_btn.setCursor(Qt.PointingHandCursor)
            self._play_btn.setStyleSheet(
                f"QPushButton {{"
                f"background-color: {t.color_primary_bg};"
                f"color: {t.color_primary_light}; border: 1px solid {t.color_primary}44;"
                f"border-radius: {t.radius_md}px; padding: 8px 14px;"
                f"font-size: {t.font_size_md}pt; font-weight: bold;"
                f"}}"
                f"QPushButton:hover {{"
                f"background-color: #2a2058; border-color: {t.color_primary}88;"
                f"}}")
            self._play_btn.clicked.connect(self.play_clicked.emit)
            card_lay.addWidget(self._play_btn)
        else:
            # text input
            self._text_input = QLineEdit()
            self._text_input.setPlaceholderText("输入合成文本...")
            self._text_input.setStyleSheet(
                f"background-color: {t.color_surface_hover};"
                f"color: {t.color_text}; border: 1px solid {t.color_border};"
                f"border-radius: {t.radius_sm}px; padding: 5px 8px;"
                f"font-size: {t.font_size_xs}pt;")
            card_lay.addWidget(self._text_input)

            # engine-specific mini params
            if self._engine == "gsv":
                # GSV params — match manual control page
                row1 = QHBoxLayout()
                row1.setSpacing(4)
                for lbl_text, vals, default in [
                    ("语种", ["中文","英文","日文","中英混合","日英混合","多语种混合"], "中文"),
                    ("切分", ["不切","凑四句一切","凑50字一切","按中文句号切","按英文句号切","按标点切"], "凑四句一切"),
                ]:
                    sub = QHBoxLayout()
                    lbl = QLabel(lbl_text)
                    lbl.setStyleSheet(
                        f"color: {t.color_text_muted}; background: transparent;"
                        f" border: none; font-size: {t.font_size_xs}pt;")
                    sub.addWidget(lbl)
                    cb = QComboBox()
                    cb.addItems(vals)
                    cb.setCurrentText(default)
                    cb.setMaximumHeight(22)
                    cb.setStyleSheet(
                        f"QComboBox {{"
                        f"background-color: {t.color_surface_hover};"
                        f"color: {t.color_text}; border: 1px solid {t.color_border};"
                        f"border-radius: {t.radius_sm}px; padding: 1px 4px;"
                        f"font-size: {t.font_size_xs}pt;"
                        f"}}"
                        f"QComboBox QAbstractItemView {{"
                        f"background-color: {t.color_surface}; color: {t.color_text};"
                        f"selection-background-color: {t.color_primary_bg};"
                        f"border: 1px solid {t.color_border};"
                        f"}}")
                    sub.addWidget(cb)
                    row1.addLayout(sub)
                card_lay.addLayout(row1)

                row2 = QHBoxLayout()
                row2.setSpacing(4)
                for lbl_text, vals, default in [
                    ("语速", ["50%","75%","100%","125%","150%","200%"], "100%"),
                    ("停顿", ["0s","0.1s","0.3s","0.5s","1.0s","2.0s"], "0.3s"),
                ]:
                    sub = QHBoxLayout()
                    lbl = QLabel(lbl_text)
                    lbl.setStyleSheet(
                        f"color: {t.color_text_muted}; background: transparent;"
                        f" border: none; font-size: {t.font_size_xs}pt;")
                    sub.addWidget(lbl)
                    cb = QComboBox()
                    cb.addItems(vals)
                    cb.setCurrentText(default)
                    cb.setMaximumHeight(22)
                    cb.setStyleSheet(
                        f"QComboBox {{"
                        f"background-color: {t.color_surface_hover};"
                        f"color: {t.color_text}; border: 1px solid {t.color_border};"
                        f"border-radius: {t.radius_sm}px; padding: 1px 4px;"
                        f"font-size: {t.font_size_xs}pt;"
                        f"}}"
                        f"QComboBox QAbstractItemView {{"
                        f"background-color: {t.color_surface}; color: {t.color_text};"
                        f"selection-background-color: {t.color_primary_bg};"
                        f"border: 1px solid {t.color_border};"
                        f"}}")
                    sub.addWidget(cb)
                    row2.addLayout(sub)
                card_lay.addLayout(row2)
            else:
                # RVC params
                params_row = QHBoxLayout()
                params_row.setSpacing(6)
                for lbl_text, vals, default in [
                    ("pitch", ["-12","-6","0","+6","+12"], "0"),
                    ("formant", ["-2","-1","0","+1","+2"], "0"),
                ]:
                    sub = QHBoxLayout()
                    lbl = QLabel(lbl_text)
                    lbl.setStyleSheet(
                        f"color: {t.color_text_muted}; background: transparent;"
                        f" border: none; font-size: {t.font_size_xs}pt;")
                    sub.addWidget(lbl)
                    cb = QComboBox()
                    cb.addItems(vals)
                    cb.setCurrentText(default)
                    cb.setMaximumHeight(24)
                    cb.setStyleSheet(
                        f"QComboBox {{"
                        f"background-color: {t.color_surface_hover};"
                        f"color: {t.color_text}; border: 1px solid {t.color_border};"
                        f"border-radius: {t.radius_sm}px; padding: 2px 6px;"
                        f"font-size: {t.font_size_xs}pt;"
                        f"}}"
                        f"QComboBox QAbstractItemView {{"
                        f"background-color: {t.color_surface}; color: {t.color_text};"
                        f"selection-background-color: {t.color_primary_bg};"
                        f"border: 1px solid {t.color_border};"
                        f"}}")
                    sub.addWidget(cb)
                    params_row.addLayout(sub)
                card_lay.addLayout(params_row)

            # synthesize + play
            btn_row = QHBoxLayout()
            btn_row.setSpacing(6)

            synth_btn = QPushButton("合成")
            synth_btn.setCursor(Qt.PointingHandCursor)
            synth_btn.setStyleSheet(btn_primary(t))
            synth_btn.setFixedHeight(30)
            synth_btn.clicked.connect(
                lambda: self.synthesize_clicked.emit(self._text_input.text()))
            btn_row.addWidget(synth_btn)

            play_btn = QPushButton("▶ 播放")
            play_btn.setCursor(Qt.PointingHandCursor)
            play_btn.setStyleSheet(
                f"QPushButton {{"
                f"background-color: {t.color_surface_hover};"
                f"color: {t.color_text_secondary}; border: 1px solid {t.color_border};"
                f"border-radius: {t.radius_md}px; padding: 6px 12px;"
                f"font-size: {t.font_size_sm}pt;"
                f"}}"
                f"QPushButton:hover {{ color: white; border-color: {t.color_border_strong}; }}")
            play_btn.clicked.connect(self.play_clicked.emit)
            btn_row.addWidget(play_btn)

            card_lay.addLayout(btn_row)

        return card

    def _build_save_controls(self):
        t = self._t
        area = QWidget()
        area.setStyleSheet("background: transparent; border: none;")
        lay = QVBoxLayout(area)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(6)

        if self._mode == "ai":
            self._save_btn = QPushButton("保存模型")
            self._save_btn.setCursor(Qt.PointingHandCursor)
            self._save_btn.setStyleSheet(btn_primary(t, t.color_success))
            self._save_btn.setFixedHeight(38)
            self._save_btn.clicked.connect(lambda: self.save_clicked.emit(
                f"models/{self._engine}/{self._model_name}"))
            lay.addWidget(self._save_btn)

            discard_btn = QPushButton("不保存，丢弃")
            discard_btn.setCursor(Qt.PointingHandCursor)
            discard_btn.setStyleSheet(btn_outline(t))
            discard_btn.clicked.connect(self.discard_clicked.emit)
            lay.addWidget(discard_btn)
        else:
            self._save_btn = QPushButton("保存模型...")
            self._save_btn.setCursor(Qt.PointingHandCursor)
            self._save_btn.setStyleSheet(btn_primary(t))
            self._save_btn.setFixedHeight(38)
            self._save_btn.clicked.connect(lambda: self.save_clicked.emit(""))
            lay.addWidget(self._save_btn)

        return area

    def show_result(self, model_name, preview_wav=""):
        self._model_name = model_name
        self._preview_path = preview_wav
        self._training_done = True

        self._empty.hide()
        self._card.show()
        self._save_area.show()

        self._card_name.setText(model_name)
        if self._mode == "ai":
            greeting = f"▶ 你好啊，我是{model_name}"
            self._play_btn.setText(greeting)
        else:
            self._save_btn.setText(f"保存 {model_name} 到...")

    def reset(self):
        self._training_done = False
        self._card.hide()
        self._save_area.hide()
        self._empty.show()


# ═══════════════════════════════════════════════
# _TrainingPanel — one engine (RVC or GSV)
# ═══════════════════════════════════════════════

TEMP_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "..", "temp")


class _TrainingPanel(QWidget):
    """Complete training panel for a single engine (RVC or GSV).

    Handles AI mode and Manual mode via stacked widgets.
    """

    log_signal = Signal(str)

    def __init__(self, t, engine, parent=None):
        super().__init__(parent)
        self._t = t
        self._engine = engine           # "rvc" or "gsv"
        self._mode = 0                  # 0=AI, 1=Manual
        self._model_name = ""
        self._file_entries = []         # _AudioFileEntry or _ListFileEntry
        self._training = False
        self._training_done = False
        self._train_step = 0
        self._worker = None             # TrainingWorker instance
        self._last_curve = None
        self._last_results = None
        self._list_file_path = ""       # GSV .list file path

        os.makedirs(TEMP_DIR, exist_ok=True)
        self._build()

    # ── build ──

    def _build(self):
        t = self._t
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # mode toggle
        toggle_row = QWidget()
        toggle_row.setStyleSheet(
            f"background-color: {t.color_bg}; border-bottom: 1px solid {t.color_border};")
        toggle_row.setFixedHeight(52)
        tl = QHBoxLayout(toggle_row)
        tl.setContentsMargins(20, 0, 20, 0)
        self._toggle = ModeToggle(t)
        self._toggle.toggled.connect(self._switch_mode)
        tl.addWidget(self._toggle)
        tl.addStretch()
        root.addWidget(toggle_row)

        # body: left (config/training) + right (output)
        splitter = QSplitter(Qt.Horizontal)
        splitter.setHandleWidth(1)
        splitter.setStyleSheet(f"QSplitter::handle {{ background-color: {t.color_border}; }}")

        self._left = self._build_left()
        splitter.addWidget(self._left)

        right = self._build_right()
        splitter.addWidget(right)

        splitter.setSizes([600, 340])
        root.addWidget(splitter, 1)

        # footer
        footer = QWidget()
        footer.setStyleSheet(f"background-color: {t.color_bg};")
        fl = QVBoxLayout(footer)
        fl.setContentsMargins(20, 0, 20, 10)
        fl.setSpacing(4)

        self._progress = QProgressBar()
        self._progress.setRange(0, 0)
        self._progress.hide()
        self._progress.setMaximumHeight(3)
        fl.addWidget(self._progress)

        self._status = QLabel("● 就绪")
        self._status.setStyleSheet(
            f"color: {t.color_text_muted}; font-size: {t.font_size_xs}pt;"
            " background: transparent; border: none;")
        fl.addWidget(self._status)

        root.addWidget(footer)

    def _build_left(self):
        t = self._t
        panel = QWidget()
        panel.setStyleSheet(f"background-color: {t.color_bg};")
        self._left_stack = QStackedWidget()
        self._left_stack.setStyleSheet("background: transparent; border: none;")

        # scroll wrapper
        self._ai_scroll = wrap_scroll(self._t,self._build_ai_mode())
        self._manual_scroll = wrap_scroll(self._t,self._build_manual_mode())

        self._left_stack.addWidget(self._ai_scroll)     # 0
        self._left_stack.addWidget(self._manual_scroll)  # 1

        lay = QVBoxLayout(panel)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self._left_stack)
        return panel

    def _build_right(self):
        t = self._t
        panel = QWidget()
        panel.setStyleSheet(f"background-color: {t.color_bg};")
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet(
            f"QScrollArea {{ background-color: {t.color_bg}; border: none; }}"
            f"QScrollBar:vertical {{ background: {t.color_bg}; width: 6px; }}"
            f"QScrollBar::handle:vertical {{ background: {t.color_border};"
            f" border-radius: 3px; min-height: 20px; }}"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }")

        self._output_card = _OutputCard(t, self._engine, "ai")
        self._output_card.play_clicked.connect(self._play_greeting)
        self._output_card.save_clicked.connect(self._on_save)
        self._output_card.discard_clicked.connect(self._on_discard)
        self._output_card.synthesize_clicked.connect(self._on_synthesize)
        scroll.setWidget(self._output_card)
        lay.addWidget(scroll)
        return panel

    # ── AI mode ──

    def _build_ai_mode(self):
        t = self._t
        page = QWidget()
        page.setStyleSheet(f"background-color: {t.color_bg};")
        lay = QVBoxLayout(page)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(14)

        # model name
        name_row = QHBoxLayout()
        name_lbl = QLabel("模型名称")
        name_lbl.setStyleSheet(
            f"color: {t.color_text_secondary}; background: transparent;"
            f" border: none; font-size: {t.font_size_md}pt;")
        name_row.addWidget(name_lbl)
        self._ai_name_input = QLineEdit()
        self._ai_name_input.setPlaceholderText("输入模型名称...")
        self._ai_name_input.setStyleSheet(
            f"background-color: {t.color_surface}; color: {t.color_text};"
            f"border: 1px solid {t.color_border};"
            f"border-radius: {t.radius_md}px; padding: 8px 12px;"
            f"font-size: {t.font_size_md}pt;")
        name_row.addWidget(self._ai_name_input, 1)
        lay.addLayout(name_row)

        # upload area
        lay.addWidget(self._build_upload_area("ai"))

        # analysis results container
        self._ai_files_container = QWidget()
        self._ai_files_container.setStyleSheet("background: transparent; border: none;")
        self._ai_files_layout = QVBoxLayout(self._ai_files_container)
        self._ai_files_layout.setContentsMargins(0, 0, 0, 0)
        self._ai_files_layout.setSpacing(2)
        lay.addWidget(self._ai_files_container)

        # risk summary
        self._ai_risk = self._build_risk_summary()
        self._ai_risk.hide()
        lay.addWidget(self._ai_risk)

        # train button
        self._ai_train_btn = QPushButton(
            f"开始训练 {'RVC' if self._engine == 'rvc' else 'GSV'} 模型")
        self._ai_train_btn.setCursor(Qt.PointingHandCursor)
        self._ai_train_btn.setMinimumHeight(44)
        self._ai_train_btn.setStyleSheet(btn_primary(
            t, t.color_success if self._engine == "gsv" else None))
        self._ai_train_btn.clicked.connect(self._start_ai_training)
        self._ai_train_btn.setEnabled(False)
        lay.addWidget(self._ai_train_btn)

        # curve
        self._ai_curve = _CurveWidget()
        if self._engine == "gsv":
            self._ai_curve.set_dual("GPT Loss", "SoVITS Loss")
        self._ai_curve.hide()
        lay.addWidget(self._ai_curve)

        # results panel (shown after training)
        self._ai_results = self._build_results_panel()
        self._ai_results.hide()
        lay.addWidget(self._ai_results)

        lay.addStretch()
        return page

    def _build_upload_area(self, mode):
        t = self._t
        area = QWidget()
        area.setStyleSheet(card_style(t))
        area_lay = QVBoxLayout(area)
        area_lay.setContentsMargins(16, 14, 16, 14)
        area_lay.setSpacing(8)

        if self._engine == "gsv":
            title = QLabel("导入 .list 标注文件 + 参考音频")
            desc_text = ("选择一个 .list 文件，格式为每行：音频路径|文本标注\n"
                         "音频文件应放在 .list 所在目录或其子目录下")
        else:
            title = QLabel("上传训练素材")
            desc_text = "拖拽音频文件到此处，或点击选择文件夹批量导入"

        title.setStyleSheet(
            f"color: {t.color_text}; font-size: {t.font_size_md}pt;"
            f"font-weight: bold; background: transparent; border: none;")
        area_lay.addWidget(title)

        desc = QLabel(desc_text)
        desc.setWordWrap(True)
        desc.setStyleSheet(
            f"color: {t.color_text_muted}; font-size: {t.font_size_xs}pt;"
            " background: transparent; border: none;")
        area_lay.addWidget(desc)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        import_btn = QPushButton(
            "选择 .list 文件..." if self._engine == "gsv" else "选择文件夹...")
        import_btn.setCursor(Qt.PointingHandCursor)
        import_btn.setStyleSheet(btn_outline(t))
        import_btn.clicked.connect(self._browse_files)
        btn_row.addWidget(import_btn)
        area_lay.addLayout(btn_row)

        return area

    def _build_risk_summary(self):
        t = self._t
        gb = QGroupBox("AI 分析汇总")
        gb.setStyleSheet(
            f"QGroupBox {{"
            f"background-color: {t.color_surface};"
            f"border: 1px solid #eab30844; border-radius: {t.radius_md}px;"
            f"margin-top: 8px; padding: 10px; padding-top: 20px;"
            f"font-weight: bold; font-size: {t.font_size_sm}pt; color: #eab308;"
            f"}}"
            f"QGroupBox::title {{"
            f"subcontrol-origin: margin; left: 10px; padding: 0 6px;"
            f"color: #eab308; background-color: {t.color_surface};"
            f"}}")
        lay = QVBoxLayout(gb)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(2)

        self._risk_content = QLabel("")
        self._risk_content.setWordWrap(True)
        self._risk_content.setStyleSheet(
            f"color: {t.color_text_secondary}; background: transparent;"
            f" border: none; font-size: {t.font_size_sm}pt;")
        lay.addWidget(self._risk_content)

        return gb

    def _build_results_panel(self):
        t = self._t
        gb = QGroupBox("训练结果")
        gb.setStyleSheet(
            f"QGroupBox {{"
            f"background-color: {t.color_surface};"
            f"border: 1px solid {t.color_primary}44; border-radius: {t.radius_md}px;"
            f"margin-top: 8px; padding: 10px; padding-top: 20px;"
            f"font-weight: bold; font-size: {t.font_size_md}pt; color: {t.color_primary};"
            f"}}"
            f"QGroupBox::title {{"
            f"subcontrol-origin: margin; left: 10px; padding: 0 6px;"
            f"color: {t.color_primary}; background-color: {t.color_surface};"
            f"}}")
        lay = QVBoxLayout(gb)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(6)

        self._results_params = QLabel("")
        self._results_params.setWordWrap(True)
        self._results_params.setStyleSheet(
            f"color: {t.color_text_secondary}; background: transparent;"
            f" border: none; font-size: {t.font_size_sm}pt;"
            f" font-family: {t.font_mono};")
        lay.addWidget(self._results_params)

        self._results_curve = QLabel("")
        self._results_curve.setWordWrap(True)
        self._results_curve.setStyleSheet(
            f"color: {t.color_text_secondary}; background: transparent;"
            f" border: none; font-size: {t.font_size_sm}pt;")
        lay.addWidget(self._results_curve)

        return gb

    # ── Manual mode ──

    def _build_manual_mode(self):
        t = self._t
        page = QWidget()
        page.setStyleSheet(f"background-color: {t.color_bg};")
        lay = QVBoxLayout(page)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(14)

        # model name
        name_row = QHBoxLayout()
        name_lbl = QLabel("模型名称")
        name_lbl.setStyleSheet(
            f"color: {t.color_text_secondary}; background: transparent;"
            f" border: none; font-size: {t.font_size_md}pt;")
        name_row.addWidget(name_lbl)
        self._man_name_input = QLineEdit()
        self._man_name_input.setPlaceholderText("输入模型名称...")
        self._man_name_input.setStyleSheet(
            f"background-color: {t.color_surface}; color: {t.color_text};"
            f"border: 1px solid {t.color_border};"
            f"border-radius: {t.radius_md}px; padding: 8px 12px;"
            f"font-size: {t.font_size_md}pt;")
        name_row.addWidget(self._man_name_input, 1)
        lay.addLayout(name_row)

        # upload area
        lay.addWidget(self._build_upload_area("manual"))

        # file entries
        self._man_files_container = QWidget()
        self._man_files_container.setStyleSheet("background: transparent; border: none;")
        self._man_files_layout = QVBoxLayout(self._man_files_container)
        self._man_files_layout.setContentsMargins(0, 0, 0, 0)
        self._man_files_layout.setSpacing(2)
        lay.addWidget(self._man_files_container)

        # manual params
        lay.addWidget(self._build_manual_params())

        # train button
        self._man_train_btn = QPushButton(
            f"开始训练 {'RVC' if self._engine == 'rvc' else 'GSV'} 模型")
        self._man_train_btn.setCursor(Qt.PointingHandCursor)
        self._man_train_btn.setMinimumHeight(44)
        self._man_train_btn.setStyleSheet(btn_primary(
            t, t.color_success if self._engine == "gsv" else None))
        self._man_train_btn.clicked.connect(self._start_manual_training)
        self._man_train_btn.setEnabled(False)
        lay.addWidget(self._man_train_btn)

        # curve
        self._man_curve = _CurveWidget()
        if self._engine == "gsv":
            self._man_curve.set_dual("GPT Loss", "SoVITS Loss")
        self._man_curve.hide()
        lay.addWidget(self._man_curve)

        # results panel (shown after training)
        self._man_results = self._build_results_panel()
        self._man_results.hide()
        lay.addWidget(self._man_results)

        lay.addStretch()
        return page

    def _build_manual_params(self):
        t = self._t
        gb = QGroupBox("训练参数")
        gb.setStyleSheet(
            f"QGroupBox {{"
            f"background-color: {t.color_surface};"
            f"border: 1px solid {t.color_border}; border-radius: {t.radius_md}px;"
            f"margin-top: 8px; padding: 10px; padding-top: 20px;"
            f"font-weight: bold; font-size: {t.font_size_sm}pt; color: {t.color_text_secondary};"
            f"}}"
            f"QGroupBox::title {{"
            f"subcontrol-origin: margin; left: 10px; padding: 0 6px;"
            f"color: {t.color_text_secondary}; background-color: {t.color_surface};"
            f"}}")

        if self._engine == "rvc":
            lay = QVBoxLayout(gb)
            lay.setContentsMargins(0, 4, 0, 0)
            lay.setSpacing(8)
            row = QHBoxLayout()
            row.setSpacing(12)
            for name, vals, default, attr_name in [
                ("训练轮数", ["100", "200", "300", "500", "1000"], "200", "_rvc_epochs"),
                ("批次大小", ["4", "8", "16", "32"], "8", "_rvc_bs"),
                ("保存频率", ["5", "10", "20", "50"], "10", "_rvc_save"),
            ]:
                sub = QHBoxLayout()
                lbl = QLabel(name)
                lbl.setStyleSheet(
                    f"color: {t.color_text_muted}; background: transparent;"
                    f" border: none; font-size: {t.font_size_xs}pt;")
                sub.addWidget(lbl)
                cb = QComboBox()
                cb.addItems(vals)
                cb.setCurrentText(default)
                cb.setMaximumHeight(26)
                cb.setStyleSheet(
                    f"QComboBox {{"
                    f"background-color: {t.color_surface_hover}; color: {t.color_text};"
                    f"border: 1px solid {t.color_border};"
                    f"border-radius: {t.radius_sm}px; padding: 3px 8px;"
                    f"font-size: {t.font_size_xs}pt;"
                    f"}}"
                    f"QComboBox QAbstractItemView {{"
                    f"background-color: {t.color_surface}; color: {t.color_text};"
                    f"selection-background-color: {t.color_primary_bg};"
                    f"border: 1px solid {t.color_border};"
                    f"}}")
                sub.addWidget(cb)
                row.addLayout(sub)
                setattr(self, attr_name, cb)
            lay.addLayout(row)
        else:
            lay = QVBoxLayout(gb)
            lay.setContentsMargins(0, 4, 0, 0)
            lay.setSpacing(8)
            row1 = QHBoxLayout()
            row1.setSpacing(12)
            for name, vals, default, attr_name in [
                ("GPT Epochs", ["8", "12", "15", "20", "25"], "15", "_gsv_gpt_epochs"),
                ("SoVITS Epochs", ["4", "8", "12", "16"], "8", "_gsv_sovits_epochs"),
            ]:
                sub = QHBoxLayout()
                lbl = QLabel(name)
                lbl.setStyleSheet(
                    f"color: {t.color_text_muted}; background: transparent;"
                    f" border: none; font-size: {t.font_size_xs}pt;")
                sub.addWidget(lbl)
                cb = QComboBox()
                cb.addItems(vals)
                cb.setCurrentText(default)
                cb.setMaximumHeight(26)
                cb.setStyleSheet(
                    f"QComboBox {{"
                    f"background-color: {t.color_surface_hover}; color: {t.color_text};"
                    f"border: 1px solid {t.color_border};"
                    f"border-radius: {t.radius_sm}px; padding: 3px 8px;"
                    f"font-size: {t.font_size_xs}pt;"
                    f"}}"
                    f"QComboBox QAbstractItemView {{"
                    f"background-color: {t.color_surface}; color: {t.color_text};"
                    f"selection-background-color: {t.color_primary_bg};"
                    f"border: 1px solid {t.color_border};"
                    f"}}")
                sub.addWidget(cb)
                row1.addLayout(sub)
                setattr(self, attr_name, cb)
            lay.addLayout(row1)
            row2 = QHBoxLayout()
            row2.setSpacing(12)
            for name, vals, default, attr_name in [
                ("学习率", ["0.00005", "0.0001", "0.0005", "0.001"], "0.0001", "_gsv_lr"),
                ("Batch Size", ["1", "2", "4"], "1", "_gsv_bs"),
            ]:
                sub = QHBoxLayout()
                lbl = QLabel(name)
                lbl.setStyleSheet(
                    f"color: {t.color_text_muted}; background: transparent;"
                    f" border: none; font-size: {t.font_size_xs}pt;")
                sub.addWidget(lbl)
                cb = QComboBox()
                cb.addItems(vals)
                cb.setCurrentText(default)
                cb.setMaximumHeight(26)
                cb.setStyleSheet(
                    f"QComboBox {{"
                    f"background-color: {t.color_surface_hover}; color: {t.color_text};"
                    f"border: 1px solid {t.color_border};"
                    f"border-radius: {t.radius_sm}px; padding: 3px 8px;"
                    f"font-size: {t.font_size_xs}pt;"
                    f"}}"
                    f"QComboBox QAbstractItemView {{"
                    f"background-color: {t.color_surface}; color: {t.color_text};"
                    f"selection-background-color: {t.color_primary_bg};"
                    f"border: 1px solid {t.color_border};"
                    f"}}")
                sub.addWidget(cb)
                row2.addLayout(sub)
                setattr(self, attr_name, cb)
            lay.addLayout(row2)

        return gb

    # ── mode switching ──

    def _switch_mode(self, idx):
        self._mode = idx
        self._left_stack.setCurrentIndex(idx)

        # rebuild output card for the mode
        new_card = _OutputCard(self._t, self._engine, "ai" if idx == 0 else "manual")
        new_card.play_clicked.connect(self._play_greeting)
        new_card.save_clicked.connect(self._on_save)
        new_card.discard_clicked.connect(self._on_discard)
        new_card.synthesize_clicked.connect(self._on_synthesize)

        old = self._output_card
        parent = old.parentWidget()
        lay = parent.layout()
        lay.replaceWidget(old, new_card)
        old.deleteLater()
        self._output_card = new_card

        self._check_train_ready()

    # ── file handling ──

    def _browse_files(self):
        if self._engine == "gsv":
            path, _ = frameless_file_open(
                self, "选择 .list 文件", os.path.expanduser("~"),
                "List 文件 (*.list *.txt);;所有文件 (*)")
            if path:
                self._load_list_file(path)
        else:
            path = frameless_dir_select(self, "选择训练音频文件夹")
            if path:
                self._load_audio_folder(path)

    def _load_audio_folder(self, folder):
        valid_ext = {".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aac"}
        files = []
        for f in sorted(os.listdir(folder)):
            if os.path.splitext(f)[1].lower() in valid_ext:
                files.append(os.path.join(folder, f))

        if not files:
            self._status.setText("● 未找到有效的音频文件")
            return

        if self._mode == 0:
            self._clear_entries(self._ai_files_layout)
            for fp in files:
                entry = _AudioFileEntry(self._t, fp)
                entry.removed.connect(self._remove_file_ai)
                self._ai_files_layout.addWidget(entry)
                self._file_entries.append(entry)
            self._run_analysis()
        else:
            self._clear_entries(self._man_files_layout)
            for fp in files:
                entry = _AudioFileEntry(self._t, fp, show_analysis=False)
                entry.removed.connect(self._remove_file_man)
                self._man_files_layout.addWidget(entry)
                self._file_entries.append(entry)
            self._check_train_ready()

        self._status.setText(f"● 已导入 {len(files)} 个音频文件")
        self.log_signal.emit(f"[{self._engine.upper()}] 导入 {len(files)} 个文件")

    def _load_list_file(self, list_path):
        self._list_file_path = list_path  # Save for training
        base_dir = os.path.dirname(list_path)
        entries = []
        try:
            with open(list_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#"):
                        continue
                    parts = line.split("|")
                    if len(parts) >= 2:
                        audio_rel = parts[0].strip()
                        text = parts[1].strip()
                        audio_full = os.path.join(base_dir, audio_rel)
                        if os.path.exists(audio_full):
                            entries.append((audio_full, text))
                        else:
                            self.log_signal.emit(
                                f"[GSV] ⚠ 音频文件不存在: {audio_rel}")
        except Exception as e:
            self._status.setText(f"● 读取 .list 文件失败: {e}")
            return

        if not entries:
            self._status.setText("● .list 文件中未找到有效条目")
            return

        layout = self._ai_files_layout if self._mode == 0 else self._man_files_layout
        self._clear_entries(layout)

        for fp, txt in entries:
            entry = _ListFileEntry(self._t, fp, txt,
                                   show_analysis=(self._mode == 0))
            entry.removed.connect(self._remove_file_ai if self._mode == 0 else self._remove_file_man)
            layout.addWidget(entry)
            self._file_entries.append(entry)

        if self._mode == 0:
            self._run_analysis()
        else:
            self._check_train_ready()

        self._status.setText(f"● 已导入 {len(entries)} 条 .list 条目")
        self.log_signal.emit(f"[GSV] 导入 {len(entries)} 条 .list 条目")

    def _clear_entries(self, layout):
        while layout.count():
            w = layout.takeAt(0)
            if w.widget():
                w.widget().deleteLater()
        self._file_entries.clear()

    def _remove_file_ai(self, entry):
        self._file_entries.remove(entry)
        self._ai_files_layout.removeWidget(entry)
        entry.deleteLater()
        self._update_risk_summary()
        self._check_train_ready()

    def _remove_file_man(self, entry):
        self._file_entries.remove(entry)
        self._man_files_layout.removeWidget(entry)
        entry.deleteLater()
        self._check_train_ready()

    # ── AI analysis ──

    def _run_analysis(self):
        self._status.setText("● AI 正在分析训练素材...")
        self.log_signal.emit(f"[{self._engine.upper()}] AI 开始分析素材...")
        QTimer.singleShot(100, self._show_per_file_results)
        threading.Thread(target=self._run_agent_analysis, daemon=True).start()

    def _show_per_file_results(self):
        if not self.isVisible():
            return
        for entry in self._file_entries:
            result, detail = self._analyze_file(entry.path)
            entry.set_result(result, detail)

        pass_count = sum(1 for e in self._file_entries if e.analyzed and
                         e._status_icon.text() == "✓")
        fail_count = sum(1 for e in self._file_entries if e.analyzed and
                         e._status_icon.text() == "✗")
        warn_count = sum(1 for e in self._file_entries if e.analyzed and
                          e._status_icon.text() == "⚠")

        summary = f"分析完成: ✓ {pass_count} 条合格"
        if warn_count:
            summary += f"  ⚠ {warn_count} 条警告"
        if fail_count:
            summary += f"  ✗ {fail_count} 条不合格"

        self.log_signal.emit(f"[{self._engine.upper()}] {summary}")
        self._status.setText(f"● {summary}")

        self._update_risk_summary()
        self._check_train_ready()

    def _run_agent_analysis(self):
        if not self._file_entries:
            return
        if self._engine == "gsv":
            parent_dir = getattr(self, '_list_file_path', '') or os.path.dirname(self._file_entries[0].path)
        else:
            parent_dir = os.path.commonpath([e.path for e in self._file_entries])
        if os.path.isfile(parent_dir):
            parent_dir = os.path.dirname(parent_dir)
        try:
            result = _run_tool_subprocess("analyze_audio", parent_dir)
            self.log_signal.emit(f"[{self._engine.upper()}] {result}")
            import re
            ep_match = re.search(r"epochs:\s*(\d+)", result)
            bs_match = re.search(r"batch_size:\s*(\d+)", result)
            se_match = re.search(r"save_every:\s*(\d+)", result)
            gpt_match = re.search(r"gpt_epochs:\s*(\d+)", result)
            sov_match = re.search(r"sovits_epochs:\s*(\d+)", result)
            lr_match = re.search(r"learning_rate:\s*([\d.]+)", result)
            self._agent_recs = {
                "epochs": int(ep_match.group(1)) if ep_match else 200,
                "batch_size": int(bs_match.group(1)) if bs_match else 8,
                "save_every": int(se_match.group(1)) if se_match else 10,
                "gpt_epochs": int(gpt_match.group(1)) if gpt_match else 15,
                "sovits_epochs": int(sov_match.group(1)) if sov_match else 8,
                "learning_rate": float(lr_match.group(1)) if lr_match else 0.0001,
            }
        except Exception as e:
            self.log_signal.emit(f"[{self._engine.upper()}] AI 分析失败: {e}")
            self._agent_recs = {}

    def _analyze_file(self, filepath):
        """Basic audio validation: format, duration, channels, sample rate."""
        try:
            import soundfile as sf
            info = sf.info(filepath)
        except Exception:
            return ("fail", "无法读取文件，格式可能不支持")

        if info.duration < 1.0:
            return ("warn", f"时长较短 ({info.duration:.1f}s)，建议 ≥2秒")
        elif info.duration > 300:
            return ("warn", f"时长较长 ({info.duration:.0f}s)，可能包含大量静音")
        if info.samplerate < 16000:
            return ("fail", f"采样率过低 ({info.samplerate}Hz)")
        if info.channels > 2:
            return ("warn", f"多声道 ({info.channels}ch)，将自动转单声道")

        dur_str = f"{info.duration:.1f}s" if info.duration < 60 else f"{info.duration/60:.1f}min"
        ch_str = "单声道" if info.channels == 1 else f"{info.channels}ch"
        return ("pass", f"合格 ({dur_str}, {info.samplerate/1000:.0f}kHz, {ch_str})")

    def _update_risk_summary(self):
        if self._mode != 0 or not self._file_entries:
            self._ai_risk.hide()
            return

        issues = []
        has_short = any(e.analyzed and "时长较短" in e._detail.text() for e in self._file_entries)
        has_long = any(e.analyzed and "时长较长" in e._detail.text() for e in self._file_entries)
        has_low_sr = any(e.analyzed and "采样率过低" in e._detail.text() for e in self._file_entries)
        has_multi = any(e.analyzed and "多声道" in e._detail.text() for e in self._file_entries)
        has_fail = any(e.analyzed and "无法读取" in e._detail.text() for e in self._file_entries)

        if has_short:
            issues.append("⚠ 部分音频时长过短 (<1s)，可能导致模型学习不充分")
        if has_long:
            issues.append("⚠ 部分音频时长过长 (>5min)，建议切分后训练")
        if has_low_sr:
            issues.append("✗ 部分音频采样率过低 (<16kHz)，无法用于训练")
        if has_multi:
            issues.append("⚠ 部分音频为多声道，训练时会自动转单声道")
        if has_fail:
            issues.append("✗ 部分文件无法读取，请检查格式")
        if not issues:
            issues.append("✓ 素材质量整体良好，预计训练效果较好")

        self._risk_content.setText("\n".join(issues))
        self._ai_risk.show()

    # ── train readiness ──

    def _check_train_ready(self):
        if self._mode == 0:
            name = self._ai_name_input.text().strip()
            btn = self._ai_train_btn
            ready = bool(name and self._file_entries and
                        all(e.analyzed for e in self._file_entries))
        else:
            name = self._man_name_input.text().strip()
            btn = self._man_train_btn
            ready = bool(name and self._file_entries)

        if self._engine == "gsv":
            # GSV: require name + .list file entries
            ready = bool(name and self._file_entries and not self._training)
            btn.setEnabled(ready)
            btn.setToolTip("" if ready else "请先输入模型名称并导入 .list 训练文件")
        else:
            btn.setEnabled(ready and not self._training)
            btn.setToolTip("")

    # ── training ──

    def _start_ai_training(self):
        self._model_name = self._ai_name_input.text().strip()
        curve = self._ai_curve
        btn = self._ai_train_btn
        results = self._ai_results
        self._do_train(curve, btn, results)

    def _start_manual_training(self):
        self._model_name = self._man_name_input.text().strip()
        curve = self._man_curve
        btn = self._man_train_btn
        self._do_train(curve, btn, self._man_results)

    def _do_train(self, curve, btn, results_panel):
        if not _HAS_TRAINING:
            self.log_signal.emit("[训练] 训练模块未安装，请检查 training worker")
            self._status.setText("● 训练模块未就绪")
            return

        if self._engine == "gsv":
            self._start_gsv_training(curve, btn, results_panel)
        else:
            self._start_rvc_training(curve, btn, results_panel)

    def _start_rvc_training(self, curve, btn, results_panel):
        # Collect audio files
        audio_files = [e.path for e in self._file_entries]
        if not audio_files:
            self._status.setText("● 未找到训练音频")
            return

        # Use a temp dir to avoid modifying original
        import tempfile
        audio_dir = tempfile.mkdtemp(prefix="rvc_train_")
        self._train_audio_dir = audio_dir
        for f in audio_files:
            dst = os.path.join(audio_dir, os.path.basename(f))
            try:
                os.link(f, dst)
            except Exception:
                import shutil
                shutil.copy2(f, dst)

        self._training = True
        self._training_done = False
        self._train_step = 0
        btn.setEnabled(False)
        curve.reset()
        curve.show()
        self._progress.show()
        self._progress.setRange(0, 100)
        self._progress.setValue(0)

        engine_name = self._engine.upper()
        self._status.setText(f"● {engine_name} 训练进行中...")
        self.log_signal.emit(f"[{engine_name}] 开始训练 {self._model_name}")
        self.log_signal.emit(f"[{engine_name}] 素材数量: {len(audio_files)}")
        if self._mode == 0:
            self.log_signal.emit(f"[{engine_name}] 模式: AI 自动调参")
        else:
            self.log_signal.emit(f"[{engine_name}] 模式: 手动参数")

        self._last_curve = curve
        self._last_results = results_panel

        # Build config
        agent_recs = getattr(self, '_agent_recs', {}) or {}
        epochs = agent_recs.get("epochs", 200)
        batch_size = agent_recs.get("batch_size", 8)
        save_every = agent_recs.get("save_every", 10)
        if self._mode == 1:
            epochs = int(self._rvc_epochs.currentText())
            batch_size = int(self._rvc_bs.currentText())
            save_every = int(self._rvc_save.currentText())

        config = {
            "model_name": self._model_name,
            "audio_dir": audio_dir,
            "sample_rate": "48k",
            "version": "v2",
            "f0_method": "rmvpe",
            "epochs": epochs,
            "batch_size": batch_size,
            "save_every": save_every,
            "pretrained_g": "",
            "pretrained_d": "",
        }

        self._worker = TrainingWorker(config)
        self._worker.stage_changed.connect(self._on_worker_stage)
        self._worker.log_message.connect(self._on_worker_log)
        self._worker.progress.connect(self._on_worker_progress)
        self._worker.loss_update.connect(self._on_worker_loss)
        self._worker.finished.connect(self._on_worker_done)
        self._worker.error_occurred.connect(self._on_worker_error)
        self._worker.start()

    def _start_gsv_training(self, curve, btn, results_panel):
        """GSV training: audio files are already on disk, referenced by .list."""
        if not self._file_entries:
            self._status.setText("● 未找到训练条目")
            return

        # For GSV, collect original paths and list file path
        list_file = getattr(self, '_list_file_path', '')
        if not list_file:
            self._status.setText("● 未找到 .list 文件")
            return

        audio_dir = os.path.dirname(list_file)

        self._training = True
        self._training_done = False
        self._train_step = 0
        btn.setEnabled(False)
        curve.reset()
        curve.show()
        self._progress.show()
        self._progress.setRange(0, 100)
        self._progress.setValue(0)

        engine_name = self._engine.upper()
        self._status.setText(f"● {engine_name} 双阶段训练进行中...")
        self.log_signal.emit(f"[{engine_name}] 开始训练 {self._model_name}")
        self.log_signal.emit(f"[{engine_name}] 素材条目: {len(self._file_entries)}")
        self.log_signal.emit(f"[{engine_name}] 模式: {'AI 自动' if self._mode == 0 else '手动参数'}")

        self._last_curve = curve
        self._last_results = results_panel

        # Collect GSV-specific params
        if self._mode == 1:
            # Manual mode: read from combos
            # Find the manual mode combos (they're on _man_params_layout or similar)
            gpt_epochs = 15
            sovits_epochs = 8
            batch_size = 1
            learning_rate = 0.0001
            # Try to read from the actual combo boxes
            try:
                gpt_epochs = int(self._gsv_gpt_epochs.currentText())
            except Exception:
                pass
            try:
                sovits_epochs = int(self._gsv_sovits_epochs.currentText())
            except Exception:
                pass
            try:
                batch_size = int(self._gsv_bs.currentText())
            except Exception:
                pass
            try:
                learning_rate = float(self._gsv_lr.currentText())
            except Exception:
                pass
        else:
            # AI mode: use agent recommendations or defaults
            agent_recs = getattr(self, '_agent_recs', {}) or {}
            gpt_epochs = agent_recs.get("gpt_epochs", 15)
            sovits_epochs = agent_recs.get("sovits_epochs", 8)
            batch_size = agent_recs.get("batch_size", 1)
            learning_rate = agent_recs.get("learning_rate", 0.0001)

        config = {
            "model_name": self._model_name,
            "list_file": list_file,
            "audio_dir": audio_dir,
            "gpt_epochs": gpt_epochs,
            "sovits_epochs": sovits_epochs,
            "batch_size": batch_size,
            "learning_rate": learning_rate,
        }

        self._worker = GsvTrainingWorker(config)
        self._worker.stage_changed.connect(self._on_worker_stage)
        self._worker.log_message.connect(self._on_worker_log)
        self._worker.progress.connect(self._on_worker_progress)
        self._worker.loss_update.connect(self._on_worker_loss)
        self._worker.finished.connect(self._on_worker_done)
        self._worker.error_occurred.connect(self._on_worker_error)
        self._worker.start()

    def _on_worker_stage(self, stage):
        engine_name = self._engine.upper()
        if self._engine == "gsv":
            stage_map = {
                "预处理": f"● {engine_name} 预处理 — BERT + HuBERT + 语义提取",
                "S1 训练": f"● {engine_name} S1 GPT 训练中...",
                "S2 训练": f"● {engine_name} S2 SoVITS 训练中...",
                "打包模型": f"● {engine_name} 打包模型中...",
            }
        else:
            stage_map = {
                "预处理": f"● {engine_name} 预处理中 — 切片 + 重采样",
                "提取F0": f"● {engine_name} 提取 F0 中...",
                "提取特征": f"● {engine_name} 提取 HuBERT 特征中...",
                "训练中": f"● {engine_name} 模型训练中...",
                "构建索引": f"● {engine_name} 构建 FAISS 索引中...",
            }
        self._status.setText(stage_map.get(stage, f"● {stage}"))
        self._progress.setValue(0)

    def _on_worker_log(self, msg):
        self.log_signal.emit(f"[{self._engine.upper()}] {msg}")

    def _on_worker_progress(self, pct):
        self._progress.setValue(pct)

    def _on_worker_loss(self, g_loss, d_loss):
        if self._last_curve:
            self._last_curve.push(g_loss, d_loss)

    def _on_worker_done(self, result):
        self._training = False
        self._training_done = True
        self._progress.hide()
        self._progress.setRange(0, 0)

        engine_name = self._engine.upper()
        model_name = result["model_name"]

        self.log_signal.emit(f"[{engine_name}] 训练完成")

        if self._engine == "gsv":
            model_dir = result.get("model_dir", "")
            self.log_signal.emit(f"[{engine_name}] 模型目录: {model_dir}")

            if self._last_results:
                cfg = self._worker._cfg if self._worker else {}
                gpt_ep = cfg.get("gpt_epochs", "?")
                sovits_ep = cfg.get("sovits_epochs", "?")
                bs = cfg.get("batch_size", "?")
                summary = (f"GPT 轮数: {gpt_ep}\nSoVITS 轮数: {sovits_ep}\n"
                          f"批次大小: {bs}\n采样率: 32k / v2ProPlus")
                self._results_params.setText(summary)
                self._last_results.show()
                threading.Thread(target=self._run_loss_analysis,
                               args=(model_name,), daemon=True).start()

            self._status.setText(f"● {engine_name} 训练完成")
            self._output_card.show_result(model_name)
            self._cleanup_train_dir()
        else:
            pth_path = result.get("pth_path", "")
            index_path = result.get("index_path", "")

            self.log_signal.emit(f"[{engine_name}] 模型: {pth_path}")
            self.log_signal.emit(f"[{engine_name}] 索引: {index_path}")

            if self._last_results:
                cfg = self._worker._cfg if self._worker else {}
                epochs = cfg.get("epochs", "?")
                bs = cfg.get("batch_size", "?")
                se = cfg.get("save_every", "?")
                summary = (f"训练轮数: {epochs}\n批次大小: {bs}\n"
                          f"保存频率: {se}\n采样率: 48k / v2")
                self._results_params.setText(summary)
                self._last_results.show()
                threading.Thread(target=self._run_loss_analysis,
                               args=(model_name,), daemon=True).start()

            self._status.setText(f"● {engine_name} 训练完成")

            try:
                from engine import register_voice
                vname = f"{model_name} (自训练)"
                idx_rel = os.path.relpath(index_path, RVC_DIR) if RVC_DIR else index_path
                pth_name = os.path.basename(pth_path)
                register_voice(vname, pth_name, idx_rel)
                self.log_signal.emit(f"[{engine_name}] 音色已注册: {vname}")
            except Exception as e:
                self.log_signal.emit(f"[{engine_name}] 注册音色失败: {e}")

            self._output_card.show_result(model_name)
            self._cleanup_train_dir()

        # Re-enable train button
        if self._mode == 0:
            self._ai_train_btn.setEnabled(True)
        else:
            self._man_train_btn.setEnabled(True)

    def _on_worker_error(self, err_msg):
        self._training = False
        self._progress.hide()
        self._progress.setRange(0, 0)

        engine_name = self._engine.upper()
        self._status.setText(f"● {engine_name} 训练失败")
        self.log_signal.emit(f"[{engine_name}] 训练错误: {err_msg}")

        # Agent diagnoses the error
        threading.Thread(target=self._run_error_diagnosis,
                         args=(err_msg,), daemon=True).start()

        # Re-enable train button
        if self._mode == 0:
            self._ai_train_btn.setEnabled(True)
        else:
            self._man_train_btn.setEnabled(True)

        self._worker = None

        # Clean up training temp directory
        self._cleanup_train_dir()

    def _run_loss_analysis(self, model_name):
        """Run real loss curve analysis via get_training_loss tool."""
        try:
            result = _run_tool_subprocess("get_loss", model_name)
            self.log_signal.emit(f"[{self._engine.upper()}] {result}")
            text = result if result else "训练日志已清理，无法分析曲线"
            if hasattr(self, '_results_curve'):
                self._results_curve.setText(text)
        except Exception as e:
            self.log_signal.emit(f"[{self._engine.upper()}] 曲线分析失败: {e}")

    def _run_error_diagnosis(self, err_msg):
        """Let the LLM agent diagnose training errors."""
        from agent.graph import run_agent
        try:
            engine_label = "GSV" if self._engine == "gsv" else "RVC"
            prompt = (
                f"{engine_label}训练失败，错误信息: {err_msg}\n\n"
                "请诊断这个错误并给出修复建议。用中文回复，简洁直接。"
            )
            result = run_agent(prompt)
            diag = result.get("result", "")
            if diag:
                self.log_signal.emit(f"[{self._engine.upper()}] 💡 诊断: {diag}")
        except Exception:
            pass  # Diagnosis is best-effort, never block the UI

    def _cleanup_train_dir(self):
        if hasattr(self, '_train_audio_dir') and self._train_audio_dir:
            import shutil
            try:
                shutil.rmtree(self._train_audio_dir, ignore_errors=True)
            except Exception:
                pass
            self._train_audio_dir = None

    # ── output actions ──

    def _play_greeting(self):
        self.log_signal.emit(
            f"[{self._engine.upper()}] 播放: 你好啊，我是{self._output_card._model_name}")

    def _on_save(self, default_path):
        if not default_path:
            # manual mode — user picks path
            path = frameless_dir_select(self, "选择保存路径",
                                        os.path.join(TEMP_DIR, self._model_name))
            if not path:
                return
        else:
            path = default_path

        self.log_signal.emit(
            f"[{self._engine.upper()}] 模型保存至: {path}")
        self._status.setText(f"● 模型已保存至 {path}")
        self._output_card.reset()

    def _on_discard(self):
        ok = frameless_confirm(
            self, "丢弃模型",
            f"确定要丢弃 {self._model_name} 吗？\n临时文件将被清理。")
        if ok:
            self.log_signal.emit(
                f"[{self._engine.upper()}] 模型已丢弃: {self._model_name}")
            self._status.setText("● 模型已丢弃")
            self._output_card.reset()
            self._curve.reset()
            self._curve.hide()
            if self._ai_results:
                self._ai_results.hide()

    def _on_synthesize(self, text):
        if not text.strip():
            return
        self.log_signal.emit(
            f"[{self._engine.upper()}] 合成: {text[:50]}...")

    # ── theme refresh ──

    def refresh_theme(self, tokens):
        self._t = tokens


# ═══════════════════════════════════════════════
# ModelTraining — top-level page
# ═══════════════════════════════════════════════

class ModelTraining(QWidget):
    """Training page with RVC / GSV sub-tabs, each with AI + Manual modes."""

    log_signal = Signal(str)

    def __init__(self, tokens, parent=None):
        super().__init__(parent)
        self._t = tokens
        self._build()

    def _build(self):
        t = self._t
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        from ..engine_status_banner import EngineStatusBanner
        self._engine_banner = EngineStatusBanner(["rvc", "gsv"])
        self._engine_banner.setup_requested.connect(self._on_engine_setup)
        root.addWidget(self._engine_banner)

        # header
        hdr = QWidget()
        hdr.setStyleSheet(
            f"background-color: {t.color_bg}; border-bottom: 1px solid {t.color_border};")
        hdr.setFixedHeight(56)
        hdr_lay = QHBoxLayout(hdr)
        hdr_lay.setContentsMargins(20, 0, 20, 0)
        title = QLabel("模型训练")
        title.setStyleSheet(
            "color: white; font-size: 16px; font-weight: bold;"
            " background: transparent; border: none;")
        hdr_lay.addWidget(title)
        sub = QLabel("训练 RVC 音色转换模型 / 微调 GPT-SoVITS 克隆模型")
        sub.setStyleSheet(
            f"color: {t.color_text_muted}; font-size: {t.font_size_xs}pt;"
            " background: transparent; border: none;")
        hdr_lay.addWidget(sub)
        hdr_lay.addStretch()
        root.addWidget(hdr)

        # sub-tab bar
        sub_tabs = QWidget()
        sub_tabs.setStyleSheet(
            f"background-color: {t.color_bg}; border-bottom: 1px solid {t.color_border};")
        sub_tabs.setFixedHeight(44)
        sub_lay = QHBoxLayout(sub_tabs)
        sub_lay.setContentsMargins(20, 0, 20, 0)
        sub_lay.setSpacing(0)

        self._rvc_tab = QPushButton("RVC 训练")
        self._gsv_tab = QPushButton("GSV 微调")
        self._rvc_tab.setCursor(Qt.PointingHandCursor)
        self._gsv_tab.setCursor(Qt.PointingHandCursor)
        self._rvc_tab.setFixedHeight(44)
        self._gsv_tab.setFixedHeight(44)

        self._rvc_tab.clicked.connect(lambda: self._switch_sub_tab(0))
        self._gsv_tab.clicked.connect(lambda: self._switch_sub_tab(1))

        sub_lay.addWidget(self._rvc_tab)
        sub_lay.addWidget(self._gsv_tab)
        sub_lay.addStretch()
        root.addWidget(sub_tabs)

        # stacked panels
        self._stack = QStackedWidget()
        self._stack.setStyleSheet("background: transparent; border: none;")

        self._rvc_panel = _TrainingPanel(t, "rvc")
        self._gsv_panel = _TrainingPanel(t, "gsv")

        self._rvc_panel.log_signal.connect(self.log_signal.emit)
        self._gsv_panel.log_signal.connect(self.log_signal.emit)

        self._stack.addWidget(self._rvc_panel)  # 0
        self._stack.addWidget(self._gsv_panel)  # 1

        root.addWidget(self._stack, 1)
        self._switch_sub_tab(0)

    def _switch_sub_tab(self, idx):
        t = self._t
        self._stack.setCurrentIndex(idx)
        active = (
            f"QPushButton {{"
            f"color: {t.color_text}; background: transparent; border: none;"
            f"border-bottom: 2px solid {t.color_primary};"
            f"font-size: {t.font_size_md}pt; font-weight: bold;"
            f"padding: 0 {t.spacing_lg}px;"
            f"}}"
        )
        inactive = (
            f"QPushButton {{"
            f"color: {t.color_text_muted}; background: transparent; border: none;"
            f"border-bottom: 2px solid transparent;"
            f"font-size: {t.font_size_md}pt;"
            f"padding: 0 {t.spacing_lg}px;"
            "}"
            f"QPushButton:hover {{ color: {t.color_text}; }}"
        )
        self._rvc_tab.setStyleSheet(active if idx == 0 else inactive)
        self._gsv_tab.setStyleSheet(active if idx == 1 else inactive)

    def showEvent(self, event):
        super().showEvent(event)
        self._engine_banner.check()

    def _on_engine_setup(self, engine_id):
        from ..engine_setup_dialog import EngineSetupDialog
        from engines import EngineRegistry
        engine = EngineRegistry.get(engine_id)
        ok, missing, hints = engine.check_dependencies()
        if not ok:
            dlg = EngineSetupDialog(engine_id, engine.display_name, missing, hints, self)
            if dlg.exec():
                self._engine_banner.check()

    def refresh_theme(self, tokens):
        self._t = tokens
        self._rvc_panel.refresh_theme(tokens)
        self._gsv_panel.refresh_theme(tokens)
