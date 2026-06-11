"""Manual Control page — hands-on voice synthesis with full parameter control."""
import os
import threading
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QSplitter,
    QPushButton, QProgressBar, QLabel,
    QScrollArea, QFrame, QRadioButton, QButtonGroup,
    QGroupBox, QGraphicsDropShadowEffect, QComboBox,
    QSlider, QSpinBox, QDoubleSpinBox, QStackedWidget,
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor

from ..voice_card import VoiceCardWidget
from ..moss_file_browser import MossFileBrowser
from ..input_card import InputCard
from ..advanced_card import AdvancedCard
from ..output_card import OutputCard
from ..log_panel import LogPanel
from ..infobar import InfoBar

from engine import F0_METHODS, TTS_VOICES, PROJECT_ROOT, run_conversion, tts_to_wav
from gsv_engine import run_gsv
from engines import EngineRegistry


class ManualControl(QWidget):
    """Manual synthesis — full control over engine, voice, and parameters."""
    _log_signal = Signal(str)
    _status_signal = Signal(str, str)
    _done_signal = Signal(str)
    play_requested = Signal(str)

    def __init__(self, tokens, parent=None):
        super().__init__(parent)
        self._t = tokens
        self._busy = False
        self._last_output = None
        self._start_time = ""
        self._end_time = ""
        self._engine = "tts"  # default TTS
        self._gsv_models = EngineRegistry.get("gsv").get_voices()

        self._log_signal.connect(self._append_log)
        self._status_signal.connect(self._update_status)
        self._done_signal.connect(self._on_conversion_done)

        self._build_ui()
        self._wire_signals()
        self._on_engine_switch(0)  # init with TTS
        self._gen_output_name()

    def _build_ui(self):
        t = self._t
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        splitter = QSplitter(Qt.Horizontal)
        splitter.setHandleWidth(1)
        splitter.setStyleSheet(
            f"QSplitter::handle {{ background-color: {t.color_border}; }}")

        # Left panel — stacked: voice cards (TTS/RVC/GSV) or file browser (MOSS)
        self._left_stack = QStackedWidget()
        self._left_stack.setFixedWidth(t.sidebar_width)
        self._left_stack.setStyleSheet("background-color: #0d0d12;")
        self._voice_card = VoiceCardWidget(EngineRegistry.get("rvc").get_voices(), t)
        self._left_stack.addWidget(self._voice_card)  # index 0
        self._moss_browser = MossFileBrowser(t)
        self._left_stack.addWidget(self._moss_browser)  # index 1
        splitter.addWidget(self._left_stack)

        center = self._build_workspace(t)
        splitter.addWidget(center)

        right = self._build_sidebar_right(t)
        splitter.addWidget(right)

        splitter.setSizes([t.sidebar_width, 740, t.history_width])
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setStretchFactor(2, 0)
        root.addWidget(splitter, 1)

    def _build_sidebar_right(self, t):
        panel = QWidget()
        panel.setStyleSheet("background-color: #0d0d12;")
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        hdr = QWidget()
        hdr.setStyleSheet(
            f"background-color: #0d0d12; border-bottom: 1px solid {t.color_border};")
        hdr_lay = QHBoxLayout(hdr)
        hdr_lay.setContentsMargins(12, 0, 12, 0)
        lbl = QLabel("HISTORY")
        lbl.setStyleSheet(
            "color: white; font-size: 13px; font-weight: bold;"
            " background: transparent; border: none;")
        hdr_lay.addWidget(lbl)
        hdr_lay.addStretch()
        hdr.setFixedHeight(50)
        lay.addWidget(hdr)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet(
            "QScrollArea { background-color: #0d0d12; border: none; }"
            f"QScrollBar:vertical {{ background: #0d0d12; width: 6px; }}"
            f"QScrollBar::handle:vertical {{ background: {t.color_border};"
            f" border-radius: 3px; min-height: 20px; }}"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }")

        self._history_inner = QWidget()
        self._history_inner.setStyleSheet("background-color: #0d0d12;")
        self._history_layout = QVBoxLayout(self._history_inner)
        self._history_layout.setContentsMargins(8, 6, 8, 6)
        self._history_layout.setSpacing(4)
        self._history_empty = QLabel("暂无生成记录")
        self._history_empty.setAlignment(Qt.AlignCenter)
        self._history_empty.setStyleSheet(
            "color: rgba(255,255,255,0.18); font-size: 11px;"
            " background: transparent; border: none; padding: 16px 0;")
        self._history_layout.addWidget(self._history_empty)
        self._history_layout.addStretch()
        scroll.setWidget(self._history_inner)
        lay.addWidget(scroll, 1)

        ft = QWidget()
        ft.setStyleSheet(
            f"background-color: #0d0d12; border-top: 1px solid {t.color_border};")
        ft_lay = QHBoxLayout(ft)
        ft_lay.setContentsMargins(12, 4, 12, 4)
        clear_btn = QPushButton("清空历史")
        clear_btn.setCursor(Qt.PointingHandCursor)
        clear_btn.setStyleSheet(
            "QPushButton {"
            "background: transparent; color: rgba(255,255,255,0.4);"
            "border: 1px solid rgba(255,255,255,0.1); border-radius: 4px;"
            "padding: 3px 8px; font-size: 10px;"
            "}"
            "QPushButton:hover { color: white; border-color: rgba(255,255,255,0.3); }")
        clear_btn.clicked.connect(self._clear_history)
        ft_lay.addStretch()
        ft_lay.addWidget(clear_btn)
        lay.addWidget(ft)
        return panel

    def _build_workspace(self, t):
        ws = QWidget()
        ws.setStyleSheet(f"background-color: {t.color_bg};")
        wl = QVBoxLayout(ws)
        wl.setContentsMargins(0, 0, 0, 0)
        wl.setSpacing(0)

        # Header with engine radios only
        hdr = QWidget()
        hdr.setStyleSheet(
            f"background-color: {t.color_bg}; border-bottom: 1px solid {t.color_border};")
        hdr_lay = QHBoxLayout(hdr)
        hdr_lay.setContentsMargins(20, 10, 20, 10)
        hdr_lay.setSpacing(14)

        hdr_title = QLabel("手动控制")
        hdr_title.setStyleSheet(
            "color: white; font-size: 14px; font-weight: bold;"
            " background: transparent; border: none;")
        hdr_lay.addWidget(hdr_title)
        hdr_lay.addStretch()

        self._engine_group = QButtonGroup(self)
        self._tts_btn = QRadioButton("TTS")
        self._rvc_btn = QRadioButton("RVC")
        self._gsv_btn = QRadioButton("GSV")
        self._moss_btn = QRadioButton("Nano")
        engine_btns = [self._tts_btn, self._rvc_btn, self._gsv_btn, self._moss_btn]

        for rb in engine_btns:
            rb.setStyleSheet(
                "QRadioButton {"
                "background: transparent; color: rgba(255,255,255,0.5);"
                " border: none; font-size: 12px; padding: 4px 8px;"
                "}"
                "QRadioButton:checked { color: white; font-weight: bold; }"
                "QRadioButton:hover { color: rgba(255,255,255,0.8); }")

        self._tts_btn.setChecked(True)
        self._engine_group.addButton(self._tts_btn, 0)
        self._engine_group.addButton(self._rvc_btn, 1)
        self._engine_group.addButton(self._gsv_btn, 2)
        self._engine_group.addButton(self._moss_btn, 3)
        self._engine_group.idClicked.connect(self._on_engine_switch)

        self._moss_btn.setEnabled(True)
        self._moss_btn.setToolTip("MOSS-TTS-Nano 零样本语音克隆 — CPU 即可运行")

        eng_w = QWidget()
        eng_w.setStyleSheet(
            "background: rgba(255,255,255,0.04); border-radius: 6px; padding: 2px;")
        eng_lay = QHBoxLayout(eng_w)
        eng_lay.setContentsMargins(4, 2, 4, 2)
        eng_lay.setSpacing(2)
        for rb in engine_btns:
            eng_lay.addWidget(rb)
        hdr_lay.addWidget(eng_w)

        hdr.setFixedHeight(50)
        wl.addWidget(hdr)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet(
            f"QScrollArea {{ background-color: {t.color_bg}; border: none; }}"
            f"QScrollBar:vertical {{ background: {t.color_bg}; width: 6px; }}"
            f"QScrollBar::handle:vertical {{ background: {t.color_border};"
            f" border-radius: 3px; min-height: 20px; }}"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }")

        content = self._build_workspace_content(t)
        scroll.setWidget(content)
        wl.addWidget(scroll, 1)
        return ws

    def _build_workspace_content(self, t):
        """Build the scrollable content area — reused by SynthesisWorkbench."""
        content = QWidget()
        content.setStyleSheet(f"background-color: {t.color_bg};")
        cl = QVBoxLayout(content)
        cl.setContentsMargins(20, 12, 20, 16)
        cl.setSpacing(14)

        self._input_card = InputCard(t, TTS_VOICES)
        self._add_shadow(self._input_card)
        cl.addWidget(self._input_card)

        # GSV ref audio
        self._gsv_ref_gb = QGroupBox("GSV 参考音频")
        self._gsv_ref_gb.setStyleSheet(
            f"QGroupBox {{"
            f"background-color: {t.color_surface};"
            f"border: 1px solid {t.color_border_strong};"
            f"border-radius: 10px; margin-top: 10px; padding: 14px; padding-top: 22px;"
            f"font-weight: bold; font-size: 12px; color: {t.color_primary};"
            f"}}"
            f"QGroupBox::title {{"
            f"subcontrol-origin: margin; left: 12px;"
            f"padding: 0 6px; color: {t.color_primary};"
            f"background-color: {t.color_surface};"
            f"}}")
        ref_lay = QHBoxLayout(self._gsv_ref_gb)
        ref_lay.setContentsMargins(0, 4, 0, 0)
        ref_lay.setSpacing(8)
        ref_lbl = QLabel("选择参考音频:")
        ref_lbl.setStyleSheet(
            f"color: {t.color_text_secondary}; background: transparent;"
            f" border: none; font-size: 12px;")
        ref_lay.addWidget(ref_lbl)
        self._gsv_ref_combo = QComboBox()
        self._gsv_ref_combo.setMinimumHeight(30)
        ref_lay.addWidget(self._gsv_ref_combo, 1)
        self._gsv_ref_play_btn = QPushButton("▶")
        self._gsv_ref_play_btn.setFixedSize(30, 30)
        self._gsv_ref_play_btn.setCursor(Qt.PointingHandCursor)
        self._gsv_ref_play_btn.setToolTip("试听参考音频")
        self._gsv_ref_play_btn.setStyleSheet(
            "QPushButton {"
            "background-color: #6366f1; color: white; border: none;"
            "border-radius: 15px; font-size: 11px;"
            "}"
            "QPushButton:hover { background-color: #5558e3; }")
        self._gsv_ref_play_btn.clicked.connect(self._on_play_gsv_ref)
        ref_lay.addWidget(self._gsv_ref_play_btn)
        self._add_shadow(self._gsv_ref_gb)
        self._gsv_ref_gb.setVisible(False)
        cl.addWidget(self._gsv_ref_gb)

        # MOSS advanced params
        self._moss_params_gb = QGroupBox("MOSS 高级参数")
        self._moss_params_gb.setStyleSheet(self._gsv_ref_gb.styleSheet())
        moss_pl = QVBoxLayout(self._moss_params_gb)
        moss_pl.setContentsMargins(0, 4, 0, 0)
        moss_pl.setSpacing(6)

        # Row 1: temperature slider
        temp_row = QHBoxLayout()
        temp_lbl = QLabel("温度")
        temp_lbl.setStyleSheet(
            f"color: {t.color_text_secondary}; background: transparent;"
            f" border: none; font-size: 12px;")
        temp_lbl.setToolTip(
            "控制生成随机性。温度越高（>1.0）输出越多样但可能不稳定，"
            "温度越低（<0.6）越保守。MOSS 默认 0.80")
        temp_row.addWidget(temp_lbl)
        self._moss_temp_slider = QSlider(Qt.Horizontal)
        self._moss_temp_slider.setRange(50, 150)
        self._moss_temp_slider.setValue(80)
        self._moss_temp_slider.setCursor(Qt.PointingHandCursor)
        self._moss_temp_slider.setToolTip(temp_lbl.toolTip())
        self._moss_temp_slider.setStyleSheet(
            "QSlider::groove:horizontal { height: 4px; background: rgba(255,255,255,0.08);"
            " border-radius: 2px; }"
            "QSlider::handle:horizontal { background: #6366f1; width: 12px; height: 12px;"
            " margin: -4px 0; border-radius: 6px; }"
            "QSlider::sub-page:horizontal { background: #6366f1; border-radius: 2px; }")
        temp_row.addWidget(self._moss_temp_slider, 1)
        self._moss_temp_label = QLabel("0.80")
        self._moss_temp_label.setFixedWidth(36)
        self._moss_temp_label.setStyleSheet(
            f"color: {t.color_text}; background: transparent; border: none;"
            f" font-size: 12px; font-weight: bold;")
        self._moss_temp_slider.valueChanged.connect(
            lambda v: self._moss_temp_label.setText(f"{v/100:.2f}"))
        temp_row.addWidget(self._moss_temp_label)
        moss_pl.addLayout(temp_row)

        # Row 2: top_k, top_p, repeat_penalty
        row2 = QHBoxLayout()
        row2.setSpacing(12)
        for lbl_text, attr, rng, step, default, tooltip in [
            ("Top-K", "_moss_top_k", (1, 100), 1, 25,
             "采样时仅保留概率最高的 K 个 token。值越小（≤10）语音越稳定，"
             "越大（≥50）越丰富多样。建议 10-50"),
            ("Top-P", "_moss_top_p", (0.5, 1.0), 0.05, 0.95,
             "核采样累积概率阈值。值越低（<0.9）生成越确定，"
             "值越高越多样。设为 1.0 不限制"),
            ("重复惩罚", "_moss_repeat_penalty", (1.0, 2.0), 0.1, 1.2,
             "抑制重复片段的力度。值越高重复越少但过高（>1.5）会让语音不自然。"
             "建议 1.0-1.3"),
        ]:
            item_lay = QHBoxLayout()
            item_lay.setSpacing(4)
            ll = QLabel(lbl_text)
            ll.setStyleSheet(
                f"color: {t.color_text_secondary}; background: transparent;"
                f" border: none; font-size: 11px;")
            ll.setToolTip(tooltip)
            item_lay.addWidget(ll)
            if isinstance(step, float):
                sp = QDoubleSpinBox()
                sp.setDecimals(2)
                sp.setSingleStep(step)
            else:
                sp = QSpinBox()
                sp.setSingleStep(step)
            sp.setRange(rng[0], rng[1])
            sp.setValue(default)
            sp.setMinimumHeight(26)
            sp.setMaximumWidth(70)
            sp.setCursor(Qt.PointingHandCursor)
            sp.setToolTip(tooltip)
            sp.setStyleSheet(
                f"QSpinBox, QDoubleSpinBox {{"
                f"background-color: {t.color_bg}; color: {t.color_text};"
                f"border: 1px solid {t.color_border}; border-radius: 4px;"
                f"padding: 2px 4px; font-size: 11px;"
                f"}}")
            item_lay.addWidget(sp)
            row2.addLayout(item_lay)
            setattr(self, attr, sp)
        row2.addStretch()
        moss_pl.addLayout(row2)

        # Row 3: seed + max_frames
        row3 = QHBoxLayout()
        row3.setSpacing(12)
        for lbl_text, attr, rng, default, tooltip in [
            ("随机种子", "_moss_seed", (0, 99999), 42,
             "固定种子可复现结果，0 = 每次随机"),
            ("最大帧数", "_moss_max_frames", (0, 2000), 0,
             "0 = 自动（根据文本长度），数值越大生成越长"),
        ]:
            item_lay = QHBoxLayout()
            item_lay.setSpacing(4)
            ll = QLabel(lbl_text)
            ll.setStyleSheet(
                f"color: {t.color_text_secondary}; background: transparent;"
                f" border: none; font-size: 11px;")
            ll.setToolTip(tooltip)
            item_lay.addWidget(ll)
            sp = QSpinBox()
            sp.setRange(rng[0], rng[1])
            sp.setValue(default)
            sp.setMinimumHeight(26)
            sp.setMaximumWidth(80)
            sp.setCursor(Qt.PointingHandCursor)
            sp.setToolTip(tooltip)
            sp.setStyleSheet(
                f"QSpinBox {{"
                f"background-color: {t.color_bg}; color: {t.color_text};"
                f"border: 1px solid {t.color_border}; border-radius: 4px;"
                f"padding: 2px 4px; font-size: 11px;"
                f"}}")
            if default == 0:
                sp.setSpecialValueText("自动")
            item_lay.addWidget(sp)
            row3.addLayout(item_lay)
            setattr(self, attr, sp)
        row3.addStretch()
        moss_pl.addLayout(row3)

        self._add_shadow(self._moss_params_gb)
        self._moss_params_gb.setVisible(False)
        cl.addWidget(self._moss_params_gb)

        self._advanced_card = AdvancedCard(t, F0_METHODS)
        self._add_shadow(self._advanced_card)
        cl.addWidget(self._advanced_card)

        self._output_card = OutputCard(t, PROJECT_ROOT)
        self._add_shadow(self._output_card)
        cl.addWidget(self._output_card)

        # Actions row
        actions = QWidget()
        actions.setStyleSheet("background: transparent;")
        act_lay = QHBoxLayout(actions)
        act_lay.setContentsMargins(0, 4, 0, 0)

        self._convert_btn = QPushButton("开始合成")
        self._convert_btn.setMinimumHeight(44)
        self._convert_btn.setCursor(Qt.PointingHandCursor)
        self._convert_btn.setStyleSheet(
            "QPushButton {"
            "background-color: #6366f1; color: white; border: none;"
            "border-radius: 8px; font-size: 15px; font-weight: bold;"
            "padding: 12px 32px;"
            "}"
            "QPushButton:hover { background-color: #5558e3; }"
            "QPushButton:disabled {"
            "background-color: rgba(255,255,255,0.08);"
            "color: rgba(255,255,255,0.25);"
            "}")
        self._convert_btn.clicked.connect(self._start_conversion)
        act_lay.addWidget(self._convert_btn, 1)

        self._play_btn = QPushButton("▶ 播放")
        self._play_btn.setEnabled(False)
        self._play_btn.setFixedWidth(100)
        self._play_btn.setMinimumHeight(44)
        self._play_btn.setCursor(Qt.PointingHandCursor)
        self._play_btn.setStyleSheet(
            "QPushButton {"
            "background-color: rgba(34,197,94,0.12);"
            "color: #34d399;"
            "border: 2px solid #34d399; border-radius: 8px;"
            "font-size: 15px; font-weight: bold; padding: 12px 16px;"
            "}"
            "QPushButton:hover { background-color: rgba(34,197,94,0.20); }"
            "QPushButton:disabled {"
            "border-color: rgba(255,255,255,0.1);"
            "color: rgba(255,255,255,0.25);"
            "}")
        self._play_btn.clicked.connect(self._play_output)
        act_lay.addWidget(self._play_btn)
        cl.addWidget(actions)

        self._progress = QProgressBar()
        self._progress.setRange(0, 0)
        self._progress.hide()
        self._progress.setMaximumHeight(4)
        cl.addWidget(self._progress)

        self._status_label = QLabel("● 就绪")
        self._status_label.setStyleSheet(
            f"color: {t.color_text_muted}; background: transparent; border: none;"
            f" font-size: 11px;")
        cl.addWidget(self._status_label)

        self._log_panel = LogPanel(t)
        cl.addWidget(self._log_panel, 1)

        return content

    def _add_shadow(self, widget):
        shadow = QGraphicsDropShadowEffect()
        shadow.setBlurRadius(16)
        shadow.setXOffset(0)
        shadow.setYOffset(2)
        shadow.setColor(QColor(0, 0, 0, 60))
        widget.setGraphicsEffect(shadow)

    def _wire_signals(self):
        self._voice_card.voice_changed.connect(self._on_voice_change)
        self._voice_card.play_ref.connect(self._play_ref_audio)
        self._voice_card.import_requested.connect(self._on_import_model)
        self._moss_browser.reference_selected.connect(self._on_moss_ref_selected)
        self._moss_browser.play_requested.connect(self._play_ref_audio)
        self._input_card.mode_changed.connect(self._on_mode_change)
        self._input_card.file_selected.connect(self._on_file_selected)
        self._input_card.output_name_changed.connect(self._gen_output_name)
        self._input_card._waveform.start_time_changed.connect(self._on_start_time)
        self._input_card._waveform.end_time_changed.connect(self._on_end_time)

    def _on_engine_switch(self, idx):
        engine_map = {0: "tts", 1: "rvc", 2: "gsv", 3: "moss"}
        self._engine = engine_map.get(idx, "rvc")

        if self._engine == "gsv":
            self._left_stack.setCurrentIndex(0)
            self._gsv_models = EngineRegistry.get("gsv").get_voices()
            if self._gsv_models:
                self._voice_card.set_voices(self._gsv_models)
                self._input_card.set_engine("gsv")
                self._advanced_card.set_engine("gsv")
                self._advanced_card.setVisible(True)
                self._moss_params_gb.setVisible(False)
                self._gsv_ref_gb.setTitle("GSV 参考音频")
                self._gsv_ref_gb.setVisible(True)
            else:
                self._status("没有找到GSV模型", "warning")
                self._tts_btn.setChecked(True)
                self._engine = "tts"
                return
        elif self._engine == "tts":
            self._left_stack.setCurrentIndex(0)
            self._voice_card.set_voices(EngineRegistry.get("tts").get_voices())
            self._input_card.set_engine("tts")
            self._advanced_card.setVisible(False)
            self._moss_params_gb.setVisible(False)
            self._gsv_ref_gb.setVisible(False)
        elif self._engine == "rvc":
            self._left_stack.setCurrentIndex(0)
            self._voice_card.set_voices(EngineRegistry.get("rvc").get_voices())
            self._input_card.set_engine("rvc")
            self._advanced_card.set_engine("rvc")
            self._advanced_card.setVisible(True)
            self._moss_params_gb.setVisible(False)
            self._gsv_ref_gb.setVisible(False)
        elif self._engine == "moss":
            self._left_stack.setCurrentIndex(1)
            moss_voices = EngineRegistry.get("moss").get_voices()
            self._voice_card.set_voices(moss_voices)
            self._input_card.set_engine("moss")
            self._advanced_card.setVisible(False)
            self._moss_params_gb.setVisible(True)
            self._gsv_ref_gb.setVisible(False)
        self._gen_output_name()

    def _on_voice_change(self, _name, vinfo):
        if not vinfo:
            return
        # MOSS voice format: single reference_path instead of ref_audios list
        is_moss = vinfo.get("engine") == "moss"
        if is_moss:
            ref_path = vinfo.get("reference_path", "")
            refs = [ref_path] if ref_path else []
            ref_disp = [os.path.basename(ref_path)] if ref_path else []
        else:
            refs = vinfo.get("ref_audios", [])
            ref_disp = vinfo.get("ref_display", [])

        idx_path = vinfo.get("index", "")
        if idx_path and not os.path.isabs(idx_path):
            idx_path = os.path.join(
                os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                "..", "..", "RVC",
                "Retrieval-based-Voice-Conversion-WebUI-main", idx_path)
        self._advanced_card.set_index(idx_path)

        self._gsv_ref_combo.blockSignals(True)
        self._gsv_ref_combo.clear()
        if refs:
            self._gsv_ref_combo.addItems(ref_disp)
        self._gsv_ref_combo.blockSignals(False)
        self._gsv_ref_files = refs
        self._gen_output_name()

    def _on_import_model(self, data):
        self._status(f"已导入: {data.get('name', '')} ({data.get('engine', '')})", "success")

    def _on_moss_ref_selected(self, path, name):
        self._moss_ref_path = path
        self._gen_output_name()

    def _on_play_gsv_ref(self):
        idx = self._gsv_ref_combo.currentIndex()
        refs = getattr(self, '_gsv_ref_files', [])
        if 0 <= idx < len(refs) and refs[idx]:
            self.play_requested.emit(refs[idx])

    def _on_mode_change(self, _mode):
        self._gen_output_name()

    def _on_start_time(self, val):
        self._start_time = val

    def _on_end_time(self, val):
        self._end_time = val

    def _on_file_selected(self, path):
        self._audio_path = path
        self._gen_output_name()

    def _gen_output_name(self):
        voice_name = self._voice_card.current_voice
        if self._engine == "gsv":
            engine_dir, tag = "gsv", voice_name[:8] if len(voice_name) > 8 else voice_name
        elif self._engine == "tts":
            engine_dir, tag = "tts", voice_name.split()[0].lower() if voice_name else "tts"
        elif self._engine == "moss":
            import os as _os
            ref_name = _os.path.basename(getattr(self, '_moss_ref_path', '') or self._moss_browser.current_path())
            ref_stem = _os.path.splitext(ref_name)[0] if ref_name else voice_name
            engine_dir, tag = "moss", ref_stem[:12] if len(ref_stem) > 12 else ref_stem
        else:
            engine_dir, tag = "rvc", voice_name.split()[-1].lower() if voice_name else "yukina"

        is_cover = (self._input_card.get_uvr_enabled() and self._input_card.mode == "audio")
        mode_prefix = "cover_" if is_cover else ""

        if self._input_card.mode == "text":
            text = self._input_card.get_text()
            prefix = text[:5].replace("\n", "").replace("\r", "") if text else "tts"
            suffix = ""
        else:
            prefix, suffix = "audio", "" if is_cover else "_转"

        filename = f"{mode_prefix}{tag}_{prefix}{suffix}.wav"
        subdir = f"{engine_dir}/{tag}"
        self._output_card.name_label.setText(f"{subdir}/{filename}")
        self._output_card.voice_subdir = subdir

    def trigger_synthesis(self):
        """Public entry for keyboard shortcut / external trigger."""
        if not self._busy:
            self._start_conversion()

    def _start_conversion(self):
        if self._busy:
            return
        if self._engine == "gsv":
            self._start_gsv()
        elif self._engine == "tts":
            self._start_tts()
        elif self._engine == "moss":
            self._start_moss()
        else:
            self._start_rvc()

    def _start_gsv(self):
        text = self._input_card.get_text()
        if not text:
            self._status("请输入文本", "error")
            return
        voice_name = self._voice_card.current_voice
        model_info = dict(self._gsv_models.get(voice_name, {}))
        if not model_info:
            self._status("请选择GSV角色", "error")
            return
        idx = self._gsv_ref_combo.currentIndex()
        refs = getattr(self, '_gsv_ref_files', [])
        if 0 <= idx < len(refs) and refs[idx]:
            model_info["ref_audio"] = refs[idx]
        out_base = self._output_card.output_dir
        if not out_base:
            self._status("请选择输出文件夹", "error")
            return
        out_path = os.path.join(out_base, self._output_card.output_name)
        os.makedirs(os.path.dirname(out_path), exist_ok=True)

        gsv_normal = self._input_card.get_gsv_params()
        gsv_advanced = self._advanced_card.get_gsv_params()

        self._log_panel.clear()
        self._set_busy(True)
        self._status("GSV 合成中...", "info")
        self._play_btn.setEnabled(False)
        threading.Thread(
            target=self._run_gsv,
            args=(text, model_info, out_path, gsv_normal, gsv_advanced),
            daemon=True).start()

    def _run_gsv(self, text, model_info, out_path, gsv_normal, gsv_advanced):
        try:
            result = run_gsv(
                text, model_info, out_path,
                normal_params=gsv_normal, advanced_params=gsv_advanced,
                log_cb=lambda msg: self._log_signal.emit(msg),
            )
            self._done_signal.emit(result or "")
        except Exception as e:
            self._status_signal.emit(f"GSV失败: {e}", "error")
            self._done_signal.emit("")

    def _get_moss_params(self):
        return {
            "audio_temperature": self._moss_temp_slider.value() / 100.0,
            "audio_top_k": self._moss_top_k.value(),
            "audio_top_p": self._moss_top_p.value(),
            "audio_repetition_penalty": self._moss_repeat_penalty.value(),
            "seed": self._moss_seed.value() or None,
            "max_frames": self._moss_max_frames.value() or 0,
        }

    def _start_moss(self):
        text = self._input_card.get_text()
        if not text:
            self._status("请输入文本", "error")
            return
        ref_path = getattr(self, '_moss_ref_path', '') or self._moss_browser.current_path()
        if not ref_path:
            self._status("请在左侧文件浏览器中选择参考音频", "error")
            return
        out_base = self._output_card.output_dir
        if not out_base:
            self._status("请选择输出文件夹", "error")
            return
        out_path = os.path.join(out_base, self._output_card.output_name)
        os.makedirs(os.path.dirname(out_path), exist_ok=True)

        moss_params = self._get_moss_params()

        self._log_panel.clear()
        self._set_busy(True)
        self._status("MOSS 语音克隆中...", "info")
        self._play_btn.setEnabled(False)
        threading.Thread(
            target=self._run_moss,
            args=(text, ref_path, out_path, moss_params),
            daemon=True).start()

    def _run_moss(self, text, ref_path, out_path, moss_params=None):
        import time
        try:
            self._log_signal.emit(f"MOSS TTS: {text[:50]}...")
            self._log_signal.emit(f"参考音频: {os.path.basename(ref_path)}")
            t0 = time.time()
            engine = EngineRegistry.get("moss")
            result = engine.synthesize(
                text, "", reference_path=ref_path, out_path=out_path,
                **(moss_params or {}),
            )
            elapsed = time.time() - t0
            self._log_signal.emit(f"MOSS 合成完成 ({elapsed:.1f}s)")
            self._done_signal.emit(result)
        except Exception as e:
            self._status_signal.emit(f"MOSS失败: {e}", "error")
            self._done_signal.emit("")

    def _start_tts(self):
        text = self._input_card.get_text()
        if not text:
            self._status("请输入文本", "error")
            return
        voice_name = self._voice_card.current_voice
        voice_info = EngineRegistry.get("tts").get_voices().get(voice_name, {})
        tts_voice = voice_info.get("tts_voice", "zh-CN-XiaoxiaoNeural")
        speed = self._input_card.get_tts_speed()

        out_base = self._output_card.output_dir
        if not out_base:
            self._status("请选择输出文件夹", "error")
            return
        out_path = os.path.join(out_base, self._output_card.output_name)
        os.makedirs(os.path.dirname(out_path), exist_ok=True)

        self._log_panel.clear()
        self._set_busy(True)
        self._status("TTS 合成中...", "info")
        self._play_btn.setEnabled(False)
        threading.Thread(
            target=self._run_tts,
            args=(text, tts_voice, speed, out_path),
            daemon=True).start()

    def _run_tts(self, text, tts_voice, speed, out_path):
        import time
        try:
            self._log_signal.emit(f"TTS: {text[:50]}...")
            self._log_signal.emit(f"语音: {tts_voice}  速度: {speed:+d}%")
            t0 = time.time()
            tts_to_wav(text, tts_voice, out_path, rate=f"{speed:+d}%")
            self._log_signal.emit(f"TTS 合成完成 ({time.time() - t0:.1f}s)")
            self._done_signal.emit(out_path)
        except Exception as e:
            self._status_signal.emit(f"TTS失败: {e}", "error")
            self._done_signal.emit("")

    def _start_rvc(self):
        mode = self._input_card.mode
        text, audio_path = "", ""
        if mode == "text":
            text = self._input_card.get_text()
            if not text:
                self._status("请输入文本", "error")
                return
        else:
            audio_path = getattr(self, '_audio_path', "")
            if not audio_path or not os.path.exists(audio_path):
                self._status("请选择输入文件", "error")
                return

        out_base = self._output_card.output_dir
        if not out_base:
            self._status("请选择输出文件夹", "error")
            return
        out_path = os.path.join(out_base, self._output_card.output_name)
        os.makedirs(os.path.dirname(out_path), exist_ok=True)

        voice_info = EngineRegistry.get("rvc").get_voices().get(
            self._voice_card.current_voice, {})
        adv = self._advanced_card.get_values()
        try:
            resample_sr = int(adv.get("resample_sr", "0"))
        except (ValueError, TypeError):
            resample_sr = 0

        self._log_panel.clear()
        self._set_busy(True)
        self._status("正在合成...", "info")
        self._play_btn.setEnabled(False)

        params = dict(
            mode=mode, text=text, audio_path=audio_path,
            out_path=out_path,
            model_name=voice_info.get("model", ""),
            index_path=self._index_path or "",
            pitch=int(adv.get("pitch", 0)),
            f0_method=adv.get("f0_method", "rmvpe"),
            index_rate=float(adv.get("index_rate", 85)) * 0.01,
            filter_radius=int(adv.get("filter_radius", 2)),
            resample_sr=resample_sr,
            rms_mix_rate=float(adv.get("rms_mix", 20)) * 0.01,
            protect=float(adv.get("protect", 25)) * 0.01,
            tts_voice=self._input_card.get_tts_voice(),
            tts_speed=self._input_card.get_tts_speed(),
            uvr_enabled=(mode == "audio" and self._input_card.get_uvr_enabled()),
            start_time=self._start_time, end_time=self._end_time,
        )
        threading.Thread(
            target=self._run_conversion, args=(params,), daemon=True).start()

    def _run_conversion(self, params):
        result = run_conversion(
            params,
            log_cb=lambda msg: self._log_signal.emit(msg),
            status_cb=lambda msg, color: self._status_signal.emit(msg, color),
        )
        self._done_signal.emit(result or "")

    def _on_conversion_done(self, out_path):
        if out_path:
            self._last_output = out_path
            self._play_btn.setEnabled(True)
            self._add_history(out_path)
            self.play_requested.emit(out_path)
            InfoBar.success(f"合成完成 — {os.path.basename(out_path)}")
        self._set_busy(False)

    def _add_history(self, path):
        self._history_empty.hide()
        t = self._t
        name = os.path.basename(path)
        item = QPushButton()
        item.setCursor(Qt.PointingHandCursor)
        item.setMinimumHeight(56)
        item.setStyleSheet(
            "QPushButton {"
            "background-color: rgba(255,255,255,0.02);"
            "border: 1px solid rgba(255,255,255,0.05);"
            "border-radius: 8px; padding: 8px 10px; text-align: left;"
            "}"
            "QPushButton:hover {"
            "background-color: rgba(255,255,255,0.05);"
            "border-color: rgba(99,102,241,0.3);"
            "}")
        inner = QWidget()
        inner.setAttribute(Qt.WA_TransparentForMouseEvents)
        il = QVBoxLayout(inner)
        il.setContentsMargins(0, 0, 0, 0)
        il.setSpacing(2)
        nl = QLabel(name)
        nl.setStyleSheet(
            "color: white; font-size: 12px; background: transparent; border: none;")
        il.addWidget(nl)
        dl = QLabel("刚刚生成")
        dl.setStyleSheet(
            f"color: {t.color_text_muted}; font-size: 10px;"
            " background: transparent; border: none;")
        il.addWidget(dl)
        item.setLayout(il)
        item.clicked.connect(lambda: self.play_requested.emit(path))
        cnt = self._history_layout.count()
        self._history_layout.insertWidget(max(0, cnt - 1), item)

    def _clear_history(self):
        while self._history_layout.count() > 2:  # skip empty label + stretch
            w = self._history_layout.takeAt(0)
            if w.widget():
                w.widget().deleteLater()
        self._history_empty.show()

    def _append_log(self, msg):
        self._log_panel.append(msg)

    def _update_status(self, msg, color_type="muted"):
        self._status(msg, color_type)
        if color_type == "error":
            InfoBar.error(msg)
        elif color_type == "success":
            InfoBar.success(msg)
        elif color_type == "warning":
            InfoBar.warning(msg)

    def _status(self, msg, color_type="muted"):
        t = self._t
        colors = {
            "muted": t.color_text_muted, "info": t.color_info,
            "success": t.color_success, "error": t.color_error,
            "warning": t.color_warning,
        }
        color = colors.get(color_type, t.color_text_muted)
        self._status_label.setText(f"● {msg}")
        self._status_label.setStyleSheet(
            f"color: {color}; background: transparent; border: none; font-size: 11px;")

    def _set_busy(self, busy):
        self._busy = busy
        self._convert_btn.setEnabled(not busy)
        self._progress.setVisible(busy)

    def _play_output(self):
        if self._last_output and os.path.exists(self._last_output):
            self.play_requested.emit(self._last_output)

    def _play_ref_audio(self, path):
        if path and os.path.exists(path):
            self.play_requested.emit(path)

    @property
    def _index_path(self) -> str:
        adv = self._advanced_card.get_values()
        return adv.get("index_path", "")

    @property
    def last_output(self):
        return self._last_output

    def refresh_theme(self, tokens):
        self._t = tokens
        self._log_panel.refresh_style(tokens)
