"""Shared UI helpers reused across pages."""
from PySide6.QtWidgets import (
    QWidget, QHBoxLayout, QPushButton, QScrollArea, QFrame,
)
from PySide6.QtCore import Qt, Signal


# ── style helpers ──

def card_style(t, accent=None):
    border = accent or t.color_border
    return (
        f"background-color: {t.color_surface};"
        f"border: 1px solid {border};"
        f"border-radius: {t.radius_md}px;"
    )


def btn_primary(t, bg=None):
    c = bg or t.color_primary
    return (
        f"QPushButton {{"
        f"background-color: {c}; color: white; border: none;"
        f"border-radius: {t.radius_md}px; font-size: {t.font_size_lg}pt;"
        f"font-weight: bold; padding: 10px 24px;"
        f"}}"
        f"QPushButton:hover {{ background-color: {t.color_primary_dark}; }}"
        f"QPushButton:disabled {{"
        f"background-color: rgba(255,255,255,0.08); color: rgba(255,255,255,0.25);"
        f"}}"
    )


def btn_outline(t):
    return (
        f"QPushButton {{"
        f"background: rgba(255,255,255,0.05); color: {t.color_text_secondary};"
        f"border: 1px solid {t.color_border}; border-radius: {t.radius_md}px;"
        f"font-size: {t.font_size_sm}pt; padding: 6px 14px;"
        f"}}"
        f"QPushButton:hover {{"
        f"color: white; border-color: {t.color_border_strong};"
        f"background: rgba(255,255,255,0.08);"
        f"}}"
    )


def wrap_scroll(t, content):
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.NoFrame)
    scroll.setStyleSheet(
        f"QScrollArea {{ background-color: {t.color_bg}; border: none; }}"
        f"QScrollBar:vertical {{ background: {t.color_bg}; width: 6px; }}"
        f"QScrollBar::handle:vertical {{ background: {t.color_border};"
        f" border-radius: 3px; min-height: 20px; }}"
        "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }")
    scroll.setWidget(content)
    return scroll


# ── ModeToggle ──

class ModeToggle(QWidget):
    toggled = Signal(int)

    def __init__(self, t, parent=None):
        super().__init__(parent)
        self._t = t
        self._active = 0
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        self._ai_btn = QPushButton("AI 智能模式")
        self._manual_btn = QPushButton("手动模式")
        self._ai_btn.setCursor(Qt.PointingHandCursor)
        self._manual_btn.setCursor(Qt.PointingHandCursor)
        self._ai_btn.setFixedHeight(32)
        self._manual_btn.setFixedHeight(32)

        self._ai_btn.clicked.connect(lambda: self._switch(0))
        self._manual_btn.clicked.connect(lambda: self._switch(1))

        lay.addWidget(self._ai_btn)
        lay.addWidget(self._manual_btn)
        self._apply_styles()

    def _switch(self, idx):
        self._active = idx
        self._apply_styles()
        self.toggled.emit(idx)

    def _apply_styles(self):
        t = self._t
        active_ss = (
            f"QPushButton {{"
            f"background-color: {t.color_primary}; color: white;"
            f"border: 1px solid {t.color_primary};"
            f"border-radius: {t.radius_sm}px; font-size: {t.font_size_sm}pt;"
            f"font-weight: bold; padding: 0 16px;"
            f"}}"
        )
        inactive_ss = (
            f"QPushButton {{"
            f"background-color: {t.color_surface};"
            f"color: {t.color_text_muted};"
            f"border: 1px solid {t.color_border};"
            f"border-radius: {t.radius_sm}px; font-size: {t.font_size_sm}pt;"
            f"padding: 0 16px;"
            f"}}"
            f"QPushButton:hover {{ color: {t.color_text};"
            f"border-color: {t.color_border_strong}; }}"
        )
        self._ai_btn.setStyleSheet(active_ss if self._active == 0 else inactive_ss)
        self._manual_btn.setStyleSheet(active_ss if self._active == 1 else inactive_ss)
