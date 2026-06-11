"""Synthesis Workbench page — AI + Manual modes via ManualControl base."""
import os
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QSplitter,
    QPushButton, QLabel, QGroupBox, QStackedWidget,
    QPlainTextEdit, QRadioButton, QButtonGroup,
    QScrollArea, QFrame,
)
from PySide6.QtCore import Qt, Signal

from engines import EngineRegistry
from .manual_control import ManualControl


class _SegmentedButton(QPushButton):
    """A single segment in a segmented control."""

    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(32)


class _SegmentedControl(QWidget):
    """iOS-style segmented control — two mutually exclusive segments."""
    toggled = Signal(int)

    def __init__(self, items, tokens, parent=None):
        super().__init__(parent)
        self._t = tokens
        self._buttons = []
        self._build(items)

    def _build(self, items):
        t = self._t
        self.setStyleSheet(
            f"background: rgba(255,255,255,0.04); border: 1px solid {t.color_border};"
            f" border-radius: 8px; padding: 2px;")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(1)

        for i, text in enumerate(items):
            btn = _SegmentedButton(text)
            btn.setStyleSheet(self._seg_style(i == 0))
            btn.clicked.connect(lambda checked, idx=i: self._on_click(idx))
            self._buttons.append(btn)
            layout.addWidget(btn)

        self._buttons[0].setChecked(True)

    def _seg_style(self, checked):
        t = self._t
        if checked:
            return (
                "QPushButton {"
                f"background-color: {t.color_primary}; color: white;"
                f"border: none; border-radius: 6px;"
                f"font-size: 12px; font-weight: bold;"
                f"padding: 6px 18px;"
                "}"
            )
        return (
            "QPushButton {"
            "background: transparent; color: rgba(255,255,255,0.5);"
            "border: none; border-radius: 6px;"
            "font-size: 12px;"
            "padding: 6px 18px;"
            "}"
            "QPushButton:hover { color: rgba(255,255,255,0.8); }"
        )

    def _on_click(self, idx):
        for i, btn in enumerate(self._buttons):
            btn.setChecked(i == idx)
            btn.setStyleSheet(self._seg_style(i == idx))
        self.toggled.emit(idx)


class SynthesisWorkbench(ManualControl):
    """Synthesis Workbench — AI + Manual modes. Inherits core logic from ManualControl."""

    def __init__(self, tokens, parent=None):
        # Skip ManualControl.__init__ — different engine default (rvc) and init sequence
        QWidget.__init__(self, parent)
        self._t = tokens
        self._busy = False
        self._last_output = None
        self._start_time = ""
        self._end_time = ""
        self._engine = "rvc"
        self._gsv_models = EngineRegistry.get("gsv").get_voices()

        self._playing = False
        self._stream = None
        self._last_played = None
        self._playback_audio = None
        self._playback_sr = 22050

        self._log_signal.connect(self._append_log)
        self._status_signal.connect(self._update_status)
        self._done_signal.connect(self._on_conversion_done)

        self._build_ui()
        self._wire_signals()
        self._on_voice_change(
            self._voice_card.current_voice,
            EngineRegistry.get("rvc").get_voices().get(self._voice_card.current_voice, {}))
        self._gen_output_name()

    # ═══════════════════════════════════════════════
    #  _build_workspace — overridden for mode toggle + AI page
    #  _build_ui, _build_sidebar_right, _wire_signals inherited from ManualControl
    # ═══════════════════════════════════════════════

    def _build_workspace(self, t):
        ws = QWidget()
        ws.setStyleSheet(f"background-color: {t.color_bg};")
        wl = QVBoxLayout(ws)
        wl.setContentsMargins(0, 0, 0, 0)
        wl.setSpacing(0)

        # Header: mode toggle + engine radios
        hdr = QWidget()
        hdr.setStyleSheet(
            f"background-color: {t.color_bg}; border-bottom: 1px solid {t.color_border};")
        hdr_lay = QHBoxLayout(hdr)
        hdr_lay.setContentsMargins(20, 10, 20, 10)
        hdr_lay.setSpacing(14)

        self._mode_seg = _SegmentedControl(["AI 智能", "手动控制"], t)
        self._mode_seg.setFixedWidth(200)
        self._mode_seg.toggled.connect(self._on_mode_switch)
        hdr_lay.addWidget(self._mode_seg)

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

        self._rvc_btn.setChecked(True)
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

        # Scroll area with mode stack
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet(
            f"QScrollArea {{ background-color: {t.color_bg}; border: none; }}"
            f"QScrollBar:vertical {{ background: {t.color_bg}; width: 6px; }}"
            f"QScrollBar::handle:vertical {{ background: {t.color_border};"
            f" border-radius: 3px; min-height: 20px; }}"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }")

        content = QWidget()
        content.setStyleSheet(f"background-color: {t.color_bg};")
        cl = QVBoxLayout(content)
        cl.setContentsMargins(20, 12, 20, 16)
        cl.setSpacing(14)

        # Mode stack: AI page / manual page (built by ManualControl._build_workspace_content)
        self._mode_stack = QStackedWidget()
        self._mode_stack.setStyleSheet("background: transparent; border: none;")

        ai_page = self._build_ai_page(t)
        self._mode_stack.addWidget(ai_page)

        manual_page = self._build_workspace_content(t)
        self._mode_stack.addWidget(manual_page)

        cl.addWidget(self._mode_stack, 1)

        scroll.setWidget(content)
        wl.addWidget(scroll, 1)
        return ws

    def _build_ai_page(self, t):
        page = QWidget()
        page.setStyleSheet("background: transparent;")
        pl = QVBoxLayout(page)
        pl.setContentsMargins(0, 0, 0, 0)
        pl.setSpacing(12)

        instr_gb = QGroupBox("自然语言指令")
        instr_gb.setStyleSheet(
            f"QGroupBox {{"
            f"background-color: {t.color_surface};"
            f"border: 1px solid {t.color_border};"
            f"border-radius: 10px; margin-top: 10px; padding: 14px; padding-top: 22px;"
            f"font-weight: bold; font-size: 12px; color: {t.color_primary};"
            f"}}"
            f"QGroupBox::title {{"
            f"subcontrol-origin: margin; left: 12px;"
            f"padding: 0 6px; color: {t.color_primary};"
            f"background-color: {t.color_surface};"
            f"}}")
        il = QVBoxLayout(instr_gb)
        il.setContentsMargins(0, 0, 0, 0)

        self._ai_input = QPlainTextEdit()
        self._ai_input.setPlaceholderText(
            "例如：把这段话用活泼的少女声音读出来…")
        self._ai_input.setMaximumHeight(80)
        self._ai_input.setStyleSheet(
            f"background-color: {t.color_bg};"
            f" color: {t.color_text}; border: 1px solid {t.color_border};"
            f" border-radius: 6px; padding: 8px; font-size: 12px;")
        il.addWidget(self._ai_input)

        execute_btn = QPushButton("执行 AI 合成")
        execute_btn.setCursor(Qt.PointingHandCursor)
        execute_btn.setMinimumHeight(40)
        execute_btn.setStyleSheet(
            "QPushButton {"
            "background-color: #6366f1; color: white; border: none;"
            "border-radius: 8px; font-size: 14px; font-weight: bold;"
            "}"
            "QPushButton:hover { background-color: #5558e3; }")
        execute_btn.clicked.connect(
            lambda: self._status("Agent 模式即将上线，请切换到手动模式使用。", "info"))
        il.addWidget(execute_btn)
        pl.addWidget(instr_gb)

        steps_gb = QGroupBox("Agent 执行步骤")
        steps_gb.setStyleSheet(instr_gb.styleSheet())
        sl = QVBoxLayout(steps_gb)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(6)

        steps_desc = QLabel(
            "Agent 自动编排管线，UVR 人声分离为可选项（仅在歌曲翻唱时需要）")
        steps_desc.setStyleSheet(
            f"color: {t.color_text_muted}; font-size: 11px;"
            " background: transparent; border: none;")
        sl.addWidget(steps_desc)

        coming_soon = QLabel("即将上线")
        coming_soon.setAlignment(Qt.AlignCenter)
        coming_soon.setStyleSheet(
            "color: rgba(255,255,255,0.2); font-size: 28px; font-weight: bold;"
            " background: transparent; border: none; padding: 40px 0;")
        sl.addWidget(coming_soon)

        hint = QLabel(
            "AI 智能合成模式正在开发中，请切换到\"手动控制\"模式使用完整功能。")
        hint.setAlignment(Qt.AlignCenter)
        hint.setWordWrap(True)
        hint.setStyleSheet(
            f"color: {t.color_text_muted}; font-size: 12px;"
            " background: transparent; border: none; padding: 0 20px;")
        sl.addWidget(hint)

        pl.addWidget(steps_gb)
        pl.addStretch()
        return page

    # ═══════════════════════════════════════════════
    #  Mode / Engine switching — overrides
    # ═══════════════════════════════════════════════

    def _on_mode_switch(self, idx):
        self._mode_stack.setCurrentIndex(idx)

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
                self._status("没有找到GSV模型，请先下载到 models/gsv 目录", "warning")
                self._rvc_btn.setChecked(True)
                self._engine = "rvc"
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
