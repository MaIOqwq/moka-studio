"""Song Cover page — AI / Manual modes for UVR → voice swap → mix."""
import os
import re
import threading
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QStackedWidget, QSplitter,
    QPushButton, QLabel, QGroupBox, QScrollArea, QFrame,
    QProgressBar, QComboBox, QSlider, QCheckBox,
)
from PySide6.QtCore import Qt, Signal, QTimer

from engines import EngineRegistry
from ..dialogs import frameless_file_open
from ._shared import card_style, btn_primary, btn_outline, wrap_scroll, ModeToggle
from agent.song_cover_agent import SongCoverAgent
from agent.tools import analyze_song_audio, recommend_cover_voice
from agent.graph import run_agent

# ═══════════════════════════════════════════════
# _VoiceRecommendCard
# ═══════════════════════════════════════════════

class _VoiceRecommendCard(QWidget):
    selected = Signal(object)  # (engine, voice_name)

    def __init__(self, t, voice_name, engine, match_pct, reason, is_top=False, parent=None):
        super().__init__(parent)
        self._t = t
        self._voice = voice_name
        self._engine = engine
        self._match = match_pct
        self._reason = reason
        self._is_top = is_top
        self._build()

    def _build(self):
        t = self._t
        accent = "#6366f1" if self._is_top else t.color_border
        self.setStyleSheet(
            f"background-color: {t.color_surface_hover};"
            f"border: 1px solid {accent}; border-radius: {t.radius_md}px;")

        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(10)

        # match badge
        color = "#22c55e" if self._match >= 90 else ("#eab308" if self._match >= 70 else "#ef4444")
        badge = QLabel(f"{self._match}%")
        badge.setAlignment(Qt.AlignCenter)
        badge.setFixedSize(44, 44)
        badge.setStyleSheet(
            f"color: {color}; background: rgba({','.join(str(int(color[i:i+2], 16)) for i in range(1, 7, 2))},0.12);"
            f"border: 2px solid {color}44; border-radius: 22px;"
            f"font-size: {t.font_size_md}pt; font-weight: bold;")
        lay.addWidget(badge)

        # info
        info = QVBoxLayout()
        info.setSpacing(2)
        name_lbl = QLabel(self._voice)
        if self._is_top:
            name_lbl.setText(f"★ {self._voice}")
        name_lbl.setStyleSheet(
            f"color: {t.color_text}; font-size: {t.font_size_md}pt;"
            f"font-weight: bold; background: transparent; border: none;")
        info.addWidget(name_lbl)

        reason_lbl = QLabel(self._reason)
        reason_lbl.setWordWrap(True)
        reason_lbl.setStyleSheet(
            f"color: {t.color_text_secondary}; font-size: {t.font_size_xs}pt;"
            " background: transparent; border: none;")
        info.addWidget(reason_lbl)
        lay.addLayout(info, 1)

        # select button
        btn = QPushButton("选择")
        btn.setCursor(Qt.PointingHandCursor)
        btn.setFixedSize(60, 28)
        btn.setStyleSheet(btn_outline(t))
        btn.clicked.connect(lambda: self.selected.emit((self._engine, self._voice)))
        lay.addWidget(btn)


# ═══════════════════════════════════════════════
# _StepIndicator
# ═══════════════════════════════════════════════

class _StepIndicator(QWidget):
    def __init__(self, t, steps, parent=None):
        super().__init__(parent)
        self._t = t
        self._labels = []
        self.setStyleSheet("background: transparent; border: none;")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)

        for i, name in enumerate(steps):
            if i > 0:
                arrow = QLabel("→")
                arrow.setStyleSheet(
                    f"color: {t.color_border_strong}; background: transparent;"
                    f" border: none; font-size: {t.font_size_xs}pt;")
                lay.addWidget(arrow)
            lbl = QLabel(name)
            lbl.setStyleSheet(
                f"color: {t.color_text_muted}; background: transparent;"
                f" border: none; font-size: {t.font_size_xs}pt;")
            lay.addWidget(lbl)
            self._labels.append(lbl)
        lay.addStretch()

    def set_step(self, idx, status):
        """status: 'pending' | 'active' | 'done'"""
        colors = {
            "pending": self._t.color_text_muted,
            "active": self._t.color_primary_light,
            "done": "#22c55e",
        }
        if 0 <= idx < len(self._labels):
            lbl = self._labels[idx]
            c = colors.get(status, self._t.color_text_muted)
            prefix = {"active": "⏳ ", "done": "✓ ", "pending": "○ "}[status]
            lbl.setText(f"{prefix}{lbl.text().lstrip('○⏳✓ ')}")
            lbl.setStyleSheet(
                f"color: {c}; background: transparent; border: none;"
                f"font-size: {self._t.font_size_xs}pt;"
                f"{'font-weight: bold;' if status == 'active' else ''}")


# ═══════════════════════════════════════════════
# SongCover — main page
# ═══════════════════════════════════════════════

class SongCover(QWidget):
    """Song cover workflow — AI smart + Manual modes."""

    log_signal = Signal(str)
    status_signal = Signal(str, str)
    play_requested = Signal(str)
    recs_ready = Signal(list, str)
    analysis_ready = Signal(str)
    status_update = Signal(str)
    step_signal = Signal(int, str)
    cover_done = Signal(object, str)

    def __init__(self, tokens, parent=None):
        super().__init__(parent)
        self._t = tokens
        self._audio_path = ""
        self._mode = 0
        self._selected_voice = None
        self._busy = False
        self._output_path = ""
        self._player = None
        self._player_timer = QTimer()
        self._player_timer.setInterval(100)
        self._player_timer.timeout.connect(self._update_progress)
        self._build()
        self.recs_ready.connect(self._show_recommendations)
        self.analysis_ready.connect(self._analysis_content.setText)
        self.status_update.connect(self._status.setText)
        self.step_signal.connect(self._on_step_update)
        self.cover_done.connect(self._on_cover_done)
        self._engine_banner.check()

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

    def _build(self):
        t = self._t
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Engine status banner
        from ..engine_status_banner import EngineStatusBanner
        self._engine_banner = EngineStatusBanner(["rvc"])
        self._engine_banner.setup_requested.connect(self._on_engine_setup)
        root.addWidget(self._engine_banner)

        # header
        hdr = QWidget()
        hdr.setStyleSheet(
            f"background-color: {t.color_bg}; border-bottom: 1px solid {t.color_border};")
        hdr.setFixedHeight(56)
        hdr_lay = QHBoxLayout(hdr)
        hdr_lay.setContentsMargins(20, 0, 20, 0)
        title = QLabel("歌曲翻唱")
        title.setStyleSheet(
            "color: white; font-size: 16px; font-weight: bold;"
            " background: transparent; border: none;")
        hdr_lay.addWidget(title)
        sub = QLabel("上传歌曲 → AI 分析 → 音色推荐 → 一键翻唱")
        sub.setStyleSheet(
            f"color: {t.color_text_muted}; font-size: {t.font_size_xs}pt;"
            " background: transparent; border: none;")
        hdr_lay.addWidget(sub)
        hdr_lay.addStretch()
        root.addWidget(hdr)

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

        # body
        splitter = QSplitter(Qt.Horizontal)
        splitter.setHandleWidth(1)
        splitter.setStyleSheet(f"QSplitter::handle {{ background-color: {t.color_border}; }}")

        self._left_stack = QStackedWidget()
        self._left_stack.setStyleSheet("background: transparent; border: none;")
        self._left_stack.addWidget(wrap_scroll(self._t,self._build_ai_mode()))     # 0
        self._left_stack.addWidget(wrap_scroll(self._t,self._build_manual_mode()))  # 1
        splitter.addWidget(self._left_stack)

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

    # ── AI mode ──

    def _build_ai_mode(self):
        t = self._t
        page = QWidget()
        page.setStyleSheet(f"background-color: {t.color_bg};")
        lay = QVBoxLayout(page)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(14)

        # upload
        lay.addWidget(self._build_upload_card())

        # analysis results
        self._ai_analysis = self._build_analysis_card()
        self._ai_analysis.hide()
        lay.addWidget(self._ai_analysis)

        # voice recommendations
        self._ai_recs_gb = self._build_recs_card()
        self._ai_recs_gb.hide()
        lay.addWidget(self._ai_recs_gb)

        # start button
        self._ai_start_btn = QPushButton("开始 AI 翻唱")
        self._ai_start_btn.setCursor(Qt.PointingHandCursor)
        self._ai_start_btn.setMinimumHeight(44)
        self._ai_start_btn.setStyleSheet(btn_primary(t))
        self._ai_start_btn.clicked.connect(self._start_ai_cover)
        self._ai_start_btn.setEnabled(False)
        lay.addWidget(self._ai_start_btn)

        # step indicator
        self._ai_steps = _StepIndicator(t, ["UVR分离", "变调", "音色转换", "混音"])
        self._ai_steps.hide()
        lay.addWidget(self._ai_steps)

        lay.addStretch()
        return page

    def _build_upload_card(self):
        t = self._t
        gb = QGroupBox("源音频")
        gb.setStyleSheet(self._gb_style(t))
        ul = QVBoxLayout(gb)
        ul.setContentsMargins(0, 8, 0, 0)

        self._drop_label = QLabel("拖拽歌曲文件到此处，或点击浏览")
        self._drop_label.setAlignment(Qt.AlignCenter)
        self._drop_label.setMinimumHeight(72)
        self._drop_label.setCursor(Qt.PointingHandCursor)
        self._drop_label.setStyleSheet(
            f"background-color: {t.color_surface_hover};"
            f" color: {t.color_text_muted}; border: 2px dashed {t.color_border};"
            f" border-radius: 8px; font-size: 13px;")
        self._drop_label.mousePressEvent = lambda e: self._browse_audio()
        ul.addWidget(self._drop_label)

        browse_row = QHBoxLayout()
        browse_btn = QPushButton("浏览文件...")
        browse_btn.setCursor(Qt.PointingHandCursor)
        browse_btn.setStyleSheet(btn_outline(t))
        browse_btn.clicked.connect(self._browse_audio)
        browse_row.addStretch()
        browse_row.addWidget(browse_btn)
        ul.addLayout(browse_row)

        return gb

    def _build_analysis_card(self):
        t = self._t
        gb = QGroupBox("AI 音频分析")
        gb.setStyleSheet(self._gb_style(t, "#6366f1"))
        al = QVBoxLayout(gb)
        al.setContentsMargins(0, 8, 0, 0)
        al.setSpacing(4)

        self._analysis_content = QLabel("")
        self._analysis_content.setWordWrap(True)
        self._analysis_content.setStyleSheet(
            f"color: {t.color_text_secondary}; background: transparent;"
            f" border: none; font-size: {t.font_size_md}pt;"
            f" font-family: {t.font_mono};")
        al.addWidget(self._analysis_content)

        return gb

    def _build_recs_card(self):
        t = self._t
        gb = QGroupBox("AI 音色推荐")
        gb.setStyleSheet(self._gb_style(t, "#22c55e"))
        rl = QVBoxLayout(gb)
        rl.setContentsMargins(0, 8, 0, 0)
        rl.setSpacing(6)

        self._recs_info = QLabel("")
        self._recs_info.setWordWrap(True)
        self._recs_info.setStyleSheet(
            f"color: {t.color_text_secondary}; background: transparent;"
            f" border: none; font-size: {t.font_size_sm}pt;")
        rl.addWidget(self._recs_info)

        self._recs_list = QVBoxLayout()
        self._recs_list.setSpacing(6)
        rl.addLayout(self._recs_list)

        return gb

    # ── Manual mode ──

    def _build_manual_mode(self):
        t = self._t
        page = QWidget()
        page.setStyleSheet(f"background-color: {t.color_bg};")
        lay = QVBoxLayout(page)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(14)

        # upload
        lay.addWidget(self._build_upload_card())

        # voice selection
        lay.addWidget(self._build_voice_card())

        # UVR
        lay.addWidget(self._build_uvr_card())

        # pitch
        lay.addWidget(self._build_pitch_card())

        # RVC params
        lay.addWidget(self._build_rvc_params_card())

        # mix
        lay.addWidget(self._build_mix_card())

        # start
        self._man_start_btn = QPushButton("开始翻唱")
        self._man_start_btn.setCursor(Qt.PointingHandCursor)
        self._man_start_btn.setMinimumHeight(44)
        self._man_start_btn.setStyleSheet(btn_primary(t))
        self._man_start_btn.clicked.connect(self._start_manual_cover)
        self._man_start_btn.setEnabled(False)
        lay.addWidget(self._man_start_btn)

        # steps
        self._man_steps = _StepIndicator(t, ["UVR分离", "变调", "音色转换", "混音"])
        self._man_steps.hide()
        lay.addWidget(self._man_steps)

        lay.addStretch()
        return page

    def _build_voice_card(self):
        t = self._t
        gb = QGroupBox("目标音色")
        gb.setStyleSheet(self._gb_style(t))
        vl = QVBoxLayout(gb)
        vl.setContentsMargins(0, 8, 0, 0)
        vl.setSpacing(6)

        voice_row = QHBoxLayout()
        voice_lbl = QLabel("选择音色:")
        voice_lbl.setStyleSheet(
            f"color: {t.color_text_secondary}; background: transparent;"
            f" border: none; font-size: {t.font_size_md}pt;")
        voice_row.addWidget(voice_lbl)
        self._man_voice_combo = QComboBox()
        self._man_voice_combo.setMinimumHeight(30)
        self._man_voice_combo.setStyleSheet(
            f"QComboBox {{"
            f"background-color: {t.color_surface_hover}; color: {t.color_text};"
            f"border: 1px solid {t.color_border};"
            f"border-radius: {t.radius_sm}px; padding: 4px 8px;"
            f"font-size: {t.font_size_sm}pt;"
            f"}}"
            f"QComboBox QAbstractItemView {{"
            f"background-color: {t.color_surface}; color: {t.color_text};"
            f"selection-background-color: {t.color_primary_bg};"
            f"border: 1px solid {t.color_border};"
            f"}}")
        self._populate_voices()
        voice_row.addWidget(self._man_voice_combo, 1)
        vl.addLayout(voice_row)

        engine_row = QHBoxLayout()
        engine_lbl = QLabel("引擎: RVC")
        engine_lbl.setStyleSheet(
            "color: #a78bfa; font-size: 11px; font-weight: bold;"
            " background: transparent; border: none;")
        engine_row.addWidget(engine_lbl)
        engine_row.addStretch()
        vl.addLayout(engine_row)

        return gb

    def _build_uvr_card(self):
        t = self._t
        gb = QGroupBox("UVR 人声分离")
        gb.setStyleSheet(self._gb_style(t))
        ul = QVBoxLayout(gb)
        ul.setContentsMargins(0, 8, 0, 0)
        ul.setSpacing(8)

        self._uvr_check = QCheckBox("启用 UVR 人声分离（去除伴奏）")
        self._uvr_check.setChecked(True)
        self._uvr_check.setStyleSheet(
            f"color: {t.color_text}; background: transparent;"
            f" border: none; font-size: {t.font_size_md}pt;")
        ul.addWidget(self._uvr_check)

        model_row = QHBoxLayout()
        model_lbl = QLabel("模型:")
        model_lbl.setStyleSheet(
            f"color: {t.color_text_secondary}; background: transparent;"
            f" border: none; font-size: {t.font_size_sm}pt;")
        model_row.addWidget(model_lbl)
        self._uvr_model = QComboBox()
        self._uvr_model.addItems(["demucs_ht", "demucs_ft", "demucs", "hdemucs_mmi"])
        self._uvr_model.setCurrentText("demucs_ht")
        self._uvr_model.setMaximumHeight(26)
        self._uvr_model.setStyleSheet(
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
        model_row.addWidget(self._uvr_model, 1)
        ul.addLayout(model_row)

        keep_row = QHBoxLayout()
        self._keep_bgm = QCheckBox("保留伴奏轨道（用于后续混音）")
        self._keep_bgm.setChecked(True)
        self._keep_bgm.setStyleSheet(
            f"color: {t.color_text_muted}; background: transparent;"
            f" border: none; font-size: {t.font_size_xs}pt;")
        keep_row.addWidget(self._keep_bgm)
        keep_row.addStretch()
        ul.addLayout(keep_row)

        return gb

    def _build_pitch_card(self):
        t = self._t
        gb = QGroupBox("变调")
        gb.setStyleSheet(self._gb_style(t))
        pl = QVBoxLayout(gb)
        pl.setContentsMargins(0, 8, 0, 0)
        pl.setSpacing(6)

        self._pitch_slider, self._pitch_label = self._add_slider_row(
            pl, "音高偏移", -24, 24, 0, "%+d", "半音",
            tooltip="升高或降低目标音色音调")

        info = QLabel("原调检测需要通过 AI 分析或手动指定")
        info.setStyleSheet(
            f"color: {t.color_text_muted}; font-size: {t.font_size_xs}pt;"
            " background: transparent; border: none;")
        pl.addWidget(info)

        return gb

    def _build_rvc_params_card(self):
        t = self._t
        gb = QGroupBox("RVC 参数")
        gb.setStyleSheet(self._gb_style(t))
        rl = QVBoxLayout(gb)
        rl.setContentsMargins(0, 8, 0, 0)
        rl.setSpacing(8)

        for name, lo, hi, default, fmt, unit, tip in [
            ("index_rate", 0, 100, 85, "%d%%", "", "特征检索强度，越高越像目标音色"),
            ("protect", 0, 50, 25, "%d%%", "", "清音保护，防止呼吸音被过度转换"),
        ]:
            self._add_slider_row(rl, name, lo, hi, default, fmt, unit, tooltip=tip)

        return gb

    def _build_mix_card(self):
        t = self._t
        gb = QGroupBox("混音")
        gb.setStyleSheet(self._gb_style(t))
        ml = QVBoxLayout(gb)
        ml.setContentsMargins(0, 8, 0, 0)
        ml.setSpacing(8)

        for name, lo, hi, default, fmt, unit, tip in [
            ("人声音量", 0, 100, 80, "%d%%", "", "输出中人声的音量占比"),
            ("伴奏音量", 0, 100, 90, "%d%%", "", "输出中伴奏的音量占比"),
            ("混响", 0, 50, 15, "%d%%", "", "添加混响效果"),
        ]:
            self._add_slider_row(ml, name, lo, hi, default, fmt, unit, tooltip=tip)

        # EQ row
        eq_row = QHBoxLayout()
        eq_row.setSpacing(6)
        for band in ["低音", "中音", "高音"]:
            sub = QHBoxLayout()
            lbl = QLabel(band)
            lbl.setStyleSheet(
                f"color: {t.color_text_muted}; background: transparent;"
                f" border: none; font-size: {t.font_size_xs}pt;")
            sub.addWidget(lbl)
            cb = QComboBox()
            cb.addItems(["-6", "-3", "0", "+3", "+6"])
            cb.setCurrentText("0")
            cb.setMaximumHeight(24)
            cb.setStyleSheet(
                f"QComboBox {{"
                f"background-color: {t.color_surface_hover}; color: {t.color_text};"
                f"border: 1px solid {t.color_border};"
                f"border-radius: {t.radius_sm}px; padding: 2px 4px;"
                f"font-size: {t.font_size_xs}pt;"
                f"}}"
                f"QComboBox QAbstractItemView {{"
                f"background-color: {t.color_surface}; color: {t.color_text};"
                f"selection-background-color: {t.color_primary_bg};"
                f"border: 1px solid {t.color_border};"
                f"}}")
            sub.addWidget(cb)
            eq_row.addLayout(sub)
        ml.addLayout(eq_row)

        return gb

    # ── Right panel ──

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

        inner = QWidget()
        inner.setStyleSheet(f"background-color: #0d0d12;")
        il = QVBoxLayout(inner)
        il.setContentsMargins(0, 0, 0, 0)
        il.setSpacing(0)

        # preview header
        prev_hdr = QWidget()
        prev_hdr.setStyleSheet(
            f"background-color: #0d0d12; border-bottom: 1px solid {t.color_border};")
        prev_hdr.setFixedHeight(40)
        ph_lay = QHBoxLayout(prev_hdr)
        ph_lay.setContentsMargins(12, 0, 12, 0)
        ph_lbl = QLabel("输出预览")
        ph_lbl.setStyleSheet(
            "color: white; font-size: 13px; font-weight: bold;"
            " background: transparent; border: none;")
        ph_lay.addWidget(ph_lbl)
        ph_lay.addStretch()
        il.addWidget(prev_hdr)

        # preview body
        prev_body = QWidget()
        prev_body.setStyleSheet("background-color: #0d0d12;")
        pbl = QVBoxLayout(prev_body)
        pbl.setContentsMargins(12, 12, 12, 12)
        pbl.setSpacing(8)

        # original
        orig_gb = QGroupBox("原始音频")
        orig_gb.setStyleSheet(self._gb_style(t))
        ol = QVBoxLayout(orig_gb)
        ol.setContentsMargins(0, 8, 0, 0)
        self._orig_info = QLabel("未选择文件")
        self._orig_info.setStyleSheet(
            f"color: {t.color_text_muted}; background: transparent;"
            f" border: none; font-size: {t.font_size_sm}pt;")
        ol.addWidget(self._orig_info)
        self._orig_play = QPushButton("▶ 播放原曲")
        self._orig_play.setCursor(Qt.PointingHandCursor)
        self._orig_play.setEnabled(False)
        self._orig_play.setStyleSheet(btn_outline(t))
        self._orig_play.clicked.connect(lambda: self.play_requested.emit(self._audio_path if self._audio_path else ""))
        ol.addWidget(self._orig_play)
        pbl.addWidget(orig_gb)

        # result
        res_gb = QGroupBox("翻唱结果")
        res_gb.setStyleSheet(self._gb_style(t, "#22c55e"))
        rl = QVBoxLayout(res_gb)
        rl.setContentsMargins(0, 8, 0, 0)
        rl.setSpacing(6)

        self._result_info = QLabel("等待翻唱...")
        self._result_info.setWordWrap(True)
        self._result_info.setStyleSheet(
            f"color: {t.color_text_muted}; background: transparent;"
            f" border: none; font-size: {t.font_size_sm}pt;")
        rl.addWidget(self._result_info)

        # Progress bar
        self._result_progress = QSlider(Qt.Horizontal)
        self._result_progress.setRange(0, 1000)
        self._result_progress.setValue(0)
        self._result_progress.setEnabled(False)
        self._result_progress.setStyleSheet(
            f"QSlider::groove:horizontal {{"
            f"background: {t.color_border}; height: 4px; border-radius: 2px;"
            f"}}"
            f"QSlider::handle:horizontal {{"
            f"background: #34d399; width: 10px; height: 10px;"
            f"margin: -3px 0; border-radius: 5px;"
            f"}}"
            f"QSlider::sub-page:horizontal {{"
            f"background: #34d399; height: 4px; border-radius: 2px;"
            f"}}")
        self._result_progress.sliderPressed.connect(self._on_seek_press)
        self._result_progress.sliderReleased.connect(self._on_seek_release)
        self._result_progress.sliderMoved.connect(self._on_seek_move)
        rl.addWidget(self._result_progress)

        # Time labels
        time_row = QHBoxLayout()
        time_row.setSpacing(0)
        self._time_current = QLabel("00:00")
        self._time_current.setStyleSheet(
            f"color: {t.color_text_muted}; font-size: 9px;"
            " background: transparent; border: none;")
        time_row.addWidget(self._time_current)
        time_row.addStretch()
        self._time_total = QLabel("00:00")
        self._time_total.setStyleSheet(
            f"color: {t.color_text_muted}; font-size: 9px;"
            " background: transparent; border: none;")
        time_row.addWidget(self._time_total)
        rl.addLayout(time_row)

        # Playback controls row
        ctrl_row = QHBoxLayout()
        ctrl_row.setSpacing(6)

        self._result_play = QPushButton("▶ 播放")
        self._result_play.setCursor(Qt.PointingHandCursor)
        self._result_play.setEnabled(False)
        self._result_play.setFixedSize(72, 30)
        self._result_play.setStyleSheet(
            f"QPushButton {{"
            f"background-color: rgba(34,197,94,0.12); color: #34d399;"
            f"border: 2px solid #34d399; border-radius: {t.radius_md}px;"
            f"font-size: {t.font_size_sm}pt; font-weight: bold; padding: 4px 10px;"
            f"}}"
            f"QPushButton:hover {{ background-color: rgba(34,197,94,0.20); }}"
            f"QPushButton:disabled {{"
            f"border-color: rgba(255,255,255,0.1); color: rgba(255,255,255,0.25);"
            f"}}")
        self._result_play.clicked.connect(self._toggle_result_playback)
        ctrl_row.addWidget(self._result_play)

        # Volume
        vol_lbl = QLabel("🔊")
        vol_lbl.setStyleSheet("background:transparent; border:none; font-size:11px;")
        ctrl_row.addWidget(vol_lbl)
        self._result_volume = QSlider(Qt.Horizontal)
        self._result_volume.setRange(0, 100)
        self._result_volume.setValue(80)
        self._result_volume.setFixedWidth(60)
        self._result_volume.setStyleSheet(
            f"QSlider::groove:horizontal {{"
            f"background: {t.color_border}; height: 3px; border-radius: 1px;"
            f"}}"
            f"QSlider::handle:horizontal {{"
            f"background: #34d399; width: 8px; height: 8px;"
            f"margin: -2px 0; border-radius: 4px;"
            f"}}"
            f"QSlider::sub-page:horizontal {{"
            f"background: #34d399; height: 3px; border-radius: 1px;"
            f"}}")
        self._result_volume.valueChanged.connect(self._on_volume_changed)
        ctrl_row.addWidget(self._result_volume)
        ctrl_row.addStretch()

        self._export_btn = QPushButton("📥 导出")
        self._export_btn.setCursor(Qt.PointingHandCursor)
        self._export_btn.setEnabled(False)
        self._export_btn.setStyleSheet(btn_primary(t))
        self._export_btn.clicked.connect(self._export_result)
        ctrl_row.addWidget(self._export_btn)
        rl.addLayout(ctrl_row)

        self._redo_btn = QPushButton("🔄 重新生成")
        self._redo_btn.setCursor(Qt.PointingHandCursor)
        self._redo_btn.setEnabled(False)
        self._redo_btn.setStyleSheet(btn_outline(t))
        self._redo_btn.clicked.connect(self._on_redo)
        rl.addWidget(self._redo_btn)

        pbl.addWidget(res_gb)
        pbl.addStretch()
        il.addWidget(prev_body)

        # log section
        log_hdr = QWidget()
        log_hdr.setStyleSheet(
            f"background-color: #0d0d12; border-bottom: 1px solid {t.color_border};"
            f"border-top: 1px solid {t.color_border};")
        log_hdr.setFixedHeight(36)
        lh_lay = QHBoxLayout(log_hdr)
        lh_lay.setContentsMargins(12, 0, 12, 0)
        log_lbl = QLabel("处理日志")
        log_lbl.setStyleSheet(
            "color: white; font-size: 12px; font-weight: bold;"
            " background: transparent; border: none;")
        lh_lay.addWidget(log_lbl)
        lh_lay.addStretch()
        clear_btn = QPushButton("清空")
        clear_btn.setCursor(Qt.PointingHandCursor)
        clear_btn.setStyleSheet(
            "QPushButton {"
            "background: transparent; color: rgba(255,255,255,0.4);"
            "border: 1px solid rgba(255,255,255,0.1); border-radius: 4px;"
            "padding: 3px 8px; font-size: 10px;"
            "}"
            "QPushButton:hover { color: white; border-color: rgba(255,255,255,0.3); }")
        lh_lay.addWidget(clear_btn)
        il.addWidget(log_hdr)

        self._log_area = QScrollArea()
        self._log_area.setWidgetResizable(True)
        self._log_area.setFrameShape(QFrame.NoFrame)
        self._log_area.setMinimumHeight(120)
        self._log_area.setStyleSheet(
            "QScrollArea { background-color: #0d0d12; border: none; }")

        self._log_inner = QWidget()
        self._log_inner.setStyleSheet("background-color: #0d0d12;")
        self._log_layout = QVBoxLayout(self._log_inner)
        self._log_layout.setContentsMargins(8, 6, 8, 6)
        self._log_layout.setSpacing(1)
        self._log_layout.addStretch()
        self._log_area.setWidget(self._log_inner)
        il.addWidget(self._log_area, 1)

        self.log_signal.connect(self._append_log)

        scroll.setWidget(inner)
        lay.addWidget(scroll)
        return panel

    # ── mode switching ──

    def _switch_mode(self, idx):
        self._stop_playback()
        self._mode = idx
        self._left_stack.setCurrentIndex(idx)

    # ── file handling ──

    def _browse_audio(self):
        path, _ = frameless_file_open(
            self, "选择歌曲文件", "",
            "音频文件 (*.wav *.mp3 *.flac *.ogg *.m4a *.aac *.opus);;"
            "所有文件 (*.*)")
        if path:
            self._stop_playback()
            self._audio_path = path
            basename = os.path.basename(path)
            if len(basename) > 28:
                basename = basename[:26] + "…"
            self._drop_label.setText(basename)
            self._drop_label.setStyleSheet(
                f"background-color: {self._t.color_surface_hover};"
                f" color: {self._t.color_text}; border: 2px solid {self._t.color_primary};"
                f" border-radius: 8px; font-size: 13px; font-weight: bold;")

            self._orig_info.setText(os.path.basename(path))
            self._orig_play.setEnabled(True)

            self._log(f"已选择: {os.path.basename(path)}")

            if self._mode == 0:
                self._run_analysis()
            else:
                self._man_start_btn.setEnabled(True)

    def _populate_voices(self):
        self._man_voice_combo.clear()
        rvc = EngineRegistry.get("rvc").get_voices()
        for name in rvc:
            self._man_voice_combo.addItem(f"{name}", (name, rvc.get(name, {})))

    # ── AI analysis ──

    def _run_analysis(self):
        self._status.setText("● AI 正在分析音频...")
        self._log("[AI] 开始分析音频特征...")
        # Show basic file info immediately (soundfile is fast)
        if self._audio_path:
            try:
                import soundfile as sf
                info = sf.info(self._audio_path)
                dur_str = f"{info.duration:.1f}s" if info.duration < 60 else f"{info.duration/60:.1f}min"
                ch_str = "单声道" if info.channels == 1 else f"{info.channels}ch"
                fmt = os.path.splitext(self._audio_path)[1].upper().lstrip(".")
                text = (
                    f"文件:  {os.path.basename(self._audio_path)}\n"
                    f"格式:  {fmt}\n"
                    f"时长:  {dur_str}\n"
                    f"采样:  {info.samplerate/1000:.0f}kHz / {ch_str}\n\n"
                    "正在提取音乐特征 (BPM/音高/能量)..."
                )
            except Exception:
                text = f"文件:  {os.path.basename(self._audio_path)}\n无法读取详细信息"
        else:
            text = "未选择文件"

        self._analysis_content.setText(text)
        self._ai_analysis.show()

        # Background: deep audio analysis → voice recommendation
        if self._audio_path:
            self._status.setText("● AI 正在提取音乐特征并搜索匹配音色...")
            self._log("[AI] 提取音频音乐特征 (BPM/音高/能量/亮度)...")
            threading.Thread(target=self._run_voice_search,
                             args=(self._audio_path,), daemon=True).start()
        else:
            self._log("[AI] 分析完成，未选择文件")

    def _run_voice_search(self, audio_path):
        try:
            # Step 1: Fast musical feature analysis (< 10s, no UVR)
            analysis_result = analyze_song_audio.invoke({"audio_path": audio_path})
            self.log_signal.emit(f"[AI] 音频分析完成:\n{analysis_result}")

            self.analysis_ready.emit(analysis_result)

            # Step 2: Agent generates search keywords from features
            self.status_update.emit("● AI 正在判断歌曲风格...")
            self._log("[AI] 将分析结果交给 Agent 判断歌曲风格...")

            keyword_prompt = (
                "以下是一首歌曲的音频分析数据：\n\n"
                f"{analysis_result}\n\n"
                "请根据这些特征，判断这首歌适合什么风格的人声翻唱，"
                "输出3-5个搜索关键词（用空格分隔），用于搜索RVC音色库。"
                "只输出关键词，不要其他内容。"
                "可用标签参考: 女声 男声 高音 燃曲 快节奏 抒情 慢歌 温柔 有力 清亮 元气 热血 空灵 温暖"
            )
            agent_result = run_agent(keyword_prompt)
            keywords = agent_result.get("result", "").strip()
            self.log_signal.emit(f"[AI Agent] 生成搜索关键词: {keywords}")
            self.status_update.emit(f"● AI 正在搜索匹配「{keywords}」的 RVC 音色...")

            # Step 3: Call recommend_cover_voice with agent-generated keywords
            result = recommend_cover_voice.invoke(
                {"description": keywords, "top_n": 5})
            self.log_signal.emit(f"[AI] {result}")

            # Parse result into cards
            lines = result.strip().split("\n")
            recs = []
            for line in lines:
                m = re.match(
                    r"\s*\d+\.\s*\[(RVC)\]\s*(.+?)\s*—\s*(.+)", line)
                if m:
                    name_v = m.group(2).strip()
                    reason = m.group(3).strip()
                    score = 95 - (len(recs) * 10)
                    recs.append((name_v, "rvc", score, reason, len(recs) == 0))
            self.recs_ready.emit(recs, keywords)

            # Step 4: Start background UVR caching (so cover pipeline can reuse)
            threading.Thread(target=self._prime_uvr_cache,
                             args=(audio_path,), daemon=True).start()
        except Exception as e:
            self.log_signal.emit(f"[AI] 分析失败: {e}")

    def _prime_uvr_cache(self, audio_path):
        """Run UVR in background and cache results for cover pipeline reuse."""
        try:
            import hashlib
            _pr = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            if _pr not in __import__('sys').path:
                __import__('sys').path.insert(0, _pr)
            from engine import run_uvr, PROJECT_ROOT
            audio_hash = hashlib.md5(audio_path.encode()).hexdigest()[:12]
            uvr_cache = os.path.join(PROJECT_ROOT, "output", ".uvr_cache", audio_hash)
            os.makedirs(uvr_cache, exist_ok=True)
            vocal_path = os.path.join(uvr_cache, "vocals.wav")
            acc_path = os.path.join(uvr_cache, "accompaniment.wav")
            if not os.path.exists(vocal_path):
                self.log_signal.emit("[后台] 预分离人声以便加速翻唱...")
                vp, ap = run_uvr(audio_path, uvr_cache)
                import shutil
                if vp != vocal_path:
                    shutil.copy2(vp, vocal_path)
                    shutil.copy2(ap, acc_path)
                self.log_signal.emit("[后台] 人声预分离完成 ✓")
            self._uvr_vocal = vocal_path
            self._uvr_bgm = acc_path
        except Exception as e:
            self.log_signal.emit(f"[后台] 预分离失败: {e}")

    def _show_recommendations(self, recs, description=""):
        t = self._t
        # clear old recs
        while self._recs_list.count():
            w = self._recs_list.takeAt(0)
            if w.widget():
                w.widget().deleteLater()

        if not recs:
            self._recs_info.setText(
                f"未找到匹配「{description}」的音色，"
                "请在手动模式中直接选择 RVC 音色")
        else:
            for name, eng, match, reason, top in recs:
                card = _VoiceRecommendCard(t, name, eng, match, reason, top)
                card.selected.connect(self._on_voice_selected)
                self._recs_list.addWidget(card)
            self._recs_info.setText(
                f"AI 推荐 — 共 {len(recs)} 个音色，按匹配度排序")

        self._ai_recs_gb.show()
        self._status.setText("● 请选择推荐音色" if recs else "● 未找到匹配音色")

    def _on_voice_selected(self, data):
        eng, name = data
        self._selected_voice = (eng, name)
        self._ai_start_btn.setEnabled(True)
        self._status.setText(f"● 已选择: {name} — 点击开始 AI 翻唱")
        self._log(f"[AI] 用户选择音色: {name}")

    # ── cover actions ──

    def _start_ai_cover(self):
        self._do_cover(self._ai_steps)

    def _start_manual_cover(self):
        self._do_cover(self._man_steps)

    def _do_cover(self, steps_widget):
        if self._busy:
            return
        if not self._audio_path:
            self._status.setText("● 请先选择歌曲文件")
            return
        self._busy = True

        # Resolve voice name
        if self._mode == 1:  # manual
            voice_name = self._man_voice_combo.currentData()[0]
        else:  # AI
            voice_name = self._selected_voice[1] if self._selected_voice else ""

        if not voice_name:
            self._status.setText("● 请先选择目标音色")
            self._busy = False
            return

        self._cover_steps = steps_widget
        steps_widget.show()
        self._progress.show()
        self._log(f"开始翻唱: {os.path.basename(self._audio_path)}")
        self._log(f"目标音色: {voice_name}")

        # Reset step indicators
        for i in range(4):
            steps_widget.set_step(i, "pending")
        steps_widget.set_step(0, "active")

        # Read manual params
        pitch = self._pitch_slider.value() if hasattr(self, '_pitch_slider') else 0
        uvr_enabled = self._uvr_check.isChecked() if hasattr(self, '_uvr_check') else True
        mix_enabled = self._keep_bgm.isChecked() if hasattr(self, '_keep_bgm') else True

        self._status.setText("● 启动翻唱管线...")

        step_map = {"UVR": 0, "Pitch": 1, "RVC": 2, "Mix": 3}

        def on_progress(step, msg):
            idx = step_map.get(step, -1)
            if idx >= 0:
                self.step_signal.emit(idx, "active")
                self.status_update.emit(f"● {msg}")
            self._log(f"[{step}] {msg}")

        def on_done(result):
            self.cover_done.emit(result, voice_name)

        self._redo_voice = voice_name
        self._redo_pitch = pitch
        self._redo_uvr = uvr_enabled
        self._redo_steps = steps_widget

        agent = SongCoverAgent()
        agent.run_async(
            audio_path=self._audio_path,
            voice_name=voice_name,
            pitch=pitch,
            uvr_enabled=uvr_enabled,
            mix_enabled=mix_enabled,
            progress_cb=on_progress,
            log_cb=lambda msg: self._log(msg),
            done_cb=on_done,
            pre_vocal=getattr(self, '_uvr_vocal', ''),
            pre_bgm=getattr(self, '_uvr_bgm', ''),
        )

    def _on_step_update(self, idx, status):
        if hasattr(self, '_cover_steps'):
            self._cover_steps.set_step(idx, status)

    def _on_cover_done(self, result, voice_name):
        self._busy = False
        self._progress.hide()
        if result.get("success"):
            if hasattr(self, '_cover_steps'):
                for i in range(4):
                    self._cover_steps.set_step(i, "done")
            self._output_path = result["output_path"]
            self._result_info.setText(
                f"✓ {os.path.basename(self._output_path)}\n\n"
                f"音色: {voice_name}\n管线: UVR → Pitch → RVC → Mix")
            self._result_play.setEnabled(True)
            self._result_progress.setEnabled(True)
            self._result_progress.setValue(0)
            self._export_btn.setEnabled(True)
            self._redo_btn.setEnabled(True)
            self._log(f"翻唱完成 → {self._output_path}")
        else:
            error = result.get("error", "Unknown error")
            self._log(f"ERROR: {error}")

    # ── Result playback ──

    def _load_player(self, path):
        import soundfile as sf
        import numpy as np
        audio, sr = sf.read(path, always_2d=True)
        audio = audio.mean(axis=1)
        dur = len(audio) / sr
        total_str = f"{int(dur//60):02d}:{int(dur%60):02d}"
        self._time_total.setText(total_str)
        self._time_current.setText("00:00")
        self._result_progress.setValue(0)
        return audio.astype(np.float32), sr

    def _toggle_result_playback(self):
        if self._player and self._player["playing"]:
            self._pause_playback()
        elif self._player and self._player.get("paused"):
            self._resume_playback()
        else:
            self._start_playback()

    def _start_playback(self):
        import sounddevice as sd
        import numpy as np
        if not self._output_path or not os.path.exists(self._output_path):
            return
        try:
            audio, sr = self._load_player(self._output_path)
        except Exception:
            return
        self._player = {
            "audio": audio, "sr": sr, "idx": [0],
            "playing": True, "paused": False, "stream": None,
            "seeking": False,
        }
        self._result_play.setText("⏸ 暂停")
        self._result_play.setStyleSheet(self._result_play.styleSheet().replace(
            "#34d399", "#eab308").replace("rgba(34,197,94,", "rgba(234,179,8,"))
        self._player_timer.start()

        vol = self._result_volume.value() / 100.0
        scaled = audio * vol

        def callback(outdata, frames, _time_info, _status):
            if self._player is None or not self._player["playing"]:
                raise sd.CallbackStop()
            remaining = len(scaled) - self._player["idx"][0]
            if remaining <= 0:
                raise sd.CallbackStop()
            n = min(frames, remaining)
            outdata[:n, 0] = scaled[self._player["idx"][0]:self._player["idx"][0] + n]
            if n < frames:
                outdata[n:, 0] = 0
            self._player["idx"][0] += n

        def finished():
            QTimer.singleShot(0, self._on_playback_finished)

        stream = sd.OutputStream(
            samplerate=sr, channels=1, callback=callback,
            blocksize=1024, finished_callback=finished)
        stream.start()
        self._player["stream"] = stream

    def _pause_playback(self):
        if not self._player or not self._player["stream"]:
            return
        self._player["playing"] = False
        self._player["paused"] = True
        self._player_timer.stop()
        self._result_play.setText("▶ 播放")
        self._result_play.setStyleSheet(self._result_play.styleSheet().replace(
            "#eab308", "#34d399").replace("rgba(234,179,8,", "rgba(34,197,94,"))

    def _resume_playback(self):
        import sounddevice as sd
        import numpy as np
        if not self._player or not self._player.get("paused"):
            return
        audio = self._player["audio"]
        sr = self._player["sr"]
        idx = self._player["idx"]
        vol = self._result_volume.value() / 100.0
        scaled = audio * vol

        def callback(outdata, frames, _time_info, _status):
            if self._player is None or not self._player["playing"]:
                raise sd.CallbackStop()
            remaining = len(scaled) - idx[0]
            if remaining <= 0:
                raise sd.CallbackStop()
            n = min(frames, remaining)
            outdata[:n, 0] = scaled[idx[0]:idx[0] + n]
            if n < frames:
                outdata[n:, 0] = 0
            idx[0] += n

        def finished():
            QTimer.singleShot(0, self._on_playback_finished)

        stream = sd.OutputStream(
            samplerate=sr, channels=1, callback=callback,
            blocksize=1024, finished_callback=finished)
        stream.start()
        self._player["stream"] = stream
        self._player["playing"] = True
        self._player["paused"] = False
        self._result_play.setText("⏸ 暂停")
        self._result_play.setStyleSheet(self._result_play.styleSheet().replace(
            "#34d399", "#eab308").replace("rgba(34,197,94,", "rgba(234,179,8,"))
        self._player_timer.start()

    def _stop_playback(self):
        self._player_timer.stop()
        if self._player and self._player.get("stream"):
            try:
                self._player["stream"].abort()
            except Exception:
                pass
        self._player = None
        self._result_play.setText("▶ 播放")
        self._result_play.setStyleSheet(self._result_play.styleSheet().replace(
            "#eab308", "#34d399").replace("rgba(234,179,8,", "rgba(34,197,94,"))
        self._result_progress.setValue(0)
        self._time_current.setText("00:00")

    def _on_playback_finished(self):
        self._player_timer.stop()
        self._player = None
        self._result_play.setText("▶ 播放")
        self._result_play.setStyleSheet(self._result_play.styleSheet().replace(
            "#eab308", "#34d399").replace("rgba(234,179,8,", "rgba(34,197,94,"))
        self._result_progress.setValue(0)
        self._time_current.setText("00:00")

    def _update_progress(self):
        if not self._player or not self._player.get("playing"):
            return
        audio = self._player["audio"]
        idx = self._player["idx"][0]
        total = len(audio)
        if total > 0:
            pos = int(idx / total * 1000)
            self._result_progress.blockSignals(True)
            self._result_progress.setValue(pos)
            self._result_progress.blockSignals(False)
            secs = idx / self._player["sr"]
            self._time_current.setText(f"{int(secs//60):02d}:{int(secs%60):02d}")

    def _on_seek_press(self):
        if self._player:
            self._player["seeking"] = True

    def _on_seek_release(self):
        if self._player:
            self._player["seeking"] = False
            val = self._result_progress.value()
            self._seek_to(val)

    def _on_seek_move(self, val):
        if self._player and self._player.get("seeking"):
            audio = self._player["audio"]
            secs = val / 1000.0 * len(audio) / self._player["sr"]
            self._time_current.setText(f"{int(secs//60):02d}:{int(secs%60):02d}")

    def _seek_to(self, val):
        if not self._player:
            return
        audio = self._player["audio"]
        new_idx = int(val / 1000.0 * len(audio))
        self._player["idx"][0] = new_idx

    def _on_volume_changed(self, _vol):
        if self._player and self._player.get("playing") and not self._player.get("seeking"):
            idx = self._player["idx"][0]
            try:
                self._player["stream"].abort()
            except Exception:
                pass
            self._resume_playback()  # re-creates stream with new volume from current position

    def _export_result(self):
        if not self._output_path or not os.path.exists(self._output_path):
            self._log("没有可导出的翻唱结果")
            return
        from PySide6.QtWidgets import QFileDialog
        dest, _ = QFileDialog.getSaveFileName(
            self, "导出翻唱文件",
            os.path.basename(self._output_path),
            "WAV 音频 (*.wav)")
        if dest:
            import shutil
            shutil.copy2(self._output_path, dest)
            self._log(f"已导出到: {dest}")

    def _on_redo(self):
        if not hasattr(self, '_redo_voice') or not self._audio_path:
            return
        self._stop_playback()
        self._busy = False
        self._do_cover(self._redo_steps)

    def _log(self, msg):
        self.log_signal.emit(msg)

    def _append_log(self, msg):
        t = self._t
        lbl = QLabel(msg)
        lbl.setWordWrap(True)
        lbl.setStyleSheet(
            f"color: {t.color_text_secondary}; font-size: 10px;"
            f" font-family: {t.font_mono}; background: transparent; border: none;"
            f" padding: 1px 0;")
        cnt = self._log_layout.count()
        self._log_layout.insertWidget(max(0, cnt - 1), lbl)
        # Limit log entries to prevent unbounded memory growth
        while self._log_layout.count() > 202:  # 200 entries + stretch
            w = self._log_layout.takeAt(0)
            if w.widget():
                w.widget().deleteLater()

    # ── shared widgets ──

    def _add_slider_row(self, parent, label, lo, hi, default, fmt, unit, tooltip=""):
        t = self._t
        row = QWidget()
        row.setStyleSheet("background: transparent;")
        rl = QHBoxLayout(row)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(8)

        lbl = QLabel(label)
        lbl.setFixedWidth(90)
        lbl.setStyleSheet(
            f"color: {t.color_text_secondary}; font-size: {t.font_size_sm}pt;"
            " background: transparent; border: none;")
        if tooltip:
            lbl.setToolTip(tooltip)
        rl.addWidget(lbl)

        s = QSlider(Qt.Horizontal)
        s.setRange(lo, hi)
        s.setValue(default)
        if tooltip:
            s.setToolTip(tooltip)
        rl.addWidget(s, 1)

        val = QLabel()
        val.setFixedWidth(60)
        if tooltip:
            val.setToolTip(tooltip)
        val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        val.setStyleSheet(
            f"color: {t.color_primary}; font-size: {t.font_size_sm}pt;"
            f"font-weight: bold; background: transparent; border: none;")
        s.valueChanged.connect(lambda v: val.setText(f"{fmt % v}{unit}"))
        val.setText(f"{fmt % default}{unit}")
        rl.addWidget(val)

        parent.addWidget(row)
        return s, val

    def _gb_style(self, t, accent=None):
        color = accent or t.color_primary
        return (
            f"QGroupBox {{"
            f"background-color: {t.color_surface};"
            f"border: 1px solid {color}44;"
            f"border-radius: {t.radius_md}px; margin-top: 10px;"
            f"padding: 14px; padding-top: 22px;"
            f"font-weight: bold; font-size: {t.font_size_sm}pt; color: {color};"
            f"}}"
            f"QGroupBox::title {{"
            f"subcontrol-origin: margin; left: 12px;"
            f"padding: 0 6px; color: {color};"
            f"background-color: {t.color_surface};"
            f"}}"
        )

    def refresh_theme(self, tokens):
        self._t = tokens
