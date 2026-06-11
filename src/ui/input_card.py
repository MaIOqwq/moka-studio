"""Input card — text / audio-video mode switcher with waveform editor + GSV params."""
import os
from PySide6.QtWidgets import (
    QGroupBox, QVBoxLayout, QHBoxLayout, QWidget, QStackedWidget,
    QLabel, QRadioButton, QCheckBox, QPlainTextEdit, QPushButton,
    QButtonGroup, QComboBox, QSlider, QFrame, QDoubleSpinBox,
)
from PySide6.QtCore import Qt, Signal

from .waveform import WaveformEditor
from .dialogs import frameless_file_open


class InputCard(QGroupBox):
    file_selected = Signal(str)       # filepath or ""
    mode_changed = Signal(str)        # "text" or "audio"
    output_name_changed = Signal()    # trigger re-gen output name

    def __init__(self, tokens, tts_voices, parent=None):
        super().__init__("输入", parent)
        self._t = tokens
        self._tts_voices = tts_voices
        self._mode = "text"
        self._build()

    def _build(self):
        t = self._t
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 8, 0, 8)
        lay.setSpacing(6)

        # Mode selector
        mode_row = QHBoxLayout()
        self._mode_group = QButtonGroup(self)
        self._text_radio = QRadioButton("📝 文本")
        self._audio_radio = QRadioButton("🎵 音视频")

        for rb in [self._text_radio, self._audio_radio]:
            rb.setStyleSheet(
                f"background: transparent; border: none;"
                f" font-size: {t.font_size_md}pt; spacing: 4px;")
        self._text_radio.setChecked(True)
        self._mode_group.addButton(self._text_radio, 0)
        self._mode_group.addButton(self._audio_radio, 1)
        self._mode_group.idClicked.connect(self._on_mode_switch)

        mode_row.addWidget(self._text_radio)
        mode_row.addWidget(self._audio_radio)
        mode_row.addStretch()
        lay.addLayout(mode_row)

        # Separator
        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setStyleSheet(
            f"background: {t.color_border}; border: none; max-height: 1px;")
        lay.addWidget(sep)

        # Stacked widget
        self._stack = QStackedWidget()
        self._stack.setStyleSheet("background: transparent; border: none;")

        # ── Page 0: Text input ──
        text_page = QWidget()
        text_lay = QVBoxLayout(text_page)
        text_lay.setContentsMargins(0, 4, 0, 0)

        self._text_input = QPlainTextEdit()
        self._text_input.setPlaceholderText("输入要合成的文本...")
        self._text_input.setMaximumHeight(100)
        self._text_input.textChanged.connect(self.output_name_changed.emit)
        text_lay.addWidget(self._text_input)

        tts_row = QHBoxLayout()
        self._tts_lbl = QLabel("语音:")
        self._tts_lbl.setStyleSheet(
            f"color: {t.color_text_secondary}; background: transparent; border: none;")
        tts_row.addWidget(self._tts_lbl)
        self._tts_voice = QComboBox()
        self._tts_voice.addItems(self._tts_voices)
        tts_row.addWidget(self._tts_voice)

        self._speed_lbl = QLabel("语速:")
        self._speed_lbl.setStyleSheet(
            f"color: {t.color_text_secondary}; background: transparent; border: none;")
        tts_row.addWidget(self._speed_lbl)
        self._speed_slider = QSlider(Qt.Horizontal)
        self._speed_slider.setRange(-50, 100)
        self._speed_slider.setValue(0)
        tts_row.addWidget(self._speed_slider, 1)
        self._speed_label = QLabel("正常")
        self._speed_label.setFixedWidth(54)
        self._speed_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self._speed_label.setStyleSheet(
            f"color: {t.color_primary_dark}; background: transparent; border: none;"
            f" font-size: {t.font_size_md}pt; font-weight: bold;")
        self._speed_slider.valueChanged.connect(
            lambda v: self._speed_label.setText(
                f"{v:+d}%" if v != 0 else "正常"))
        tts_row.addWidget(self._speed_label)
        text_lay.addLayout(tts_row)

        self._stack.addWidget(text_page)

        # ── GSV normal params (hidden in RVC mode) ──
        self._gsv_params = QWidget()
        gsv_lay = QVBoxLayout(self._gsv_params)
        gsv_lay.setContentsMargins(0, 4, 0, 0)
        gsv_lay.setSpacing(4)
        gsv_lay.addWidget(self._gsv_sep())

        # 语种
        self._gsv_lang = self._add_gsv_combo(gsv_lay, "合成语种",
            ["中文", "英文", "日文", "中英混合", "日英混合", "多语种混合"], "中文")
        # 切分方式
        self._gsv_cut = self._add_gsv_combo(gsv_lay, "切分方式",
            ["不切", "凑四句一切", "凑50字一切", "按中文句号切", "按英文句号切", "按标点切"], "凑四句一切")
        # 语速
        self._gsv_speed = self._add_gsv_slider(gsv_lay, "语速", 50, 200, 100, "%d%%")
        # 每句停顿
        self._gsv_pause = self._add_gsv_spin(gsv_lay, "句间停顿(秒)", 0.0, 5.0, 0.3, 0.1)
        # 防止随机
        self._gsv_seed_cb = QCheckBox("固定种子，防止随机（更稳定但少变化）")
        self._gsv_seed_cb.setStyleSheet(
            f"background: transparent; border: none; font-size: {t.font_size_sm}pt;")
        self._gsv_seed_cb.setChecked(True)
        gsv_lay.addWidget(self._gsv_seed_cb)

        self._gsv_params.setVisible(False)
        text_lay.addWidget(self._gsv_params)

        # ── Page 1: Audio/video input ──
        audio_page = QWidget()
        audio_lay = QVBoxLayout(audio_page)
        audio_lay.setContentsMargins(0, 4, 0, 0)

        # Drop zone / file selector
        drop_row = QHBoxLayout()
        self._drop_label = QLabel("拖拽音频文件到此处，或点击浏览")
        self._drop_label.setAlignment(Qt.AlignCenter)
        self._drop_label.setMinimumHeight(40)
        self._drop_label.setStyleSheet(
            f"background-color: {t.color_surface_hover};"
            f" color: {t.color_text_muted}; border: 2px dashed {t.color_border};"
            f" border-radius: {t.radius_md}px; font-size: {t.font_size_sm}pt;")
        self._drop_label.mousePressEvent = lambda e: self._browse_file()
        drop_row.addWidget(self._drop_label, 1)

        browse_btn = QPushButton("浏览...")
        browse_btn.setCursor(Qt.PointingHandCursor)
        browse_btn.setStyleSheet(
            "QPushButton {"
            "background: rgba(255,255,255,0.06); color: rgba(255,255,255,0.7);"
            "border: 1px solid rgba(255,255,255,0.15); border-radius: 6px;"
            "padding: 6px 14px; font-size: 11px;"
            "}"
            "QPushButton:hover {"
            "color: white; border-color: rgba(255,255,255,0.35);"
            "background: rgba(255,255,255,0.1);"
            "}")
        browse_btn.clicked.connect(self._browse_file)
        drop_row.addWidget(browse_btn)
        audio_lay.addLayout(drop_row)

        # UVR checkbox
        self._uvr_check = QCheckBox("人声分离 (UVR) — 去 BGM / 背景音乐")
        self._uvr_check.setStyleSheet(
            f"background: transparent; border: none;"
            f" font-size: {t.font_size_sm}pt;")
        self._uvr_check.toggled.connect(self.output_name_changed.emit)
        audio_lay.addWidget(self._uvr_check)

        # Waveform editor
        self._waveform = WaveformEditor(t)
        self._waveform.start_time_changed.connect(
            lambda: self.output_name_changed.emit())
        self._waveform.end_time_changed.connect(
            lambda: self.output_name_changed.emit())
        audio_lay.addWidget(self._waveform)

        self._stack.addWidget(audio_page)
        lay.addWidget(self._stack, 1)

    def _on_mode_switch(self, idx):
        self._mode = "text" if idx == 0 else "audio"
        self._stack.setCurrentIndex(idx)
        self.mode_changed.emit(self._mode)

    def _browse_file(self):
        path, _ = frameless_file_open(
            self, "选择音频文件",
            "",
            "音频文件 (*.wav *.mp3 *.flac *.ogg *.m4a *.aac *.opus);;"
            "所有文件 (*.*)")
        if path:
            self.set_file(path)

    def set_file(self, path):
        if os.path.exists(path):
            basename = os.path.basename(path)
            if len(basename) > 28:
                basename = basename[:26] + "…"
            self._drop_label.setText(basename)
            self._drop_label.setStyleSheet(
                f"background-color: {self._t.color_surface_hover};"
                f" color: {self._t.color_text}; border: 2px solid {self._t.color_primary};"
                f" border-radius: {self._t.radius_md}px; font-weight: bold;")
            self._waveform.load(path)
            self.file_selected.emit(path)
            self.output_name_changed.emit()

    # ── Value getters ──

    @property
    def mode(self) -> str:
        return self._mode

    def get_text(self) -> str:
        return self._text_input.toPlainText().strip()

    def get_tts_voice(self) -> str:
        return self._tts_voice.currentText()

    def get_tts_speed(self) -> int:
        return self._speed_slider.value()

    def get_uvr_enabled(self) -> bool:
        return self._uvr_check.isChecked()

    # ── GSV param helpers ──

    def _gsv_sep(self):
        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setStyleSheet(
            f"background: {self._t.color_border}; border: none; max-height: 1px;")
        return sep

    def _add_gsv_combo(self, parent, label, values, default):
        row = QHBoxLayout()
        lbl = QLabel(label)
        lbl.setFixedWidth(96)
        lbl.setStyleSheet(
            f"color: {self._t.color_text_secondary}; background: transparent;"
            f" border: none; font-size: {self._t.font_size_sm}pt;")
        row.addWidget(lbl)
        combo = QComboBox()
        combo.addItems(values)
        combo.setCurrentText(default)
        combo.setMinimumHeight(28)
        combo.setStyleSheet(
            f"QComboBox {{"
            f"background-color: {self._t.color_surface};"
            f"color: {self._t.color_text};"
            f"border: 1px solid {self._t.color_border};"
            f"border-radius: {self._t.radius_sm}px;"
            f"padding: 2px 8px;"
            f"font-size: {self._t.font_size_sm}pt;"
            f"}}"
            f"QComboBox:hover {{ border-color: {self._t.color_primary}; }}"
            f"QComboBox QAbstractItemView {{"
            f"background-color: {self._t.color_surface};"
            f"color: {self._t.color_text};"
            f"selection-background-color: {self._t.color_primary};"
            f"selection-color: white;"
            f"border: 1px solid {self._t.color_border};"
            f"outline: none;"
            f"}}"
        )
        row.addWidget(combo, 1)
        parent.addLayout(row)
        return combo

    def _add_gsv_slider(self, parent, label, lo, hi, default, fmt):
        row = QHBoxLayout()
        lbl = QLabel(label)
        lbl.setFixedWidth(96)
        lbl.setStyleSheet(
            f"color: {self._t.color_text_secondary}; background: transparent;"
            f" border: none; font-size: {self._t.font_size_sm}pt;")
        row.addWidget(lbl)
        s = QSlider(Qt.Horizontal)
        s.setRange(lo, hi)
        s.setValue(default)
        row.addWidget(s, 1)
        val = QLabel()
        val.setFixedWidth(48)
        val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        val.setStyleSheet(
            f"color: {self._t.color_text}; background: transparent; border: none;")
        s.valueChanged.connect(lambda v: val.setText(fmt % v))
        val.setText(fmt % default)
        row.addWidget(val)
        parent.addLayout(row)
        return s

    def _add_gsv_spin(self, parent, label, lo, hi, default, step):
        row = QHBoxLayout()
        lbl = QLabel(label)
        lbl.setFixedWidth(96)
        lbl.setStyleSheet(
            f"color: {self._t.color_text_secondary}; background: transparent;"
            f" border: none; font-size: {self._t.font_size_sm}pt;")
        row.addWidget(lbl)
        spin = QDoubleSpinBox()
        spin.setRange(lo, hi)
        spin.setValue(default)
        spin.setSingleStep(step)
        spin.setDecimals(1)
        row.addWidget(spin, 1)
        parent.addLayout(row)
        return spin

    def set_engine(self, engine):
        """Show/hide elements based on engine mode."""
        if engine == "gsv":
            self._text_radio.setVisible(False)
            self._audio_radio.setVisible(False)
            self._stack.setCurrentIndex(0)
            for w in [self._tts_lbl, self._tts_voice, self._speed_lbl,
                       self._speed_slider, self._speed_label]:
                w.setVisible(False)
            self._gsv_params.setVisible(True)
            self._uvr_check.setVisible(False)
        elif engine == "tts":
            self._text_radio.setVisible(False)
            self._audio_radio.setVisible(False)
            self._stack.setCurrentIndex(0)
            self._mode = "text"
            self._gsv_params.setVisible(False)
            self._uvr_check.setVisible(False)
            self._tts_voice.setVisible(False)
            self._tts_lbl.setVisible(False)
            self._speed_lbl.setVisible(True)
            self._speed_slider.setVisible(True)
            self._speed_label.setVisible(True)
        elif engine == "moss":
            self._text_radio.setVisible(False)
            self._audio_radio.setVisible(False)
            self._stack.setCurrentIndex(0)
            self._mode = "text"
            for w in [self._tts_lbl, self._tts_voice, self._speed_lbl,
                       self._speed_slider, self._speed_label]:
                w.setVisible(False)
            self._gsv_params.setVisible(False)
            self._uvr_check.setVisible(False)
        else:
            self._text_radio.setVisible(True)
            self._audio_radio.setVisible(True)
            for w in [self._tts_lbl, self._tts_voice, self._speed_lbl,
                       self._speed_slider, self._speed_label]:
                w.setVisible(True)
            self._gsv_params.setVisible(False)
            self._uvr_check.setVisible(True)

    def get_gsv_params(self):
        """Return GSV normal parameters."""
        return {
            "text_language": self._gsv_lang.currentText(),
            "how_to_cut": self._gsv_cut.currentText(),
            "speed_factor": self._gsv_speed.value() / 100.0,
            "pause_sec": self._gsv_pause.value(),
            "fix_seed": self._gsv_seed_cb.isChecked(),
        }
