"""Voice library sidebar — card-style voice list."""
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QScrollArea, QFrame, QComboBox, QSizePolicy,
    QLineEdit, QDialogButtonBox, QFormLayout,
)
from PySide6.QtCore import Qt, Signal

from .dialogs import FramelessDialog, frameless_warning


ENGINE_COLORS = {
    "rvc": ("#a78bfa", "rgba(167,139,250,0.15)"),
    "edge-tts": ("#60a5fa", "rgba(96,165,250,0.15)"),
    "gsv": ("#34d399", "rgba(52,211,153,0.15)"),
    "moss": ("#f59e0b", "rgba(245,158,11,0.15)"),
}

ENGINE_LABELS = {"rvc": "RVC", "edge-tts": "TTS", "gsv": "GSV", "moss": "MOSS"}


class _ImportDialog(FramelessDialog):
    """Frameless dialog for importing a new voice model."""

    def __init__(self, tokens, parent=None):
        super().__init__(parent)
        self._t = tokens
        self.setMinimumWidth(420)
        self.setStyleSheet(
            f"FramelessDialog {{"
            f"background-color: {tokens.color_surface};"
            f"border: 1px solid {tokens.color_border_strong}; border-radius: 10px;"
            f"}}"
            f"QLabel {{ color: {tokens.color_text}; background: transparent; border: none; }}"
            f"QLineEdit {{"
            f"background-color: {tokens.color_bg}; color: {tokens.color_text};"
            f"border: 1px solid {tokens.color_border}; border-radius: 6px; padding: 6px 10px;"
            f"}}"
            f"QLineEdit:focus {{ border-color: {tokens.color_primary}; }}"
            f"QComboBox {{"
            f"background-color: {tokens.color_bg}; color: {tokens.color_text};"
            f"border: 1px solid {tokens.color_border}; border-radius: 6px; padding: 6px 10px;"
            f"}}")
        self._build()

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        bar = self._build_title_bar("导入模型")
        layout.addWidget(bar)

        body = QWidget()
        body.setStyleSheet("background: transparent;")
        body_lay = QVBoxLayout(body)
        body_lay.setContentsMargins(24, 16, 24, 20)
        body_lay.setSpacing(16)

        form = QFormLayout()
        form.setSpacing(10)

        self._name = QLineEdit()
        self._name.setPlaceholderText("例如：我的Moka模型")
        form.addRow("模型名称", self._name)

        self._engine = QComboBox()
        self._engine.addItems(["RVC", "GSV", "TTS"])
        form.addRow("引擎类型", self._engine)

        self._path = QLineEdit()
        self._path.setPlaceholderText("模型文件或目录路径...")
        form.addRow("模型路径", self._path)

        self._tags = _TagChipInput(self._t)
        form.addRow("自定义标签", self._tags)

        body_lay.addLayout(form)

        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btns.setCenterButtons(True)
        btns.button(QDialogButtonBox.Ok).setText("导入")
        btns.button(QDialogButtonBox.Ok).setStyleSheet(
            f"QPushButton {{"
            f"background-color: {self._t.color_primary}; color: white;"
            f"border: none; border-radius: 6px; padding: 6px 20px; font-weight: bold;"
            f"}}"
            f"QPushButton:hover {{ background-color: {self._t.color_primary_dark}; }}")
        btns.button(QDialogButtonBox.Cancel).setStyleSheet(
            "QPushButton {"
            "background: transparent; color: rgba(255,255,255,0.6);"
            "border: 1px solid rgba(255,255,255,0.15); border-radius: 6px; padding: 6px 20px;"
            "}"
            "QPushButton:hover { color: white; border-color: rgba(255,255,255,0.3); }")
        btns.accepted.connect(self._validate)
        btns.rejected.connect(self.reject)
        body_lay.addWidget(btns)

        layout.addWidget(body)

    def _validate(self):
        import os
        name = self._name.text().strip()
        path = self._path.text().strip()
        if not name:
            frameless_warning(self, "校验失败", "请输入模型名称。")
            return
        if not path:
            frameless_warning(self, "校验失败", "请输入模型路径。")
            return
        if not os.path.exists(path):
            frameless_warning(self, "校验失败", f"路径不存在：\n{path}")
            return
        self.accept()

    def result(self) -> dict:
        return {
            "name": self._name.text().strip(),
            "engine": self._engine.currentText(),
            "path": self._path.text().strip(),
            "tags": self._tags.tags(),
        }


TAG_MAX_LEN = 10


class _TagChipInput(QWidget):
    """Bilibili-style tag chip input — inline chips with X to remove, Enter/comma to add."""

    def __init__(self, tokens, parent=None):
        super().__init__(parent)
        self._t = tokens
        self._tags = []
        self._build()

    def _build(self):
        t = self._t
        self.setStyleSheet("background: transparent;")
        self._outer = QVBoxLayout(self)
        self._outer.setContentsMargins(0, 0, 0, 0)
        self._outer.setSpacing(6)

        self._chip_area = QWidget()
        self._chip_area.setStyleSheet("background: transparent;")
        self._chip_layout = QHBoxLayout(self._chip_area)
        self._chip_layout.setContentsMargins(0, 0, 0, 0)
        self._chip_layout.setSpacing(6)
        self._chip_layout.addStretch()
        self._outer.addWidget(self._chip_area)

        self._input = QLineEdit()
        self._input.setPlaceholderText("输入标签，回车添加（≤10字）")
        self._input.setMaxLength(TAG_MAX_LEN)
        self._input.setStyleSheet(
            f"QLineEdit {{"
            f"background-color: {t.color_bg};"
            f"color: {t.color_text};"
            f"border: 1px solid {t.color_border};"
            f"border-radius: 6px; padding: 6px 10px;"
            f"}}"
            f"QLineEdit:focus {{ border-color: {t.color_primary}; }}")
        self._input.returnPressed.connect(self._add_current)
        self._outer.addWidget(self._input)

    def _add_current(self):
        text = self._input.text().strip().rstrip(",")
        if text:
            # Split by comma
            parts = [p.strip() for p in text.split(",") if p.strip()]
            for p in parts:
                self._add_tag(p[:TAG_MAX_LEN])
        self._input.clear()

    def _add_tag(self, text):
        if not text or text in self._tags:
            return
        self._tags.append(text)

        chip = QFrame()
        chip.setStyleSheet(
            "QFrame {"
            "background: rgba(99,102,241,0.15);"
            "border: 1px solid rgba(99,102,241,0.3);"
            "border-radius: 10px;"
            "}")
        chip_layout = QHBoxLayout(chip)
        chip_layout.setContentsMargins(8, 3, 4, 3)
        chip_layout.setSpacing(4)

        lbl = QLabel(text)
        lbl.setStyleSheet(
            "color: #a5b4fc; font-size: 11px;"
            " background: transparent; border: none;")
        chip_layout.addWidget(lbl)

        x_btn = QPushButton("×")
        x_btn.setFixedSize(16, 16)
        x_btn.setCursor(Qt.PointingHandCursor)
        x_btn.setStyleSheet(
            "QPushButton {"
            "background: transparent; color: rgba(255,255,255,0.4);"
            "border: none; font-size: 13px; padding: 0;"
            "}"
            "QPushButton:hover { color: #ef4444; }")
        x_btn.clicked.connect(lambda: self._remove_tag(text, chip))
        chip_layout.addWidget(x_btn)

        # Insert before the stretch
        self._chip_layout.insertWidget(self._chip_layout.count() - 1, chip)

    def _remove_tag(self, text, chip):
        self._tags.remove(text)
        self._chip_layout.removeWidget(chip)
        chip.deleteLater()

    def tags(self) -> list:
        return list(self._tags)

    def set_tags(self, tags: list):
        while self._chip_layout.count() > 1:  # keep the stretch
            item = self._chip_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._tags.clear()
        for t in tags:
            self._add_tag(t)


class _ClickableFrame(QFrame):
    """QFrame that emits a clicked signal on mouse press."""
    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.PointingHandCursor)

    def mousePressEvent(self, event):
        self.clicked.emit()
        super().mousePressEvent(event)


class VoiceCardWidget(QWidget):
    voice_changed = Signal(str, dict)
    play_ref = Signal(str)
    import_requested = Signal(dict)

    def __init__(self, voices: dict, tokens, parent=None):
        super().__init__(parent)
        self._voices = voices
        self._all_voices = dict(voices)  # keep full list for filtering
        self._t = tokens
        self._cards = []
        self._selected_idx = 0
        self._build()

    def _build(self):
        t = self._t
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        hdr = QWidget()
        hdr.setStyleSheet(
            f"background-color: #0d0d12; border-bottom: 1px solid {t.color_border};")
        hdr_lay = QHBoxLayout(hdr)
        hdr_lay.setContentsMargins(12, 0, 8, 0)
        hdr_lay.setSpacing(0)
        title = QLabel("VOICES")
        title.setStyleSheet(
            f"color: {t.color_text}; font-size: 14px; font-weight: bold;"
            " background: transparent; border: none;")
        hdr_lay.addWidget(title)
        hdr_lay.addStretch()
        self._add_btn = QPushButton("+")
        self._add_btn.setFixedSize(24, 24)
        self._add_btn.setCursor(Qt.PointingHandCursor)
        self._add_btn.setToolTip("导入模型")
        self._add_btn.setStyleSheet(
            "QPushButton {"
            "background: transparent; color: rgba(255,255,255,0.65);"
            "border: 1px solid rgba(255,255,255,0.25); border-radius: 8px;"
            "font-size: 13px; font-weight: bold; padding: 0;"
            "}"
            "QPushButton:hover {"
            "color: white; border-color: rgba(255,255,255,0.5);"
            "background: rgba(255,255,255,0.08);"
            "}")
        self._add_btn.clicked.connect(self._on_import)
        hdr_lay.addWidget(self._add_btn)
        root.addWidget(hdr)
        hdr.setFixedHeight(50)

        # Search box
        self._search = QLineEdit()
        self._search.setPlaceholderText("搜索音色...")
        self._search.setClearButtonEnabled(True)
        self._search.setStyleSheet(
            "QLineEdit {"
            f"background-color: {t.color_bg}; color: {t.color_text};"
            f"border: 1px solid {t.color_border}; border-radius: 6px;"
            "padding: 5px 8px; font-size: 11px; margin: 8px 10px 4px 10px;"
            "}"
            f"QLineEdit:focus {{ border-color: {t.color_primary}; }}")
        self._search.textChanged.connect(self._apply_filter)
        root.addWidget(self._search)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet(
            f"QScrollArea {{ background-color: #0d0d12; border: none; }}"
            f"QScrollBar:vertical {{ background: #0d0d12; width: 6px; }}"
            f"QScrollBar::handle:vertical {{ background: {t.color_border};"
            f" border-radius: 3px; min-height: 20px; }}"
            f"QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}")

        inner = QWidget()
        inner.setStyleSheet("background-color: #0d0d12;")
        self._card_layout = QVBoxLayout(inner)
        self._card_layout.setContentsMargins(10, 0, 10, 10)
        self._card_layout.setSpacing(8)

        scroll.setWidget(inner)
        root.addWidget(scroll, 1)

        ft = QWidget()
        ft.setStyleSheet(
            f"background-color: #0d0d12; border-top: 1px solid {t.color_border};")
        ft_lay = QHBoxLayout(ft)
        ft_lay.setContentsMargins(12, 4, 12, 4)
        self._count_label = QLabel(f"共 {len(self._voices)} 个音色模型")
        self._count_label.setStyleSheet(
            "color: rgba(255,255,255,0.3); font-size: 11px;"
            " background: transparent; border: none;")
        self._count_label.setAlignment(Qt.AlignCenter)
        ft_lay.addWidget(self._count_label)
        root.addWidget(ft)

        self._rebuild_cards()

    def _rebuild_cards(self):
        while self._card_layout.count():
            item = self._card_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._cards.clear()

        if not self._voices:
            empty = QLabel("暂无匹配音色")
            empty.setAlignment(Qt.AlignCenter)
            empty.setStyleSheet(
                "color: rgba(255,255,255,0.25); font-size: 12px;"
                " background: transparent; border: none; padding: 24px 0;")
            self._card_layout.addWidget(empty)

        for i, (name, v) in enumerate(self._voices.items()):
            card = self._make_card(name, v, i)
            self._card_layout.addWidget(card)
            self._cards.append(card)

        self._card_layout.addStretch()
        if self._cards:
            self._select_card(0, emit=False)
        self._count_label.setText(f"共 {len(self._cards)} 个音色模型")

    def _apply_filter(self, text):
        query = text.strip().lower()
        if query:
            filtered = {name: info for name, info in self._all_voices.items()
                        if query in name.lower()}
        else:
            filtered = dict(self._all_voices)
        self._voices = filtered
        self._rebuild_cards()

    def _make_card(self, name, vinfo, idx):
        engine = vinfo.get("engine", "rvc")
        tags = vinfo.get("tags", [])
        ec, ebg = ENGINE_COLORS.get(engine, ENGINE_COLORS["rvc"])
        eng_label = ENGINE_LABELS.get(engine, engine.upper())

        frame = _ClickableFrame()
        frame._voice_name = name
        frame.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        frame.clicked.connect(lambda: self._select_card(idx, emit=True))

        layout = QVBoxLayout(frame)
        layout.setContentsMargins(14, 8, 14, 10)
        layout.setSpacing(8)

        # Row 1: name + engine badge
        r1 = QHBoxLayout()
        r1.setSpacing(6)
        name_lbl = QLabel(name)
        name_lbl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        name_lbl.setWordWrap(True)
        name_lbl.setStyleSheet(
            "color: white; font-size: 13px; font-weight: bold;"
            " background: transparent; border: none;")
        r1.addWidget(name_lbl, 1)

        # Engine badge — always visible, readable colors
        engine_badge = QLabel(eng_label)
        engine_badge.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        engine_badge.setStyleSheet(
            f"background: {ebg}; color: {ec};"
            f" border-radius: 4px; padding: 2px 6px; font-size: 10px;"
            f" font-weight: bold; border: none;")
        r1.addWidget(engine_badge)
        layout.addLayout(r1)

        # Row 2: per-voice tags for TTS (e.g. 女声, 东北话)
        if engine == "edge-tts" and tags:
            r2 = QHBoxLayout()
            r2.setSpacing(4)
            for tag in tags:
                tag_lbl = QLabel(tag)
                tag_lbl.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
                tag_lbl.setStyleSheet(
                    "color: rgba(255,255,255,0.4); font-size: 10px;"
                    " background: rgba(255,255,255,0.06); border-radius: 4px;"
                    " padding: 2px 6px; border: none;")
                r2.addWidget(tag_lbl)
            r2.addStretch()
            layout.addLayout(r2)

        frame.setStyleSheet(self._card_style(ec, selected=False))
        return frame

    def _card_style(self, accent, selected=False):
        if selected:
            return (
                f"_ClickableFrame {{"
                f"background-color: rgba(99,102,241,0.08);"
                f"border: 1px solid {accent};"
                f"border-radius: 8px;"
                f"}}"
                f"_ClickableFrame:hover {{"
                f"background-color: rgba(99,102,241,0.12);"
                f"}}"
            )
        return (
            "_ClickableFrame {"
            "background-color: rgba(255,255,255,0.02);"
            "border: 1px solid rgba(255,255,255,0.05);"
            "border-radius: 8px;"
            "}"
            "_ClickableFrame:hover {"
            "background-color: rgba(255,255,255,0.05);"
            "border-color: rgba(99,102,241,0.3);"
            "}"
        )

    def _select_card(self, idx, emit=True):
        if idx < 0 or idx >= len(self._cards):
            return
        self._selected_idx = idx
        names = list(self._voices.keys())
        vinfo = self._voices.get(names[idx], {})

        engine = vinfo.get("engine", "rvc")
        ec, _ = ENGINE_COLORS.get(engine, ENGINE_COLORS["rvc"])
        for i, card in enumerate(self._cards):
            card.setStyleSheet(self._card_style(ec, selected=(i == idx)))

        if emit:
            self.voice_changed.emit(names[idx], vinfo)

    def _on_import(self):
        dlg = _ImportDialog(self._t, self)
        if dlg.exec() == QDialog.Accepted:
            data = dlg.result()
            self.import_requested.emit(data)

    @property
    def current_voice(self):
        names = list(self._voices.keys())
        if 0 <= self._selected_idx < len(names):
            return names[self._selected_idx]
        return ""

    def set_voices(self, voices: dict):
        self._all_voices = dict(voices)
        self._voices = voices
        self._selected_idx = 0
        self._search.clear()
        self._rebuild_cards()
        if voices:
            names = list(voices.keys())
            self.voice_changed.emit(names[0], voices.get(names[0], {}))
