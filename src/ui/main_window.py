"""Main window — frameless + custom title bar + top tab nav + stacked pages."""
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QStackedWidget,
    QApplication, QLabel, QPushButton,
)
from PySide6.QtCore import Qt, QPoint, QRect, Signal, QPropertyAnimation, QEasingCurve
from PySide6.QtGui import QPainter, QPen, QColor

from .tokens import DesignTokens
from .theme import ThemeManager


class _EngineDot(QLabel):
    """Clickable engine status dot that emits engine_id when clicked."""
    clicked = Signal(str)

    def __init__(self, engine_id: str, parent=None):
        super().__init__("●", parent)
        self._engine_id = engine_id
        self.setFixedWidth(16)
        self.setCursor(Qt.PointingHandCursor)

    def mousePressEvent(self, event):
        self.clicked.emit(self._engine_id)
        super().mousePressEvent(event)
from .infobar import InfoBar
from .pages.ai_assistant import AIAssistant
from .pages.manual_control import ManualControl
from .pages.song_cover import SongCover
from .pages.model_training import ModelTraining
from .pages.model_management import ModelManagement
from .pages.realtime_vc import RealtimeVC
from engines import EngineRegistry

ENGINE_STATUS_COLORS = {
    "rvc": "#a78bfa",
    "gsv": "#34d399",
    "tts": "#60a5fa",
    "moss": "#f59e0b",
}
ENGINE_STATUS_NAMES = {
    "rvc": "RVC",
    "gsv": "GSV",
    "tts": "TTS",
    "moss": "MOSS",
}
ENGINE_STATUS_UNAVAILABLE_COLOR = "#4a4a55"


class _WindowButton(QPushButton):
    """Title bar window control button with QPainter-drawn icon."""

    def __init__(self, kind, parent=None):
        super().__init__(parent)
        self._kind = kind  # "min", "max", "close"
        self._hover = False
        self.setFixedSize(36, 26)
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet("background: transparent; border: none; border-radius: 4px;")

    def enterEvent(self, event):
        self._hover = True
        self.update()

    def leaveEvent(self, event):
        self._hover = False
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        w = self.width()
        h = self.height()
        cx = w // 2
        cy = h // 2

        # Hover background
        if self._hover:
            if self._kind == "close":
                p.setBrush(QColor("#ef4444"))
                p.setPen(Qt.NoPen)
                p.drawRoundedRect(QRect(0, 0, w, h), 4, 4)
                pen_color = QColor("white")
            else:
                p.setBrush(QColor(255, 255, 255, 20))
                p.setPen(Qt.NoPen)
                p.drawRoundedRect(QRect(0, 0, w, h), 4, 4)
                pen_color = QColor("#e8e5f8")
        else:
            pen_color = QColor("#a09cc8")

        pen = QPen(pen_color, 1.2)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)

        s = 7  # icon half-size

        if self._kind == "min":
            p.drawLine(cx - s // 2, cy + 3, cx + s // 2, cy + 3)
        elif self._kind == "max":
            p.drawRect(cx - s // 2, cy - s // 2, s, s)
        elif self._kind == "restore":
            off = 2
            # Back square (hollow)
            p.drawRect(cx - s // 2 - off + 1, cy - s // 2 - off + 2, s - off, s - off)
            # Overlap mask — fill with title-bar bg to cut into back square
            p.setBrush(QColor("#0a0a14"))
            p.setPen(pen)
            p.drawRect(cx - s // 2 + off - 1, cy - s // 2 + off - 1, s - off + 1, s - off + 1)
            p.setBrush(Qt.NoBrush)
            p.drawRect(cx - s // 2 + off - 1, cy - s // 2 + off - 1, s - off + 1, s - off + 1)
        elif self._kind == "close":
            p.drawLine(cx - s // 2, cy - s // 2, cx + s // 2, cy + s // 2)
            p.drawLine(cx + s // 2, cy - s // 2, cx - s // 2, cy + s // 2)

        p.end()


class _TitleBar(QWidget):
    """Custom frameless title bar — draggable, with min/max/close buttons."""

    def __init__(self, parent_window):
        super().__init__(parent_window)
        self._win = parent_window
        self._dragging = False
        self._drag_pos = QPoint()
        self.setFixedHeight(38)
        self.setCursor(Qt.ArrowCursor)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 0, 6, 0)
        layout.setSpacing(0)

        # App name
        title_lbl = QLabel("Moka Studio")
        title_lbl.setStyleSheet(
            "color: #e8e5f8; font-size: 12px; font-weight: bold;"
            " background: transparent; border: none;")
        layout.addWidget(title_lbl)
        layout.addStretch()

                # Settings gear — drawn with QPainter like _WindowButton
        class _GearButton(QPushButton):
            def __init__(self):
                super().__init__()
                self._hover = False
                self.setFixedSize(36, 26)
                self.setCursor(Qt.PointingHandCursor)
                self.setStyleSheet("background: transparent; border: none; border-radius: 4px;")
            def enterEvent(self, ev): self._hover = True; self.update()
            def leaveEvent(self, ev): self._hover = False; self.update()
            def paintEvent(self, ev):
                super().paintEvent(ev)
                p = QPainter(self)
                p.setRenderHint(QPainter.Antialiasing)
                w = self.width(); h = self.height(); cx = w // 2; cy = h // 2
                if self._hover:
                    p.setBrush(QColor(255, 255, 255, 20))
                    p.setPen(Qt.NoPen)
                    p.drawRoundedRect(QRect(0, 0, w, h), 4, 4)
                pen = QPen(QColor("#e8e5f8") if self._hover else QColor("#a09cc8"), 1.2)
                pen.setCapStyle(Qt.RoundCap)
                p.setPen(pen)
                p.setBrush(Qt.NoBrush)
                # Inner circle
                r = 4
                p.drawEllipse(QPoint(cx, cy), r, r)
                # Outer ticks
                import math
                for i in range(8):
                    angle = math.radians(i * 45)
                    x1 = int(cx + (r + 1) * math.cos(angle))
                    y1 = int(cy + (r + 1) * math.sin(angle))
                    x2 = int(cx + (r + 3) * math.cos(angle))
                    y2 = int(cy + (r + 3) * math.sin(angle))
                    p.drawLine(x1, y1, x2, y2)
                p.end()
        gear_btn = _GearButton()
        gear_btn.setToolTip("设置")
        gear_btn.clicked.connect(self._win._open_settings)
        layout.addWidget(gear_btn)

        # Minimize
        min_btn = _WindowButton("min", self)
        min_btn.clicked.connect(self._win.showMinimized)
        layout.addWidget(min_btn)

        # Maximize / Restore
        self._max_btn = _WindowButton("max", self)
        self._max_btn.clicked.connect(self._toggle_max)
        layout.addWidget(self._max_btn)

        # Close
        cls_btn = _WindowButton("close", self)
        cls_btn.clicked.connect(self._win.close)
        layout.addWidget(cls_btn)

    def _toggle_max(self):
        if self._win.isMaximized():
            self._win.showNormal()
            self._max_btn._kind = "max"
        else:
            self._win.showMaximized()
            self._max_btn._kind = "restore"
        self._max_btn.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._dragging = True
            self._drag_pos = event.globalPosition().toPoint() - self._win.frameGeometry().topLeft()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._dragging:
            self._win.move(event.globalPosition().toPoint() - self._drag_pos)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._dragging = False
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        self._toggle_max()
        super().mouseDoubleClickEvent(event)


class _TabBar(QWidget):
    """Horizontal top tab bar — 6 navigation tabs with bottom-bar active indicator."""
    tab_changed = Signal(int)
    engine_clicked = Signal(str)  # engine_id

    TABS = [
        "AI 智能",
        "手动控制",
        "歌曲翻唱",
        "模型训练",
        "模型管理",
        "实时变声",
    ]

    def __init__(self, tokens, parent=None):
        super().__init__(parent)
        self._t = tokens
        self._buttons = []
        self._active_idx = 0
        self._build()

    def _build(self):
        t = self._t
        self.setFixedHeight(t.top_nav_height)
        self.setStyleSheet(
            f"background-color: #0d0d12; border-bottom: 1px solid {t.color_border};")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 0, 12, 0)
        layout.setSpacing(0)

        for i, label in enumerate(self.TABS):
            btn = QPushButton(label)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFixedHeight(t.top_nav_height)
            btn.setStyleSheet(self._tab_style(i == 0))
            btn.clicked.connect(lambda checked, idx=i: self._on_click(idx))
            self._buttons.append(btn)
            layout.addWidget(btn)

        layout.addStretch()

        # ── Engine status indicators ──
        self._engine_dots = {}
        for eid in ["rvc", "gsv", "tts", "moss"]:
            available = True
            missing = []
            try:
                engine = EngineRegistry.get(eid)
                available, missing, _ = engine.check_dependencies()
            except KeyError:
                available = False
                missing = ["引擎未注册"]

            color = ENGINE_STATUS_COLORS[eid] if available else ENGINE_STATUS_UNAVAILABLE_COLOR
            dot = _EngineDot(eid)
            dot.setStyleSheet(
                f"color: {color};"
                "background: transparent; border: none;"
                "font-size: 13px; padding: 0; margin: 0;"
            )
            name = ENGINE_STATUS_NAMES[eid]
            if available:
                tip = f"{name} — 可用"
            else:
                tip = f"{name} — 不可用\n" + "\n".join(f" 缺少: {m}" for m in missing)
            dot.setToolTip(tip)
            dot.clicked.connect(self.engine_clicked.emit)
            self._engine_dots[eid] = dot
            layout.addWidget(dot)

            lbl = QLabel(name)
            lbl.setStyleSheet(
                f"color: {t.color_text_muted}; background: transparent; border: none;"
                f"font-size: 11px; padding: 0 12px 0 3px; margin: 0;"
            )
            layout.addWidget(lbl)

    def _tab_style(self, active):
        t = self._t
        if active:
            return (
                "QPushButton {"
                f"color: {t.color_text};"
                "background: transparent;"
                "border: none;"
                f"border-bottom: 2px solid {t.color_primary};"
                f"font-size: {t.font_size_md}pt;"
                "font-weight: bold;"
                f"padding: 0 {t.spacing_lg}px;"
                "}"
            )
        return (
            "QPushButton {"
            f"color: {t.color_text_muted};"
            "background: transparent;"
            "border: none;"
            "border-bottom: 2px solid transparent;"
            f"font-size: {t.font_size_md}pt;"
            f"padding: 0 {t.spacing_lg}px;"
            "}"
            "QPushButton:hover {"
            f"color: {t.color_text};"
            "}"
        )

    def refresh_engine_status(self):
        """Re-check engine availability and update dot colors + tooltips."""
        for eid, dot in self._engine_dots.items():
            available = True
            missing = []
            try:
                engine = EngineRegistry.get(eid)
                available, missing, _ = engine.check_dependencies()
            except KeyError:
                available = False
                missing = ["引擎未注册"]

            color = ENGINE_STATUS_COLORS[eid] if available else ENGINE_STATUS_UNAVAILABLE_COLOR
            name = ENGINE_STATUS_NAMES[eid]
            if available:
                tip = f"{name} — 可用"
            else:
                tip = f"{name} — 不可用\n" + "\n".join(f" 缺少: {m}" for m in missing)
            dot.setStyleSheet(
                f"color: {color};"
                "background: transparent; border: none;"
                "font-size: 13px; padding: 0; margin: 0;"
            )
            dot.setToolTip(tip)

    def _on_click(self, idx):
        if idx == self._active_idx:
            return
        self._active_idx = idx
        for i, btn in enumerate(self._buttons):
            btn.setStyleSheet(self._tab_style(i == idx))
        self.tab_changed.emit(idx)


class MainWindow(QWidget):
    """Moka Studio main window with top tab navigation and full-width content."""

    def __init__(self):
        super().__init__()
        self._playing = False
        self._stream = None
        self._last_played = None
        self._playback_audio = None
        self._playback_sr = 22050

        # Theme
        self._theme = ThemeManager(QApplication.instance())
        self._tokens = self._theme.tokens

        self._build_ui()
        self._infobar = InfoBar(self)
        self._wire_signals()

    def _build_ui(self):
        t = self._tokens
        self.setWindowTitle("Moka Studio — AI 语音合成工作站")
        self.setMinimumSize(t.window_min_width, t.window_min_height)
        self.resize(1360, 860)
        self.setWindowFlags(Qt.FramelessWindowHint)
        self.setStyleSheet(f"background-color: {t.color_bg};")

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ── Custom title bar ──
        self._title_bar = _TitleBar(self)
        self._title_bar.setStyleSheet(
            f"background-color: #0a0a14; border-bottom: 1px solid {t.color_border};")
        root.addWidget(self._title_bar)

        # ── Top tab bar ──
        self._tab_bar = _TabBar(t)
        root.addWidget(self._tab_bar)

        # ── Page stack ──
        self._pages = QStackedWidget()
        self._pages.setStyleSheet("background: transparent; border: none;")

        self._ai = AIAssistant(t)
        self._manual = ManualControl(t)
        self._song_cover = SongCover(t)
        self._training = ModelTraining(t)
        self._management = ModelManagement(t)
        self._realtime = RealtimeVC(t)

        self._pages.addWidget(self._ai)          # 0
        self._pages.addWidget(self._manual)      # 1
        self._pages.addWidget(self._song_cover)  # 2
        self._pages.addWidget(self._training)    # 3
        self._pages.addWidget(self._management)  # 4
        self._pages.addWidget(self._realtime)    # 5

        root.addWidget(self._pages, 1)

    def _wire_signals(self):
        self._tab_bar.tab_changed.connect(self._switch_page)
        self._tab_bar.engine_clicked.connect(self._on_engine_dot_clicked)
        self._ai.play_requested.connect(self._play_file)
        self._manual.play_requested.connect(self._play_file)
        self._song_cover.play_requested.connect(self._play_file)

    def _on_engine_dot_clicked(self, engine_id: str):
        """Handle click on an engine status dot — open setup dialog if unavailable."""
        try:
            engine = EngineRegistry.get(engine_id)
            available, missing, hints = engine.check_dependencies()
        except KeyError:
            return

        if not available:
            from .engine_setup_dialog import EngineSetupDialog
            dlg = EngineSetupDialog(engine_id, engine.display_name, missing, hints, self)
            if dlg.exec():
                self._tab_bar.refresh_engine_status()
        else:
            # Engine is available — quick info
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.information(
                self,
                engine.display_name,
                f"{engine.display_name} 引擎状态正常，所有依赖已就绪。"
            )

    def _switch_page(self, idx):
        # Fade transition between pages
        old = self._pages.currentWidget()
        new = self._pages.widget(idx)
        if old is new:
            return
        if old:
            effect = old.graphicsEffect()
            if not effect:
                from PySide6.QtWidgets import QGraphicsOpacityEffect
                effect = QGraphicsOpacityEffect(old)
                old.setGraphicsEffect(effect)
            anim = QPropertyAnimation(effect, b"opacity")
            anim.setDuration(120)
            anim.setStartValue(1.0)
            anim.setEndValue(0.0)
            anim.setEasingCurve(QEasingCurve.OutCubic)
            anim.finished.connect(lambda: self._pages.setCurrentIndex(idx))
            anim.start()
            self._fade_anim_out = anim
        else:
            self._pages.setCurrentIndex(idx)
        # Fade in new page
        if new:
            from PySide6.QtWidgets import QGraphicsOpacityEffect
            ne = QGraphicsOpacityEffect(new)
            new.setGraphicsEffect(ne)
            ne.setOpacity(0.0)
            anim2 = QPropertyAnimation(ne, b"opacity")
            anim2.setDuration(180)
            anim2.setStartValue(0.0)
            anim2.setEndValue(1.0)
            anim2.setEasingCurve(QEasingCurve.InCubic)
            anim2.start()
            self._fade_anim_in = anim2

    def keyPressEvent(self, event):
        modifiers = event.modifiers()
        key = event.key()

        # Ctrl+1~6 → switch tabs
        if modifiers == Qt.ControlModifier and Qt.Key_1 <= key <= Qt.Key_6:
            idx = key - Qt.Key_1
            self._tab_bar._on_click(idx)
            return
        # Ctrl+Enter → trigger synthesis on current page
        if modifiers == Qt.ControlModifier and key in (Qt.Key_Return, Qt.Key_Enter):
            page = self._pages.currentWidget()
            if hasattr(page, 'trigger_synthesis'):
                page.trigger_synthesis()
            return
        # Space → play/pause
        if key == Qt.Key_Space:
            if self._playing:
                self._stop_playback()
            elif self._last_played:
                self._play_file(self._last_played)
            return
        # Escape → stop playback
        if key == Qt.Key_Escape:
            self._stop_playback()
            return

        super().keyPressEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, '_infobar'):
            self._infobar._layout_toasts()

    def _play_file(self, path, volume=80):
        import os
        if not path or not os.path.exists(path):
            return
        if self._playing:
            self._stop_playback()
            if self._last_played == path:
                return
        self._last_played = path
        try:
            import soundfile as sf
            import sounddevice as sd
            import numpy as np

            audio, sr = sf.read(path, always_2d=True)
            audio = audio.mean(axis=1)
            audio = audio * (volume / 100.0)
            self._playback_audio = audio
            self._playback_sr = sr
            self._playback_idx = [0]
            self._playing = True

            def callback(outdata, frames, time_info, status):
                remaining = len(self._playback_audio) - self._playback_idx[0]
                if remaining <= 0:
                    raise sd.CallbackStop()
                n = min(frames, remaining)
                outdata[:n, 0] = self._playback_audio[
                    self._playback_idx[0]:self._playback_idx[0] + n]
                if n < frames:
                    outdata[n:, 0] = 0
                self._playback_idx[0] += n

            def finished():
                self._playing = False

            self._stream = sd.OutputStream(
                samplerate=sr, channels=1, callback=callback,
                blocksize=1024, finished_callback=finished)
            self._stream.start()
        except Exception:
            self._playing = False

    def _open_settings(self):
        from .settings_dialog import SettingsDialog
        dlg = SettingsDialog(self)
        dlg.exec()

    def _stop_playback(self):
        import sounddevice as sd
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None
        self._playing = False
        try:
            sd.stop()
        except Exception:
            pass

    def closeEvent(self, event):
        self._stop_playback()
        # Stop realtime voice changer if active
        if hasattr(self, '_realtime') and self._realtime._active:
            self._realtime._toggle_vc()
        # Cancel training worker quickly (don't block UI close)
        if hasattr(self, '_training'):
            for panel in [self._training._rvc_panel, self._training._gsv_panel]:
                if hasattr(panel, '_worker') and panel._worker is not None:
                    panel._worker.cancel()
                    panel._worker.requestInterruption()
                    panel._worker.quit()
                    panel._worker.wait(500)
        super().closeEvent(event)
