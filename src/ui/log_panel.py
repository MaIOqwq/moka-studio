"""Log output panel."""
from PySide6.QtWidgets import (
    QGroupBox, QVBoxLayout, QPlainTextEdit,
)
from PySide6.QtCore import Qt


class LogPanel(QGroupBox):
    def __init__(self, tokens, parent=None):
        super().__init__("运行日志", parent)
        self._t = tokens
        self._build()

    def _build(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 8, 0, 4)

        self._text = QPlainTextEdit()
        self._text.setReadOnly(True)
        self._text.setMaximumBlockCount(200)
        self._text.setStyleSheet(
            f"background-color: #16162a;"
            f" color: #d4d4d4;"
            f" border: 1px solid {self._t.color_border};"
            f" border-radius: {self._t.radius_md}px;"
            f" font-family: '{self._t.font_mono}';"
            f" font-size: {self._t.font_size_sm}pt;"
        )
        self._text.setMinimumHeight(100)
        lay.addWidget(self._text)

    def append(self, msg: str):
        self._text.appendPlainText(msg)

    def clear(self):
        self._text.clear()

    def refresh_style(self, tokens):
        """Called on theme change."""
        self._t = tokens
        self._text.setStyleSheet(
            f"background-color: #16162a;"
            f" color: #d4d4d4;"
            f" border: 1px solid {self._t.color_border};"
            f" border-radius: {self._t.radius_md}px;"
            f" font-family: '{self._t.font_mono}';"
            f" font-size: {self._t.font_size_sm}pt;"
        )
