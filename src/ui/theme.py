"""
Theme manager — dark-only by default (Moka Studio spec).
Generates QSS from design tokens.
"""
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QObject, Signal

from .tokens import DesignTokens, DarkTokens


class ThemeManager(QObject):
    """Manages theme state and QSS generation."""

    theme_changed = Signal(object)

    def __init__(self, app: QApplication):
        super().__init__()
        self._app = app
        self._dark = True
        self._tokens = DarkTokens()
        self._apply_qss()

    @property
    def tokens(self) -> DesignTokens:
        return self._tokens

    @property
    def is_dark(self) -> bool:
        return self._dark

    def toggle(self):
        self._dark = not self._dark
        self._tokens = DarkTokens() if self._dark else DesignTokens()
        self._apply_qss()
        self.theme_changed.emit(self._tokens)

    def _apply_qss(self):
        t = self._tokens
        qss = f"""
            QWidget {{
                font-family: "{t.font_family}";
                font-size: {t.font_size_md}pt;
                color: {t.color_text};
            }}

            QGroupBox {{
                background-color: {t.color_surface};
                border: 1px solid {t.color_border_strong};
                border-radius: {t.radius_lg}px;
                margin-top: {t.spacing_md}px;
                padding: 14px 14px 12px 14px;
                padding-top: 22px;
                font-weight: bold;
                font-size: {t.font_size_lg}pt;
                color: {t.color_primary};
            }}
            QGroupBox::title {{
                subcontrol-origin: margin;
                left: 14px;
                padding: 0 6px;
                color: {t.color_primary};
                background-color: {t.color_surface};
            }}

            QPushButton {{
                background-color: {t.color_surface};
                border: 1px solid {t.color_border};
                border-radius: {t.radius_md}px;
                padding: {t.spacing_sm}px {t.spacing_lg}px;
                min-height: {t.widget_height}px;
            }}
            QPushButton:hover {{
                background-color: {t.color_surface_hover};
                border-color: {t.color_primary};
            }}
            QPushButton:pressed {{
                background-color: {t.color_primary_bg};
            }}
            QPushButton:disabled {{
                color: {t.color_text_muted};
            }}

            QPushButton[cssClass="primary"] {{
                background-color: {t.color_primary};
                color: white;
                border: none;
                font-weight: bold;
                font-size: {t.font_size_lg}pt;
                padding: {t.spacing_md}px {t.spacing_xl}px;
            }}
            QPushButton[cssClass="primary"]:hover {{
                background-color: {t.color_primary_dark};
            }}
            QPushButton[cssClass="primary"]:disabled {{
                background-color: rgba(255,255,255,0.08);
                color: rgba(255,255,255,0.25);
            }}

            QLineEdit, QPlainTextEdit, QTextEdit {{
                background-color: {t.color_surface};
                border: 1px solid {t.color_border};
                border-radius: {t.radius_md}px;
                padding: {t.spacing_sm}px;
                selection-background-color: {t.color_primary};
                selection-color: white;
            }}
            QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus {{
                border-color: {t.color_border_focus};
            }}

            QComboBox {{
                background-color: {t.color_surface};
                color: {t.color_text};
                border: 1px solid {t.color_border};
                border-radius: {t.radius_md}px;
                padding: 4px 8px;
                min-height: {t.widget_height}px;
            }}
            QComboBox:hover {{ border-color: {t.color_primary}; }}
            QComboBox::drop-down {{
                background: transparent;
                border: none;
                width: 24px;
            }}
            QComboBox::down-arrow {{
                image: none;
                border: none;
            }}
            QComboBox QAbstractItemView {{
                background-color: {t.color_surface};
                color: {t.color_text};
                border: 1px solid {t.color_border};
                outline: none;
                selection-background-color: {t.color_primary};
                selection-color: white;
            }}

            QSlider::groove:horizontal {{
                background: {t.color_bg};
                border-radius: 3px;
                height: 6px;
            }}
            QSlider::handle:horizontal {{
                background: {t.color_primary};
                width: 14px;
                height: 14px;
                margin: -5px 0;
                border-radius: 7px;
            }}
            QSlider::sub-page:horizontal {{
                background: {t.color_primary};
                border-radius: 3px;
            }}

            QCheckBox, QRadioButton {{
                spacing: {t.spacing_sm}px;
                background: transparent;
            }}
            QCheckBox::indicator, QRadioButton::indicator {{
                width: 16px;
                height: 16px;
                border: 2px solid {t.color_border};
                border-radius: 4px;
                background: {t.color_surface};
            }}
            QRadioButton::indicator {{ border-radius: 8px; }}
            QCheckBox::indicator:checked, QRadioButton::indicator:checked {{
                background: {t.color_primary};
                border-color: {t.color_primary};
            }}

            QProgressBar {{
                background-color: rgba(255,255,255,0.04);
                border: none;
                border-radius: 3px;
                height: 4px;
                text-align: center;
            }}
            QProgressBar::chunk {{
                background-color: {t.color_primary};
                border-radius: 3px;
            }}

            QScrollBar:vertical {{
                background: {t.color_bg};
                width: 6px;
                border-radius: 3px;
            }}
            QScrollBar::handle:vertical {{
                background: {t.color_border};
                border-radius: 3px;
                min-height: 20px;
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
                height: 0;
            }}

            QScrollBar:horizontal {{
                background: {t.color_bg};
                height: 6px;
                border-radius: 3px;
            }}
            QScrollBar::handle:horizontal {{
                background: {t.color_border};
                border-radius: 3px;
                min-width: 20px;
            }}
            QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
                width: 0;
            }}

            QToolTip {{
                background-color: {t.color_surface};
                color: {t.color_text};
                border: 1px solid {t.color_border};
                border-radius: {t.radius_sm}px;
                padding: {t.spacing_xs}px {t.spacing_sm}px;
            }}

            QSplitter::handle {{
                background-color: {t.color_border};
            }}

            QTabWidget::pane {{
                border: none;
                background-color: {t.color_bg};
            }}
            QTabBar::tab {{
                background: transparent;
                color: {t.color_text_muted};
                border: none;
                border-bottom: 2px solid transparent;
                padding: {t.spacing_sm}px {t.spacing_lg}px;
                margin-right: 4px;
            }}
            QTabBar::tab:selected {{
                color: {t.color_text};
                border-bottom: 2px solid {t.color_primary};
            }}
            QTabBar::tab:hover {{
                color: {t.color_text};
            }}
        """
        self._app.setStyleSheet(qss)
