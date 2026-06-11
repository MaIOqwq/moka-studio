"""Output settings card."""
import os
from PySide6.QtWidgets import (
    QGroupBox, QVBoxLayout, QHBoxLayout, QWidget,
    QLabel, QLineEdit, QPushButton,
)
from PySide6.QtCore import Qt

from .dialogs import frameless_dir_select


class OutputCard(QGroupBox):
    def __init__(self, tokens, project_root, parent=None):
        super().__init__("输出设置", parent)
        self._t = tokens
        self._project_root = project_root
        self.voice_subdir = ""
        self._build()

    def _build(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 8, 0, 8)

        # Directory row
        dir_row = QWidget()
        dir_row.setStyleSheet("background: transparent; border: none;")
        dir_lay = QHBoxLayout(dir_row)
        dir_lay.setContentsMargins(0, 0, 0, 0)

        dir_lbl = QLabel("目录:")
        dir_lbl.setStyleSheet(
            f"color: {self._t.color_text_secondary}; background: transparent;"
            f" border: none;")
        dir_lay.addWidget(dir_lbl)

        self.dir_edit = QLineEdit()
        self.dir_edit.setText(os.path.join(self._project_root, "output"))
        dir_lay.addWidget(self.dir_edit, 1)

        dir_btn = QPushButton("浏览...")
        dir_btn.setCursor(Qt.PointingHandCursor)
        dir_btn.setStyleSheet(
            "QPushButton {"
            "background: rgba(255,255,255,0.06); color: rgba(255,255,255,0.7);"
            "border: 1px solid rgba(255,255,255,0.15); border-radius: 6px;"
            "padding: 6px 14px; font-size: 11px;"
            "}"
            "QPushButton:hover {"
            "color: white; border-color: rgba(255,255,255,0.35);"
            "background: rgba(255,255,255,0.1);"
            "}")
        dir_btn.clicked.connect(self._browse_dir)
        dir_lay.addWidget(dir_btn)

        lay.addWidget(dir_row)

        # File name row
        name_row = QWidget()
        name_row.setStyleSheet("background: transparent; border: none;")
        name_lay = QHBoxLayout(name_row)
        name_lay.setContentsMargins(0, 4, 0, 0)

        name_lbl = QLabel("文件:")
        name_lbl.setStyleSheet(
            f"color: {self._t.color_text_muted}; background: transparent;"
            f" border: none; font-size: {self._t.font_size_sm}pt;")
        name_lay.addWidget(name_lbl)

        self.name_label = QLabel("yukina_tts.wav")
        self.name_label.setStyleSheet(
            f"color: {self._t.color_text}; background: transparent;"
            f" border: none; font-weight: bold;")
        name_lay.addWidget(self.name_label, 1)

        lay.addWidget(name_row)

    def _browse_dir(self):
        d = frameless_dir_select(
            self, "选择输出文件夹", self.dir_edit.text())
        if d:
            self.dir_edit.setText(d)

    @property
    def output_dir(self) -> str:
        return self.dir_edit.text().strip()

    @property
    def output_name(self) -> str:
        return self.name_label.text()
