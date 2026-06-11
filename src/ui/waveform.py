"""Waveform editor widget — QPainter-based audio visualization with draggable time sliders."""
import os
import traceback
import numpy as np
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QSlider
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPainter, QPainterPath, QColor, QPen, QBrush, QMouseEvent


class WaveformEditor(QWidget):
    """Visual audio waveform with draggable start/end time handles."""

    start_time_changed = Signal(str)  # "mm:ss"
    end_time_changed = Signal(str)    # "mm:ss" or ""
    _progress_signal = Signal(str)

    def __init__(self, tokens, parent=None):
        super().__init__(parent)
        self._t = tokens

        self._audio = None
        self._sr = 0
        self._duration = 0.0
        self._start_frac = 0.0
        self._end_frac = 1.0
        self._dragging = None
        self._playing = False
        self._volume = 0.8
        self._stream = None

        self.setMinimumHeight(180)
        self.setMouseTracking(True)
        self._build()

    def _build(self):
        t = self._t
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)

        # Duration header
        dur_row = QHBoxLayout()
        self._dur_label = QLabel("总时长: --:--")
        self._dur_label.setStyleSheet(
            f"color: {t.color_text_muted}; font-family: '{t.font_mono}';"
            f" font-size: {t.font_size_sm}pt; background: transparent; border: none;")
        dur_row.addWidget(self._dur_label)
        dur_row.addStretch()
        lay.addLayout(dur_row)

        # Waveform canvas area
        self._canvas = _WaveCanvas(self)
        lay.addWidget(self._canvas, 1)

        # Time range display
        range_row = QHBoxLayout()
        self._range_label = QLabel("00:00 — 结束")
        self._range_label.setStyleSheet(
            f"color: {t.color_text}; font-family: '{t.font_mono}';"
            f" font-size: {t.font_size_sm}pt; font-weight: bold;"
            f" background: transparent; border: none;")
        range_row.addWidget(self._range_label)
        range_row.addStretch()
        lay.addLayout(range_row)

        # Playback controls
        ctrl = QHBoxLayout()

        vol_lbl = QLabel("🔊")
        vol_lbl.setStyleSheet("background: transparent; border: none;")
        ctrl.addWidget(vol_lbl)

        self._vol_slider = QSlider(Qt.Horizontal)
        self._vol_slider.setRange(0, 100)
        self._vol_slider.setValue(80)
        self._vol_slider.setFixedWidth(80)
        self._vol_slider.valueChanged.connect(
            lambda v: setattr(self, '_volume', v / 100.0))
        ctrl.addWidget(self._vol_slider)

        ctrl.addSpacing(8)
        self._play_btn = QPushButton("▶ 播放")
        self._play_btn.setFixedWidth(80)
        self._play_btn.setCursor(Qt.PointingHandCursor)
        self._play_btn.setStyleSheet(
            "QPushButton {"
            "background: rgba(99,102,241,0.15); color: #a5b4fc;"
            "border: 1px solid rgba(99,102,241,0.3); border-radius: 6px;"
            "padding: 4px 10px; font-size: 11px; font-weight: bold;"
            "}"
            "QPushButton:hover {"
            "background: rgba(99,102,241,0.25); color: white;"
            "}")
        self._play_btn.clicked.connect(self._toggle_play)
        ctrl.addWidget(self._play_btn)

        ctrl.addStretch()
        self._prog_label = QLabel("0:00 / 0:00")
        self._progress_signal.connect(self._prog_label.setText)
        self._prog_label.setStyleSheet(
            f"color: {t.color_text_muted}; font-family: '{t.font_mono}';"
            f" font-size: {t.font_size_sm}pt; background: transparent; border: none;")
        ctrl.addWidget(self._prog_label)

        lay.addLayout(ctrl)

    # ── Public API ──

    def load(self, filepath):
        try:
            from engine import load_audio_mono

            audio, sr = load_audio_mono(filepath, target_sr=22050)
            if len(audio) == 0:
                raise ValueError("音频为空")
            self._audio = audio
            self._sr = sr
            self._duration = len(audio) / sr
            self._start_frac = 0.0
            self._end_frac = 1.0
            self._emit_times()
            self._update_labels()
            self.update()
        except Exception as e:
            traceback.print_exc()
            self._audio = None
            self._duration = 0.0
            self._clear_display()
            self._dur_label.setText(f"加载失败: {os.path.basename(filepath)}")

    def clear(self):
        self._audio = None
        self._duration = 0.0
        self._start_frac = 0.0
        self._end_frac = 1.0
        self._emit_times()
        self._clear_display()

    def _clear_display(self):
        self._dur_label.setText("总时长: --:--")
        self._range_label.setText("00:00 — 结束")
        self._canvas.update()

    # ── Internal helpers ──

    def _emit_times(self):
        from engine import fmt_time
        st = self._start_frac * self._duration
        et = self._end_frac * self._duration
        self.start_time_changed.emit(fmt_time(st))
        if self._end_frac >= 0.999:
            self.end_time_changed.emit("")
        else:
            self.end_time_changed.emit(fmt_time(et))

    def _update_labels(self):
        from engine import fmt_time
        self._dur_label.setText(f"总时长: {fmt_time(self._duration)}")
        st = self._start_frac * self._duration
        et = self._end_frac * self._duration
        end_text = "结束" if self._end_frac >= 0.999 else fmt_time(et)
        self._range_label.setText(f"{fmt_time(st)} — {end_text}")

    # ── Playback (delegated from canvas mouse) ──

    def _handle_canvas_press(self, x_frac):
        if self._audio is None:
            return
        w = self._canvas.width()
        sx = self._start_frac
        ex = self._end_frac

        if abs(x_frac - sx) * w <= 10:
            self._dragging = "start"
        elif abs(x_frac - ex) * w <= 10:
            self._dragging = "end"
        else:
            if abs(x_frac - sx) <= abs(x_frac - ex):
                self._start_frac = max(0.0, min(x_frac, self._end_frac - 0.005))
                self._dragging = "start"
            else:
                self._end_frac = min(1.0, max(x_frac, self._start_frac + 0.005))
                self._dragging = "end"
            self._emit_times()
            self._update_labels()
            self.update()

    def _handle_canvas_move(self, x_frac):
        if self._dragging is None or self._audio is None:
            return
        if self._dragging == "start":
            self._start_frac = max(0.0, min(x_frac, self._end_frac - 0.005))
        else:
            self._end_frac = min(1.0, max(x_frac, self._start_frac + 0.005))
        self._emit_times()
        self._update_labels()
        self.update()

    def _handle_canvas_release(self):
        self._dragging = None

    # ── Playback ──

    def _toggle_play(self):
        if self._playing:
            self._stop_playback()
        else:
            self._start_playback()

    def _start_playback(self):
        if self._audio is None:
            return
        import sounddevice as sd

        start_idx = int(self._start_frac * len(self._audio))
        end_idx = min(start_idx + int(5 * self._sr), len(self._audio))
        chunk = self._audio[start_idx:end_idx].copy()
        chunk = np.clip(chunk * self._volume, -1.0, 1.0)

        self._playing = True
        self._play_btn.setText("⏹ 停止")
        idx = [0]

        def callback(outdata, frames, time_info, status):
            remaining = len(chunk) - idx[0]
            if remaining <= 0:
                raise sd.CallbackStop()
            n = min(frames, remaining)
            outdata[:n, 0] = chunk[idx[0]:idx[0] + n]
            if n < frames:
                outdata[n:, 0] = 0
            idx[0] += n
            from engine import fmt_time
            self._progress_signal.emit(
                f"{fmt_time(idx[0]/self._sr)} / {fmt_time(len(chunk)/self._sr)}")

        def finished():
            self._progress_signal.emit("0:00 / 0:00")
            self._stop_playback()

        self._stream = sd.OutputStream(
            samplerate=self._sr, channels=1, callback=callback,
            blocksize=1024, finished_callback=finished)
        self._stream.start()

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
        self._play_btn.setText("▶ 播放")
        try:
            sd.stop()
        except Exception:
            pass

    def closeEvent(self, event):
        self._stop_playback()
        super().closeEvent(event)


class _WaveCanvas(QWidget):
    """Internal canvas that paints the waveform and handles mouse events."""

    def __init__(self, editor: WaveformEditor):
        super().__init__(editor)
        self._ed = editor
        self.setMinimumHeight(80)

    def paintEvent(self, event):
        ed = self._ed
        t = ed._t
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        w = self.width()
        h = self.height()
        if w < 10 or h < 10:
            return

        # Background
        bg_color = QColor("#16162a")
        p.fillRect(0, 0, w, h, bg_color)

        if ed._audio is None or ed._duration <= 0:
            p.setPen(QColor(t.color_text_muted))
            p.setFont(p.font())
            p.drawText(self.rect(), Qt.AlignCenter, "拖拽音频文件到此处，或点击浏览")
            p.end()
            return

        audio = ed._audio
        n = len(audio)
        n_points = min(w * 2, max(w, 200))
        bucket = n // n_points
        if bucket < 2:
            indices = np.linspace(0, n - 1, n_points).astype(int)
            peaks = np.abs(audio[indices])
        else:
            trunc = audio[:bucket * n_points].reshape(n_points, bucket)
            peaks = np.abs(trunc).max(axis=1)

        pmax = peaks.max()
        if pmax > 0:
            peaks = peaks / pmax

        mid = h / 2
        scale = mid - 4

        # Waveform polygon
        accent = QColor(t.color_primary)
        accent_light = QColor(t.color_primary)
        accent_light.setAlpha(80)

        path = QPainterPath()
        path.moveTo(0, mid)
        for i, pk in enumerate(peaks):
            x = i * w / n_points
            path.lineTo(x, mid - pk * scale)
        for i in range(n_points - 1, -1, -1):
            x = i * w / n_points
            path.lineTo(x, mid + peaks[i] * scale)
        path.closeSubpath()

        p.fillPath(path, QBrush(accent_light))
        p.setPen(QPen(accent, 1))
        p.drawPath(path)

        # Selected region overlay
        x1 = int(ed._start_frac * w)
        x2 = int(ed._end_frac * w)
        sel_color = QColor(t.color_primary)
        sel_color.setAlpha(40)
        p.fillRect(x1, 0, x2 - x1, h, sel_color)

        # Handles
        p.setPen(QPen(QColor("#10893e"), 2))
        p.drawLine(x1, 0, x1, h)
        tri = QPainterPath()
        tri.moveTo(x1, 0)
        tri.lineTo(x1 - 6, 6)
        tri.lineTo(x1 + 6, 6)
        tri.closeSubpath()
        p.fillPath(tri, QBrush(QColor("#10893e")))

        p.setPen(QPen(QColor("#e81123"), 2))
        p.drawLine(x2, 0, x2, h)
        tri2 = QPainterPath()
        tri2.moveTo(x2, 0)
        tri2.lineTo(x2 - 6, 6)
        tri2.lineTo(x2 + 6, 6)
        tri2.closeSubpath()
        p.fillPath(tri2, QBrush(QColor("#e81123")))

        p.end()

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.LeftButton:
            xf = event.position().x() / self.width()
            self._ed._handle_canvas_press(xf)

    def mouseMoveEvent(self, event: QMouseEvent):
        if event.buttons() & Qt.LeftButton:
            xf = event.position().x() / self.width()
            self._ed._handle_canvas_move(xf)

    def mouseReleaseEvent(self, event: QMouseEvent):
        if event.button() == Qt.LeftButton:
            self._ed._handle_canvas_release()
