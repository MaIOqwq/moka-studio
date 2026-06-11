"""Realtime voice changer page — microphone → VAD → RVC → output."""
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QSplitter,
    QPushButton, QLabel, QScrollArea,
    QFrame, QGroupBox, QSlider, QCheckBox, QComboBox,
    QGraphicsDropShadowEffect,
)
from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtGui import QColor

from engines import EngineRegistry

import os as _os
import threading
from math import log10 as _log10


class RealtimeVC(QWidget):
    """Realtime voice changer — mic input, VAD, RVC processing, live output."""

    log_signal = Signal(str)
    engine_ready = Signal(str)
    engine_failed = Signal(str)

    def __init__(self, tokens, parent=None):
        super().__init__(parent)
        self._t = tokens
        self._active = False
        self._engine = None
        self._virtual_checked = False
        self._monitor_timer = QTimer(self)
        self._monitor_timer.timeout.connect(self._monitor_tick)
        self.engine_ready.connect(self._on_engine_ready)
        self.engine_failed.connect(self._on_engine_failed)
        self._build()

    def _build(self):
        t = self._t
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        from ..engine_status_banner import EngineStatusBanner
        self._engine_banner = EngineStatusBanner(["rvc"])
        self._engine_banner.setup_requested.connect(self._on_engine_setup)
        root.addWidget(self._engine_banner)

        hdr = QWidget()
        hdr.setStyleSheet(
            f"background-color: {t.color_bg}; border-bottom: 1px solid {t.color_border};")
        hdr_lay = QHBoxLayout(hdr)
        hdr_lay.setContentsMargins(20, 0, 20, 0)
        title = QLabel("实时变声")
        title.setStyleSheet(
            "color: white; font-size: 16px; font-weight: bold;"
            " background: transparent; border: none;")
        hdr_lay.addWidget(title)
        sub = QLabel("麦克风输入 → VAD 检测 → 音色转换 → 实时输出")
        sub.setStyleSheet(
            f"color: {t.color_text_muted}; font-size: 11px;"
            " background: transparent; border: none;")
        hdr_lay.addWidget(sub)
        hdr_lay.addStretch()
        hdr.setFixedHeight(56)
        root.addWidget(hdr)

        splitter = QSplitter(Qt.Horizontal)
        splitter.setHandleWidth(1)
        splitter.setStyleSheet(
            f"QSplitter::handle {{ background-color: {t.color_border}; }}")

        left = self._build_config(t)
        splitter.addWidget(left)

        right = self._build_monitor(t)
        splitter.addWidget(right)

        splitter.setSizes([580, 360])
        root.addWidget(splitter, 1)

    def _build_config(self, t):
        panel = QWidget()
        panel.setStyleSheet(f"background-color: {t.color_bg};")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)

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
        cl.setContentsMargins(20, 16, 20, 16)
        cl.setSpacing(14)

        # ── Device selection ──
        dev_gb = QGroupBox("音频设备")
        dev_gb.setStyleSheet(self._gb_style(t))
        dl = QVBoxLayout(dev_gb)
        dl.setContentsMargins(0, 8, 0, 0)
        dl.setSpacing(8)

        self._input_devices, self._input_combo = self._add_device_row(
            dl, "输入设备 (麦克风)", *self._list_input_devices())
        self._output_devices, self._output_combo = self._add_device_row(
            dl, "输出设备 (虚拟设备)", *self._list_output_devices())
        self._add_shadow(dev_gb)
        cl.addWidget(dev_gb)

        # ── Voice selection ──
        voice_gb = QGroupBox("目标音色")
        voice_gb.setStyleSheet(self._gb_style(t))
        vl = QVBoxLayout(voice_gb)
        vl.setContentsMargins(0, 8, 0, 0)
        vl.setSpacing(8)

        voice_row = QHBoxLayout()
        voice_lbl = QLabel("选择音色:")
        voice_lbl.setStyleSheet(
            f"color: {t.color_text_secondary}; background: transparent;"
            f" border: none; font-size: 12px;")
        voice_row.addWidget(voice_lbl)
        self._voice_combo = QComboBox()
        self._voice_combo.setMinimumHeight(32)
        self._voice_combo.setMinimumWidth(200)
        self._populate_voices()
        voice_row.addWidget(self._voice_combo, 1)
        vl.addLayout(voice_row)

        engine_row = QHBoxLayout()
        engine_lbl = QLabel("引擎:")
        engine_lbl.setStyleSheet(
            f"color: {t.color_text_muted}; font-size: 11px;"
            " background: transparent; border: none;")
        engine_row.addWidget(engine_lbl)
        eng_tag = QLabel("RVC")
        eng_tag.setStyleSheet(
            "color: #a78bfa; font-size: 11px; font-weight: bold;"
            " background: transparent; border: none;")
        engine_row.addWidget(eng_tag)
        # CUDA status indicator
        self._cuda_tag = QLabel("")
        self._cuda_tag.setStyleSheet(
            "font-size: 10px; background: transparent; border: none;"
            " padding: 1px 6px; border-radius: 3px;")
        engine_row.addWidget(self._cuda_tag)
        engine_row.addStretch()
        vl.addLayout(engine_row)
        self._add_shadow(voice_gb)
        cl.addWidget(voice_gb)

        # ── VAD settings ──
        vad_gb = QGroupBox("语音活动检测 (VAD)")
        vad_gb.setStyleSheet(self._gb_style(t))
        vad_lay = QVBoxLayout(vad_gb)
        vad_lay.setContentsMargins(0, 8, 0, 0)
        vad_lay.setSpacing(10)

        self._vad_check = QCheckBox("启用 VAD 自动检测（仅在有声音时处理）")
        self._vad_check.setChecked(True)
        self._vad_check.setStyleSheet(
            f"color: {t.color_text}; background: transparent;"
            f" border: none; font-size: 12px;")
        vad_lay.addWidget(self._vad_check)

        self._vad_thresh_slider, self._vad_thresh_label = self._add_slider_row(
            vad_lay, "灵敏度阈值", 10, 90, 50, "%d%%", "",
            tooltip="值越低越敏感，越容易触发语音检测。50% 为默认。")
        self._vad_silence_slider, self._vad_silence_label = self._add_slider_row(
            vad_lay, "静音超时", 100, 2000, 600, "%d ms", "",
            tooltip="连续静音超过此时间后停止处理，减少资源消耗。")
        self._add_shadow(vad_gb)
        cl.addWidget(vad_gb)

        # ── Effects ──
        fx_gb = QGroupBox("实时效果")
        fx_gb.setStyleSheet(self._gb_style(t))
        fx_lay = QVBoxLayout(fx_gb)
        fx_lay.setContentsMargins(0, 8, 0, 0)
        fx_lay.setSpacing(10)

        self._pitch_slider, self._pitch_label = self._add_slider_row(
            fx_lay, "音高偏移", -24, 24, 0, "%+d", "半音",
            tooltip="实时调整输出音高，0 为原始音高")
        self._formant_slider, self._formant_label = self._add_slider_row(
            fx_lay, "共振峰", -10, 10, 0, "%+d", "",
            tooltip="调整音色共振峰，影响声音的粗细/性别特征")
        self._volume_slider, self._volume_label = self._add_slider_row(
            fx_lay, "输出音量", 0, 200, 100, "%d%%", "",
            tooltip="输出音频的音量增益")
        self._add_shadow(fx_gb)
        cl.addWidget(fx_gb)

        # ── Latency ──
        latency_gb = QGroupBox("延迟与缓冲")
        latency_gb.setStyleSheet(self._gb_style(t))
        ll = QVBoxLayout(latency_gb)
        ll.setContentsMargins(0, 8, 0, 0)
        ll.setSpacing(10)

        self._buffer_slider, self._buffer_label = self._add_slider_row(
            ll, "缓冲大小", 256, 4096, 2048, "%d", "采样",
            tooltip="CPU 推理较慢，建议 2048+ 避免卡顿。越大延迟越高但越流畅。")
        self._add_shadow(latency_gb)
        cl.addWidget(latency_gb)

        self._reset_btn = QPushButton("重置参数")
        self._reset_btn.setCursor(Qt.PointingHandCursor)
        self._reset_btn.setStyleSheet(
            "QPushButton {"
            "background: rgba(255,255,255,0.04);"
            "color: rgba(255,255,255,0.5);"
            "border: 1px solid rgba(255,255,255,0.1); border-radius: 6px;"
            "font-size: 11px; padding: 6px 14px;"
            "}"
            "QPushButton:hover {"
            "color: white; border-color: rgba(255,255,255,0.3);"
            "background: rgba(255,255,255,0.08);"
            "}")
        self._reset_btn.clicked.connect(self._reset_params)
        cl.addWidget(self._reset_btn, alignment=Qt.AlignRight)

        # Connect sliders to engine
        self._pitch_slider.valueChanged.connect(lambda v: self._engine_set("pitch", v))
        self._vad_thresh_slider.valueChanged.connect(lambda v: self._engine_set("vad_threshold", v))
        self._vad_silence_slider.valueChanged.connect(lambda v: self._engine_set("vad_silence", v))
        self._volume_slider.valueChanged.connect(lambda v: self._engine_set("volume", v))

        self._status = QLabel("● 就绪 — 选择设备后点击右侧「开始变声」")
        self._status.setStyleSheet(
            f"color: {t.color_text_muted}; font-size: 11px;"
            " background: transparent; border: none;")
        cl.addWidget(self._status)

        # CUDA detection
        import torch
        self._has_cuda = torch.cuda.is_available()
        if self._has_cuda:
            gpu_name = torch.cuda.get_device_name(0)
            cuda_text = f"GPU · {gpu_name}"
            cuda_style = "color: #22c55e; background: rgba(34,197,94,0.1);"
        else:
            cuda_text = "CPU"
            cuda_style = "color: #f59e0b; background: rgba(245,158,11,0.1);"
        self._cuda_tag.setText(cuda_text)
        self._cuda_tag.setStyleSheet(
            f"font-size: 10px; background: transparent; border: none;"
            f" padding: 1px 6px; border-radius: 3px; {cuda_style}")

        if not self._has_cuda:
            cpu_banner = QLabel(
                "⚠ 未检测到 CUDA，使用 CPU 推理。建议安装 PyTorch CUDA 版以获得实时性能。"
                "\npip install torch torchaudio --index-url https://download.pytorch.org/whl/cu124")
            cpu_banner.setWordWrap(True)
            cpu_banner.setStyleSheet(
                "color: #f59e0b; background: rgba(245,158,11,0.08);"
                " border: 1px solid rgba(245,158,11,0.25); border-radius: 6px;"
                " padding: 8px 12px; font-size: 11px;")
            cl.addWidget(cpu_banner)

        cl.addStretch()

        scroll.setWidget(content)
        layout.addWidget(scroll)
        return panel

    def _build_monitor(self, t):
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
        lbl = QLabel("运行状态")
        lbl.setStyleSheet(
            "color: white; font-size: 13px; font-weight: bold;"
            " background: transparent; border: none;")
        hdr_lay.addWidget(lbl)
        hdr_lay.addStretch()
        hdr.setFixedHeight(44)
        lay.addWidget(hdr)

        # Start / Stop button
        btn_area = QWidget()
        btn_area.setStyleSheet("background-color: #0d0d12;")
        btn_lay = QHBoxLayout(btn_area)
        btn_lay.setContentsMargins(12, 10, 12, 10)

        self._start_btn = QPushButton("开始变声")
        self._start_btn.setMinimumHeight(46)
        self._start_btn.setCursor(Qt.PointingHandCursor)
        self._start_btn.setStyleSheet(
            "QPushButton {"
            "background-color: #22c55e; color: white; border: none;"
            "border-radius: 8px; font-size: 15px; font-weight: bold;"
            "padding: 12px 32px;"
            "}"
            "QPushButton:hover { background-color: #1ea34e; }"
            "QPushButton:disabled {"
            "background-color: rgba(255,255,255,0.08);"
            "color: rgba(255,255,255,0.25);"
            "}")
        self._start_btn.clicked.connect(self._toggle_vc)
        btn_lay.addWidget(self._start_btn, 1)
        lay.addWidget(btn_area)

        # Monitor toggle + output device
        mon_area = QWidget()
        mon_area.setStyleSheet("background-color: #0d0d12;")
        mon_lay = QHBoxLayout(mon_area)
        mon_lay.setContentsMargins(12, 0, 12, 8)
        mon_lay.setSpacing(8)
        self._monitor_check = QCheckBox("监听")
        self._monitor_check.setChecked(True)
        self._monitor_check.setCursor(Qt.PointingHandCursor)
        self._monitor_check.setStyleSheet(
            f"color: {t.color_text_secondary}; background: transparent;"
            f" border: none; font-size: 11px;")
        self._monitor_check.toggled.connect(self._on_monitor_toggled)
        mon_lay.addWidget(self._monitor_check)
        self._monitor_device = QComboBox()
        self._monitor_device.setMinimumHeight(24)
        mon_displays, self._monitor_raws = self._list_output_devices()
        self._monitor_device.addItems(mon_displays)
        self._monitor_device.setStyleSheet(
            f"QComboBox {{"
            f"background-color: {t.color_surface}; color: {t.color_text};"
            f"border: 1px solid {t.color_border};"
            f"border-radius: 4px; padding: 2px 6px; font-size: 10px;"
            f"}}"
            f"QComboBox QAbstractItemView {{"
            f"background-color: {t.color_surface}; color: {t.color_text};"
            f"selection-background-color: {t.color_primary_bg};"
            f"border: 1px solid {t.color_border};"
            f"}}")
        mon_lay.addWidget(self._monitor_device, 1)
        lay.addWidget(mon_area)

        # Status cards
        status_area = QWidget()
        status_area.setStyleSheet("background-color: #0d0d12;")
        sl = QVBoxLayout(status_area)
        sl.setContentsMargins(12, 0, 12, 12)
        sl.setSpacing(8)

        # Level meter placeholder
        level_card = QWidget()
        level_card.setStyleSheet(
            f"background-color: {t.color_surface};"
            f"border: 1px solid {t.color_border}; border-radius: 8px;")
        level_lay = QVBoxLayout(level_card)
        level_lay.setContentsMargins(14, 10, 14, 10)
        level_lay.setSpacing(6)

        level_title = QLabel("输入电平")
        level_title.setStyleSheet(
            f"color: {t.color_text_muted}; font-size: 10px;"
            " background: transparent; border: none;")
        level_lay.addWidget(level_title)

        self._level_bar = QFrame()
        self._level_bar.setFixedHeight(12)
        self._level_bar.setStyleSheet(
            "background-color: #16162a; border: none; border-radius: 6px;")
        level_lay.addWidget(self._level_bar)

        self._level_value = QLabel("— dB")
        self._level_value.setStyleSheet(
            f"color: {t.color_text_secondary}; font-size: 10px;"
            f" font-family: {t.font_mono}; background: transparent; border: none;")
        level_lay.addWidget(self._level_value)
        sl.addWidget(level_card)

        # Stats row
        stats_row = QHBoxLayout()
        stats_row.setSpacing(8)

        self._latency_card = self._stat_card(t, "延迟", "— ms")
        stats_row.addWidget(self._latency_card)
        self._cpu_card = self._stat_card(t, "CPU", "— %")
        stats_row.addWidget(self._cpu_card)
        self._vad_card = self._stat_card(t, "VAD", "待机")
        stats_row.addWidget(self._vad_card)
        sl.addLayout(stats_row)

        lay.addWidget(status_area)

        # Log panel
        log_hdr = QWidget()
        log_hdr.setStyleSheet(
            f"background-color: #0d0d12; border-top: 1px solid {t.color_border};"
            f" border-bottom: 1px solid {t.color_border};")
        log_hdr_lay = QHBoxLayout(log_hdr)
        log_hdr_lay.setContentsMargins(12, 0, 12, 0)
        log_lbl = QLabel("事件日志")
        log_lbl.setStyleSheet(
            "color: white; font-size: 11px; font-weight: bold;"
            " background: transparent; border: none;")
        log_hdr_lay.addWidget(log_lbl)
        log_hdr_lay.addStretch()
        clear_btn = QPushButton("清空")
        clear_btn.setCursor(Qt.PointingHandCursor)
        clear_btn.setStyleSheet(
            "QPushButton {"
            "background: transparent; color: rgba(255,255,255,0.4);"
            "border: 1px solid rgba(255,255,255,0.1); border-radius: 4px;"
            "padding: 3px 8px; font-size: 10px;"
            "}"
            "QPushButton:hover { color: white; border-color: rgba(255,255,255,0.3); }")
        clear_btn.clicked.connect(self._clear_log)
        log_hdr_lay.addWidget(clear_btn)
        log_hdr.setFixedHeight(32)
        lay.addWidget(log_hdr)

        log_area = QScrollArea()
        log_area.setWidgetResizable(True)
        log_area.setFrameShape(QFrame.NoFrame)
        log_area.setStyleSheet(
            "QScrollArea { background-color: #0d0d12; border: none; }")

        self._log_inner = QWidget()
        self._log_inner.setStyleSheet("background-color: #0d0d12;")
        self._log_layout = QVBoxLayout(self._log_inner)
        self._log_layout.setContentsMargins(8, 6, 8, 6)
        self._log_layout.setSpacing(1)
        self._log_layout.addStretch()
        log_area.setWidget(self._log_inner)
        lay.addWidget(log_area, 1)

        self.log_signal.connect(self._append_log)
        return panel

    def showEvent(self, event):
        super().showEvent(event)
        self._engine_banner.check()
        if not self._virtual_checked:
            self._virtual_checked = True
            QTimer.singleShot(300, self._check_virtual_device)

    def _on_engine_setup(self, engine_id):
        from ..engine_setup_dialog import EngineSetupDialog
        engine = EngineRegistry.get(engine_id)
        ok, missing, hints = engine.check_dependencies()
        if not ok:
            dlg = EngineSetupDialog(engine_id, engine.display_name, missing, hints, self)
            if dlg.exec():
                self._engine_banner.check()

    def hideEvent(self, event):
        if self._active:
            self._toggle_vc()
        super().hideEvent(event)

    def _add_device_row(self, parent, label, displays, raws):
        t = self._t
        row = QHBoxLayout()
        lbl = QLabel(label)
        lbl.setFixedWidth(130)
        lbl.setStyleSheet(
            f"color: {t.color_text_secondary}; font-size: 12px;"
            " background: transparent; border: none;")
        row.addWidget(lbl)
        combo = QComboBox()
        combo.setMinimumHeight(30)
        combo.addItems(displays if displays else ["(未检测到设备)"])
        row.addWidget(combo, 1)
        parent.addLayout(row)
        return raws, combo

    def _populate_voices(self):
        self._voice_combo.clear()
        rvc = EngineRegistry.get("rvc").get_voices()
        for name in rvc:
            self._voice_combo.addItem(f"[RVC] {name}", ("rvc", name))

    def _toggle_vc(self):
        if self._active:
            self._active = False
            self._monitor_timer.stop()
            if self._engine:
                self._engine.stop()
                self._engine = None
            self._start_btn.setText("开始变声")
            self._start_btn.setEnabled(True)
            self._start_btn.setStyleSheet(
                "QPushButton {"
                "background-color: #22c55e; color: white; border: none;"
                "border-radius: 8px; font-size: 15px; font-weight: bold;"
                "padding: 12px 32px;"
                "}"
                "QPushButton:hover { background-color: #1ea34e; }")
            self._status.setText("● 已停止")
            self._log("变声已停止")
            self._update_vad_card("待机")
            self._update_level("-∞ dB")
            self._update_latency("— ms")
        else:
            data = self._voice_combo.currentData()
            if not data:
                self._log("请先选择目标音色")
                return
            _engine_type, voice_name = data

            # Read all device params on main thread (Qt is not thread-safe)
            in_idx = self._input_combo.currentIndex()
            input_name = self._input_devices[in_idx] if 0 <= in_idx < len(self._input_devices) else None
            out_idx = self._monitor_device.currentIndex()
            output_name = self._monitor_raws[out_idx] if 0 <= out_idx < len(self._monitor_raws) else None

            from engine import RVC_DIR
            rvc = EngineRegistry.get("rvc").get_voices()
            vinfo = rvc.get(voice_name, {})
            pth_path = _os.path.join(RVC_DIR, "assets", "weights", vinfo.get("model", ""))
            idx_path = _os.path.join(RVC_DIR, vinfo.get("index", "")) if vinfo.get("index") else None

            if not _os.path.exists(pth_path):
                self._log(f"模型文件不存在: {pth_path}")
                return

            # Read all slider values on main thread (Qt is not thread-safe)
            block_size = self._buffer_slider.value()
            pitch = self._pitch_slider.value()
            vad_thresh = self._vad_thresh_slider.value()
            vad_silence = self._vad_silence_slider.value()

            self._start_btn.setEnabled(False)
            self._start_btn.setText("加载模型...")
            self._status.setText("● 正在加载 RVC 模型...")
            self._log(f"加载模型: {voice_name}...")

            threading.Thread(
                target=self._init_engine_thread,
                args=(pth_path, idx_path, input_name, output_name,
                      voice_name, block_size, pitch, vad_thresh, vad_silence),
                daemon=True,
            ).start()

    def _init_engine_thread(self, pth_path, idx_path, input_name, output_name,
                            voice_name, block_size, pitch, vad_thresh, vad_silence):
        """Load RVC model and start audio in background thread."""
        from realtime import RealtimeEngine
        try:
            engine = RealtimeEngine(
                voice_pth=pth_path,
                voice_index=idx_path,
                input_device=input_name if input_name != "默认输入设备" else None,
                output_device=output_name if output_name != "默认输出设备" else None,
                block_size=block_size,
            )
            engine.set_param("pitch", pitch)
            engine.set_param("vad_threshold", vad_thresh)
            engine.set_param("vad_silence", vad_silence)
            engine.start()
        except Exception as e:
            self.engine_failed.emit(f"启动失败: {e}")
            return
        self._engine = engine
        self.engine_ready.emit(voice_name)

    def _on_engine_ready(self, voice_name):
        self._active = True
        self._start_btn.setText("停止变声")
        self._start_btn.setEnabled(True)
        # Update CUDA tag with actual engine device
        if self._engine:
            dev = self._engine.device_info
            if "GPU" in dev:
                self._cuda_tag.setText("RVC · GPU")
                self._cuda_tag.setStyleSheet(
                    "font-size: 10px; background: rgba(34,197,94,0.1);"
                    " color: #22c55e; border: none;"
                    " padding: 1px 6px; border-radius: 3px;")
            else:
                self._cuda_tag.setText("RVC · CPU")
                self._cuda_tag.setStyleSheet(
                    "font-size: 10px; background: rgba(245,158,11,0.1);"
                    " color: #f59e0b; border: none;"
                    " padding: 1px 6px; border-radius: 3px;")
        self._start_btn.setStyleSheet(
            "QPushButton {"
            "background-color: #e81123; color: white; border: none;"
            "border-radius: 8px; font-size: 15px; font-weight: bold;"
            "padding: 12px 32px;"
            "}"
            "QPushButton:hover { background-color: #d11020; }")
        self._status.setText("● 运行中 — 正在实时处理音频...")
        self._log("变声已启动")
        self._log(f"目标音色: {voice_name} [RVC]")
        self._monitor_timer.start(100)

    def _on_engine_failed(self, msg):
        self._start_btn.setText("开始变声")
        self._start_btn.setEnabled(True)
        self._status.setText("● 启动失败")
        self._log(msg)

    def _monitor_tick(self):
        if not self._engine:
            return
        rms = self._engine._last_rms
        db = 20 * _log10(rms + 1e-10) if rms > 0 else -60
        self._update_level(f"{max(db, -60):.0f} dB")
        self._update_latency(f"{self._engine._last_latency_ms:.0f} ms")
        self._update_vad_card("检测中" if self._engine._vad_active else "静音")

    def _update_level(self, text):
        self._level_value.setText(text)

    def _update_latency(self, text):
        lat = self._latency_card.layout()
        if lat and lat.count():
            w = lat.itemAt(0)
            if w and w.widget():
                w.widget().setText(text)

    def _update_vad_card(self, text):
        vad = self._vad_card.layout()
        if vad and vad.count():
            w = vad.itemAt(0)
            if w and w.widget():
                w.widget().setText(text)

    def _reset_params(self):
        self._vad_thresh_slider.setValue(50)
        self._vad_silence_slider.setValue(600)
        self._pitch_slider.setValue(0)
        self._formant_slider.setValue(0)
        self._volume_slider.setValue(100)
        self._buffer_slider.setValue(2048)
        self._log("参数已重置")

    def _engine_set(self, name, value):
        if self._engine:
            self._engine.set_param(name, value)

    def _on_monitor_toggled(self, checked):
        if self._engine:
            self._engine.set_monitor(checked)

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

    def _clear_log(self):
        while self._log_layout.count() > 1:
            w = self._log_layout.takeAt(0)
            if w.widget():
                w.widget().deleteLater()

    def _add_slider_row(self, parent, label, lo, hi, default, fmt, unit, tooltip=""):
        row = QWidget()
        row.setStyleSheet("background: transparent;")
        rl = QHBoxLayout(row)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(8)

        lbl = QLabel(label)
        lbl.setFixedWidth(90)
        lbl.setStyleSheet(
            f"color: {self._t.color_text_secondary}; font-size: 12px;"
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
            f"color: {self._t.color_primary}; font-size: 12px; font-weight: bold;"
            " background: transparent; border: none;")
        s.valueChanged.connect(lambda v: val.setText(f"{fmt % v}{unit}"))
        val.setText(f"{fmt % default}{unit}")
        rl.addWidget(val)

        parent.addWidget(row)
        return s, val

    def _stat_card(self, t, label, value):
        card = QWidget()
        card.setStyleSheet(
            f"background-color: {t.color_surface};"
            f"border: 1px solid {t.color_border}; border-radius: 6px;")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(10, 6, 10, 6)
        lay.setSpacing(1)
        val_lbl = QLabel(value)
        val_lbl.setStyleSheet(
            f"color: white; font-size: 16px; font-weight: bold;"
            f" font-family: {t.font_mono}; background: transparent; border: none;")
        lay.addWidget(val_lbl)
        lbl = QLabel(label)
        lbl.setStyleSheet(
            f"color: {t.color_text_muted}; font-size: 9px;"
            " background: transparent; border: none;")
        lay.addWidget(lbl)
        return card

    def _gb_style(self, t):
        return (
            f"QGroupBox {{"
            f"background-color: {t.color_surface};"
            f"border: 1px solid #5a55b8;"
            f"border-radius: 10px; margin-top: 10px; padding: 14px; padding-top: 22px;"
            f"font-weight: bold; font-size: 12px; color: {t.color_primary};"
            f"}}"
            f"QGroupBox::title {{"
            f"subcontrol-origin: margin; left: 12px;"
            f"padding: 0 6px; color: {t.color_primary};"
            f"background-color: {t.color_surface};"
            f"}}"
        )

    def _add_shadow(self, widget):
        shadow = QGraphicsDropShadowEffect()
        shadow.setBlurRadius(16)
        shadow.setXOffset(0)
        shadow.setYOffset(2)
        shadow.setColor(QColor(0, 0, 0, 60))
        widget.setGraphicsEffect(shadow)

    def _list_input_devices(self):
        """Return (display_names, raw_names) for input devices, system default first.

        Filters to WASAPI host API only — matches what Windows Sound settings shows.
        """
        try:
            import sounddevice as sd
            default_in = sd.default.device[0]
            displays, raws = [], []
            for i, d in enumerate(sd.query_devices()):
                host_name = sd.query_hostapis(d["hostapi"])["name"]
                if d["max_input_channels"] < 1:
                    continue
                if "WASAPI" not in host_name and "Windows WASAPI" not in host_name:
                    continue
                suffix = " [系统默认]" if i == default_in else ""
                displays.append(f"{d['name']}  [{d['max_input_channels']}ch]{suffix}")
                raws.append(d["name"])
            if default_in is not None:
                paired = list(zip(displays, raws))
                paired.sort(key=lambda x: "[系统默认]" not in x[0])
                displays, raws = zip(*paired) if paired else ([], [])
                displays, raws = list(displays), list(raws)
            return (displays, raws) if displays else (["默认输入设备"], ["默认输入设备"])
        except Exception:
            return (["默认输入设备"], ["默认输入设备"])

    def _list_output_devices(self):
        """Return (display_names, raw_names) for output devices, system default first.

        Filters to WASAPI host API only — matches what Windows Sound settings shows.
        """
        try:
            import sounddevice as sd
            default_out = sd.default.device[1]
            displays, raws = [], []
            for i, d in enumerate(sd.query_devices()):
                host_name = sd.query_hostapis(d["hostapi"])["name"]
                if d["max_output_channels"] < 1:
                    continue
                if "WASAPI" not in host_name and "Windows WASAPI" not in host_name:
                    continue
                suffix = " [系统默认]" if i == default_out else ""
                displays.append(f"{d['name']}  [{d['max_output_channels']}ch]{suffix}")
                raws.append(d["name"])
            if default_out is not None:
                paired = list(zip(displays, raws))
                paired.sort(key=lambda x: "[系统默认]" not in x[0])
                displays, raws = zip(*paired) if paired else ([], [])
                displays, raws = list(displays), list(raws)
            return (displays, raws) if displays else (["默认输出设备"], ["默认输出设备"])
        except Exception:
            return (["默认输出设备"], ["默认输出设备"])

    def _check_virtual_device(self):
        """Pop up a warning if no virtual/loopback output device is detected."""
        _KNOWN_VIRTUAL = {"cable", "voicemeeter", "virtual", "vb-audio", "obs", "sonar",
                          "nvidia broadcast", "loopback", "blackhole", "soundflower"}
        output_names = {n.lower() for n in self._output_devices}
        input_names = {n.lower() for n in self._input_devices}
        loopback = output_names & input_names

        has_virtual = any(
            kw in name for name in output_names for kw in _KNOWN_VIRTUAL
        ) or len(loopback) > 0

        if has_virtual:
            return

        from PySide6.QtWidgets import QMessageBox
        QMessageBox.warning(
            self, "未检测到虚拟音频设备",
            "输出列表中未发现虚拟音频设备，变声结果无法被其他应用当作麦克风输入。\n\n"
            "请安装虚拟音频软件：\n"
            "• VB-Cable (免费): https://vb-audio.com/Cable/\n"
            "• VoiceMeeter (免费): https://vb-audio.com/Voicemeeter/\n\n"
            "安装后重启 Moka Studio，输出设备选择虚拟设备即可。")

    def refresh_theme(self, tokens):
        self._t = tokens
