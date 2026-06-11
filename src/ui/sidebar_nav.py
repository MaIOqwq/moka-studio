"""Sidebar navigation — page switching + theme toggle."""
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton
from PySide6.QtCore import Qt, Signal


class SidebarNav(QWidget):
    """Left sidebar with nav items and theme toggle."""
    page_changed = Signal(int)
    theme_toggled = Signal()

    NAV_ITEMS = [
        ("", "合成工作台"),
        ("", "模型训练"),
        ("", "模型管理"),
    ]

    def __init__(self, tokens, parent=None):
        super().__init__(parent)
        self._t = tokens
        self._buttons = []
        self._active_idx = 0
        self._build()

    def _build(self):
        t = self._t
        self.setFixedWidth(t.sidebar_width)
        self.setStyleSheet(
            f"background-color: #0d0d12; border-right: 1px solid {t.color_border};")

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # App logo / title
        logo_w = QWidget()
        logo_w.setStyleSheet("background: transparent; border: none;")
        logo_lay = QVBoxLayout(logo_w)
        logo_lay.setContentsMargins(20, 20, 20, 16)
        logo_lay.setSpacing(2)

        title = QLabel("Moka Studio")
        title.setStyleSheet(
            "color: white; font-size: 18px; font-weight: bold;"
            " background: transparent; border: none;")
        logo_lay.addWidget(title)

        subtitle = QLabel("AI 语音合成工作站")
        subtitle.setStyleSheet(
            f"color: {t.color_text_muted}; font-size: 11px;"
            " background: transparent; border: none;")
        logo_lay.addWidget(subtitle)

        root.addWidget(logo_w)

        # Divider
        div = QWidget()
        div.setFixedHeight(1)
        div.setStyleSheet(
            f"background-color: {t.color_border}; border: none;"
            " margin: 0 16px;")
        root.addWidget(div)

        # Nav items
        root.addSpacing(8)
        for i, (icon, label) in enumerate(self.NAV_ITEMS):
            btn = QPushButton(f"  {label}")
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFixedHeight(40)
            is_active = (i == self._active_idx)
            btn.setStyleSheet(self._nav_style(is_active))
            btn.clicked.connect(lambda checked, idx=i: self._on_click(idx))
            self._buttons.append(btn)
            root.addWidget(btn)

        root.addStretch()

        # Bottom: theme toggle
        bot = QWidget()
        bot.setStyleSheet("background: transparent; border: none;")
        bot_lay = QVBoxLayout(bot)
        bot_lay.setContentsMargins(16, 12, 16, 16)
        bot_lay.setSpacing(8)

        div2 = QWidget()
        div2.setFixedHeight(1)
        div2.setStyleSheet(
            f"background-color: {t.color_border}; border: none;")
        bot_lay.addWidget(div2)
        bot_lay.addSpacing(4)

        self._theme_btn = QPushButton("  ☀ 明暗切换")
        self._theme_btn.setCursor(Qt.PointingHandCursor)
        self._theme_btn.setFixedHeight(34)
        self._theme_btn.setStyleSheet(
            "QPushButton {"
            "background: transparent; color: rgba(255,255,255,0.4);"
            "border: none; border-radius: 6px; text-align: left;"
            "font-size: 11px; padding-left: 8px;"
            "}"
            "QPushButton:hover {"
            "background: rgba(255,255,255,0.04); color: rgba(255,255,255,0.7);"
            "}")
        self._theme_btn.clicked.connect(self.theme_toggled.emit)
        bot_lay.addWidget(self._theme_btn)

        root.addWidget(bot)

    def _nav_style(self, active):
        t = self._t
        if active:
            return (
                "QPushButton {"
                f"background-color: rgba(99,102,241,0.12);"
                f"color: #6366f1;"
                f"border: none; border-left: 3px solid #6366f1;"
                "border-radius: 0px 6px 6px 0px; text-align: left;"
                "font-size: 12px; font-weight: bold;"
                "margin: 0 12px 0 0; padding-left: 17px;"
                "}"
            )
        return (
            "QPushButton {"
            "background: transparent; color: rgba(255,255,255,0.5);"
            "border: none; border-left: 3px solid transparent;"
            "border-radius: 0px; text-align: left;"
            "font-size: 12px;"
            "margin: 0 12px 0 0; padding-left: 20px;"
            "}"
            "QPushButton:hover {"
            "color: rgba(255,255,255,0.8);"
            "background: rgba(255,255,255,0.03);"
            "}"
        )

    def _on_click(self, idx):
        if idx == self._active_idx:
            return
        self._active_idx = idx
        for i, btn in enumerate(self._buttons):
            btn.setStyleSheet(self._nav_style(i == idx))
        self.page_changed.emit(idx)

    def set_active(self, idx):
        self._on_click(idx)
