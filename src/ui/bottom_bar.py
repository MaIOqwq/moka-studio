"""Bottom global playback bar with waveform visualization."""
import random
from PySide6.QtWidgets import (
    QWidget, QHBoxLayout, QVBoxLayout, QLabel, QPushButton, QSlider,
)
from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtGui import QPainter, QColor, QPen, QBrush, QLinearGradient, QMouseEvent


class WaveformBar(QWidget):
    """Clickable waveform display with played/unplayed regions and playhead."""
    seek_requested = Signal(float)  # 0.0 - 1.0

    def __init__(self, tokens, parent=None):
        super().__init__(parent)
        self._t = tokens
        self._position = 0.0
        self._bars = self._generate_bars(300)
        self.setMinimumHeight(44)
        self.setCursor(Qt.PointingHandCursor)

    def _generate_bars(self, count):
        random.seed(42)
        bars = []
        for i in range(count):
            t = i / count
            envelope = pow(abs(t - 0.5) * 2, 0.7)
            envelope = 1.0 - envelope * 0.6
            noise = 0.15 + random.random() * 0.85
            bars.append(envelope * noise)
        return bars

    @property
    def position(self):
        return self._position

    @position.setter
    def position(self, val):
        self._position = max(0.0, min(1.0, val))
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        h = self.height()
        bars = self._bars
        n = len(bars)
        bar_w = w / n

        # Background
        p.fillRect(0, 0, w, h, QColor("#0a0a0f"))

        # Grid lines
        grid_pen = QPen(QColor(255, 255, 255, 8))
        for y in range(0, h, 6):
            p.setPen(grid_pen)
            p.drawLine(0, y, w, y)
        p.setPen(QPen(QColor(255, 255, 255, 15)))
        p.drawLine(0, h // 2, w, h // 2)

        played_idx = int(n * self._position)

        # Played portion
        for i in range(played_idx):
            x = i * bar_w
            bar_h = bars[i] * (h - 6) + 2
            y = (h - bar_h) / 2
            p.fillRect(x, y, max(bar_w - 1, 1), bar_h, QColor("#6366f1"))

        # Unplayed portion
        for i in range(played_idx, n):
            x = i * bar_w
            bar_h = bars[i] * (h - 6) + 2
            y = (h - bar_h) / 2
            p.fillRect(x, y, max(bar_w - 1, 1), bar_h, QColor(255, 255, 255, 50))

        # Playhead
        px = int(w * self._position)
        p.setPen(QPen(QColor(255, 255, 255), 1))
        p.drawLine(px, 0, px, h)
        p.setBrush(QBrush(QColor(255, 255, 255)))
        p.setPen(Qt.NoPen)
        p.drawEllipse(px - 3, h // 2 - 3, 6, 6)

        p.end()

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.LeftButton:
            frac = event.pos().x() / self.width()
            self.position = frac
            self.seek_requested.emit(frac)


class BottomBar(QWidget):
    """Global playback bar: track info + transport + waveform + volume."""
    play_toggled = Signal(bool)
    seek_requested = Signal(float)
    volume_changed = Signal(int)

    def __init__(self, tokens, parent=None):
        super().__init__(parent)
        self._t = tokens
        self._playing = False
        self._track_name = ""
        self._duration = "0:00"
        self._build()

    def _build(self):
        t = self._t
        self.setFixedHeight(64)
        self.setStyleSheet(
            f"background-color: #0d0d12; border-top: 1px solid {t.color_border};")

        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 6, 16, 6)
        lay.setSpacing(10)

        # Track info
        self._track_label = QLabel("未加载音频")
        self._track_label.setFixedWidth(150)
        self._track_label.setStyleSheet(
            "color: #e8e5f8; font-size: 12px; background: transparent; border: none;")
        lay.addWidget(self._track_label)

        # Transport
        self._play_btn = QPushButton("▶")
        self._play_btn.setFixedSize(32, 32)
        self._play_btn.setCursor(Qt.PointingHandCursor)
        self._play_btn.setStyleSheet(
            "QPushButton {"
            "background-color: #6366f1; color: white; border: none;"
            "border-radius: 16px; font-size: 13px;"
            "}"
            "QPushButton:hover { background-color: #5558e3; }")
        self._play_btn.clicked.connect(self._toggle_play)
        lay.addWidget(self._play_btn)

        # Time current
        self._time_label = QLabel("0:00")
        self._time_label.setFixedWidth(40)
        self._time_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self._time_label.setStyleSheet(
            "color: rgba(255,255,255,0.4); font-size: 11px;"
            " font-family: Consolas; background: transparent; border: none;")
        lay.addWidget(self._time_label)

        # Waveform
        self._waveform = WaveformBar(t)
        self._waveform.seek_requested.connect(self.seek_requested.emit)
        lay.addWidget(self._waveform, 1)

        # Time total
        self._total_label = QLabel("0:00")
        self._total_label.setFixedWidth(40)
        self._total_label.setStyleSheet(
            "color: rgba(255,255,255,0.4); font-size: 11px;"
            " font-family: Consolas; background: transparent; border: none;")
        lay.addWidget(self._total_label)

        # Volume
        vol_lbl = QLabel("🔊")
        vol_lbl.setStyleSheet("background: transparent; border: none; font-size: 13px;")
        lay.addWidget(vol_lbl)
        self._vol_slider = QSlider(Qt.Horizontal)
        self._vol_slider.setRange(0, 100)
        self._vol_slider.setValue(80)
        self._vol_slider.setFixedWidth(100)
        self._vol_slider.valueChanged.connect(self.volume_changed.emit)
        lay.addWidget(self._vol_slider)

    def _toggle_play(self):
        self._playing = not self._playing
        self._play_btn.setText("⏸" if self._playing else "▶")
        self.play_toggled.emit(self._playing)

    def set_track(self, name, duration_secs):
        self._track_name = name
        self._track_label.setText(name[:30] if len(name) > 30 else name)
        mins = int(duration_secs) // 60
        secs = int(duration_secs) % 60
        self._duration = f"{mins}:{secs:02d}"
        self._total_label.setText(self._duration)
        self._waveform.position = 0.0

    def set_position(self, frac):
        self._waveform.position = frac
        total_secs = 0
        parts = self._duration.split(":")
        if len(parts) == 2:
            total_secs = int(parts[0]) * 60 + int(parts[1])
        current = int(total_secs * frac)
        self._time_label.setText(f"{current // 60}:{current % 60:02d}")

    def set_playing(self, playing):
        self._playing = playing
        self._play_btn.setText("⏸" if playing else "▶")

    def stop(self):
        self._playing = False
        self._play_btn.setText("▶")
        self._waveform.position = 0.0
        self._time_label.setText("0:00")
