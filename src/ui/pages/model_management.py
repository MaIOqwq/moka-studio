"""Model Management page — view, filter, manage, import/export voice models."""
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QGroupBox, QScrollArea, QFrame, QComboBox, QLineEdit,
    QGridLayout, QCheckBox, QGraphicsDropShadowEffect,
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor

from engines import EngineRegistry
from engine import register_voice, delete_voice, rename_voice, update_voice_tags
from ..dialogs import (
    FramelessDialog, frameless_confirm, frameless_warning, frameless_input_text,
)
from ..voice_card import _TagChipInput, _ImportDialog

ENGINE_COLORS = {
    "rvc": ("#8b5cf6", "rgba(139,92,246,0.12)"),
    "gsv": ("#22c55e", "rgba(34,197,94,0.12)"),
    "tts": ("#f59e0b", "rgba(245,158,11,0.12)"),
}


class _ModelDetailDialog(FramelessDialog):
    """Frameless popup showing full model metadata with editable tags."""

    def __init__(self, name, info, tokens, parent=None):
        super().__init__(parent)
        self._t = tokens
        self._name = name
        self._info = info
        self._tags = list(info.get("tags", []))
        self.setMinimumSize(460, 380)
        self.setStyleSheet(
            f"FramelessDialog {{"
            f"background-color: {tokens.color_surface};"
            f"border: 1px solid {tokens.color_border_strong}; border-radius: 10px;"
            f"}}")

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        bar = self._build_title_bar(f"模型详情 — {name}")
        lay.addWidget(bar)

        body = QWidget()
        body.setStyleSheet("background: transparent;")
        body_lay = QVBoxLayout(body)
        body_lay.setContentsMargins(20, 12, 20, 16)
        body_lay.setSpacing(10)

        engine = info.get("engine", "—")
        ec, _ = ENGINE_COLORS.get(engine, ENGINE_COLORS["rvc"])
        eng_lbl = QLabel(f"引擎: {engine.upper()}")
        eng_lbl.setStyleSheet(
            f"color: {ec}; font-size: 13px; font-weight: bold;"
            " background: transparent; border: none;")
        body_lay.addWidget(eng_lbl)

        for key, label_text in [
            ("type", "类型"), ("model", "模型路径"), ("index", "索引路径"),
            ("f0_method", "F0 算法"), ("pitch", "默认音高"),
        ]:
            val = info.get(key, "")
            if val:
                self._add_row(body_lay, label_text, str(val))

        ref_display = info.get("ref_display", info.get("ref_audios", []))
        if ref_display:
            self._add_row(body_lay, "参考音频", "\n".join(str(r) for r in ref_display))

        # Editable tags
        tag_label = QLabel("标签")
        tag_label.setStyleSheet(
            f"color: {tokens.color_text_muted}; font-size: 12px;"
            " background: transparent; border: none;")
        body_lay.addWidget(tag_label)

        self._tag_input = _TagChipInput(tokens)
        self._tag_input.set_tags(self._tags)
        body_lay.addWidget(self._tag_input)

        body_lay.addStretch()

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        save_btn = QPushButton("保存更改")
        save_btn.setCursor(Qt.PointingHandCursor)
        save_btn.setStyleSheet(
            "QPushButton {"
            "background-color: #6366f1; color: white; border: none;"
            "border-radius: 6px; font-size: 12px; font-weight: bold;"
            "padding: 8px 20px;"
            "}"
            "QPushButton:hover { background-color: #5558e3; }")
        save_btn.clicked.connect(self._save_and_close)
        btn_row.addWidget(save_btn)
        body_lay.addLayout(btn_row)

        lay.addWidget(body)

    def _add_row(self, parent, label, value):
        t = self._t
        row = QHBoxLayout()
        lbl = QLabel(label)
        lbl.setFixedWidth(80)
        lbl.setStyleSheet(
            f"color: {t.color_text_muted}; font-size: 11px;"
            " background: transparent; border: none;")
        row.addWidget(lbl)
        val = QLabel(value)
        val.setWordWrap(True)
        val.setStyleSheet(
            f"color: {t.color_text_secondary}; font-size: 11px;"
            f" font-family: {t.font_mono}; background: transparent; border: none;")
        row.addWidget(val, 1)
        parent.addLayout(row)

    def _save_and_close(self):
        self._tags = self._tag_input.tags()
        self.accept()

    def result_tags(self):
        return list(self._tags)


class _ModelDownloadDialog(FramelessDialog):
    """Dialog showing common RVC/GSV model download sites."""

    SITES = [
        ("Hugging Face — 搜索 RVC 模型",
         "https://huggingface.co/models?search=RVC",
         "全球最大模型社区，搜索 \"RVC\" 即可找到海量音色模型"),
        ("Hugging Face — 搜索 GPT-SoVITS 模型",
         "https://huggingface.co/models?search=GPT-SoVITS",
         "搜索 GSV 格式音色模型"),
        ("GitHub — RVC 官方项目",
         "https://github.com/RVC-Project/Retrieval-based-Voice-Conversion-WebUI",
         "RVC 官方仓库，包含训练说明和社区链接"),
        ("GitHub — RVC-Boss / GPT-SoVITS",
         "https://github.com/RVC-Boss/GPT-SoVITS",
         "GSV 官方仓库，训练/推理一体"),
        ("GitHub — RVC 社区模型收集",
         "https://github.com/starxdx/RVC-Studio-models",
         "社区整理的模型合集"),
        ("ModelScope 魔搭社区 — 搜索 RVC",
         "https://modelscope.cn/models?search=RVC",
         "阿里魔搭社区，中文 RVC 模型较多"),
    ]

    def __init__(self, tokens, parent=None):
        super().__init__(parent)
        self._t = tokens
        self.setMinimumSize(500, 400)
        self.setStyleSheet(
            f"FramelessDialog {{"
            f"background-color: {tokens.color_surface};"
            f"border: 1px solid {tokens.color_border_strong}; border-radius: 10px;"
            f"}}")

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        bar = self._build_title_bar("下载模型 — 常用社区与站点")
        lay.addWidget(bar)

        body = QWidget()
        body.setStyleSheet("background: transparent;")
        body_lay = QVBoxLayout(body)
        body_lay.setContentsMargins(20, 16, 20, 20)
        body_lay.setSpacing(8)

        hint = QLabel("点击下方链接将在浏览器中打开对应网站：")
        hint.setStyleSheet(
            f"color: {tokens.color_text_muted}; font-size: 11px;"
            " background: transparent; border: none; padding-bottom: 4px;")
        hint.setWordWrap(True)
        body_lay.addWidget(hint)

        for i, (title, url, desc) in enumerate(self.SITES):
            card = self._build_site_card(title, url, desc, tokens)
            body_lay.addWidget(card)

        body_lay.addStretch()
        lay.addWidget(body)

    def _build_site_card(self, title, url, desc, t):
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtCore import QUrl

        card = QFrame()
        card.setCursor(Qt.PointingHandCursor)
        border_color = t.color_border
        card.setStyleSheet(
            f"QFrame {{"
            f"background-color: {t.color_bg};"
            f"border: 1px solid {border_color}; border-radius: 8px;"
            f"padding: 10px 14px;"
            f"}}"
            f"QFrame:hover {{"
            f"background: rgba(255,255,255,0.04);"
            f"border-color: {t.color_primary};"
            f"}}")

        card_lay = QVBoxLayout(card)
        card_lay.setContentsMargins(0, 0, 0, 0)
        card_lay.setSpacing(3)

        title_lbl = QLabel(title)
        title_lbl.setStyleSheet(
            f"color: {t.color_primary}; font-size: 12px; font-weight: bold;"
            " background: transparent; border: none;")
        card_lay.addWidget(title_lbl)

        desc_lbl = QLabel(desc)
        desc_lbl.setStyleSheet(
            f"color: {t.color_text_muted}; font-size: 10px;"
            " background: transparent; border: none;")
        desc_lbl.setWordWrap(True)
        card_lay.addWidget(desc_lbl)

        url_lbl = QLabel(url)
        url_lbl.setStyleSheet(
            f"color: {t.color_text_secondary}; font-size: 10px;"
            " background: transparent; border: none;")
        card_lay.addWidget(url_lbl)

        def mouse_press(event, u=url):
            QDesktopServices.openUrl(QUrl(u))

        card.mousePressEvent = mouse_press
        return card


class ModelManagement(QWidget):
    """Model management with detail cards, filter, search, batch delete."""

    model_changed = Signal()

    def __init__(self, tokens, parent=None):
        super().__init__(parent)
        self._t = tokens
        self._batch_mode = False
        self._selected_models = set()
        self._build()

    def _all_models(self):
        models = []
        for name, info in EngineRegistry.get("rvc").get_voices().items():
            models.append((name, info))
        gsv = EngineRegistry.get("gsv").get_voices()
        for name, info in gsv.items():
            models.append((name, info))
        tts = EngineRegistry.get("tts").get_voices()
        for name, info in tts.items():
            models.append((name, info))
        return models

    def _build(self):
        t = self._t
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        hdr = QWidget()
        hdr.setStyleSheet(
            f"background-color: {t.color_bg}; border-bottom: 1px solid {t.color_border};")
        hdr_lay = QHBoxLayout(hdr)
        hdr_lay.setContentsMargins(20, 0, 20, 0)
        title = QLabel("模型管理")
        title.setStyleSheet(
            "color: white; font-size: 16px; font-weight: bold;"
            " background: transparent; border: none;")
        hdr_lay.addWidget(title)
        hdr_lay.addStretch()

        models = self._all_models()
        stats = QWidget()
        stats.setStyleSheet("background: transparent;")
        stats_lay = QHBoxLayout(stats)
        stats_lay.setContentsMargins(0, 0, 0, 0)
        stats_lay.setSpacing(10)

        rvc_count = len(EngineRegistry.get("rvc").get_voices())
        gsv_count = len(EngineRegistry.get("gsv").get_voices())
        tts_count = len(EngineRegistry.get("tts").get_voices())

        stats_lay.addWidget(self._stat_card("RVC 模型", str(rvc_count), "#8b5cf6"))
        stats_lay.addWidget(self._stat_card("GSV 模型", str(gsv_count), "#22c55e"))
        stats_lay.addWidget(self._stat_card("TTS 音色", str(tts_count), "#f59e0b"))
        stats_lay.addWidget(self._stat_card("总计", str(len(models)), "#6366f1"))

        hdr_lay.addWidget(stats)
        hdr.setFixedHeight(56)
        root.addWidget(hdr)

        toolbar = QWidget()
        toolbar.setStyleSheet(f"background-color: {t.color_bg};")
        toolbar_lay = QHBoxLayout(toolbar)
        toolbar_lay.setContentsMargins(20, 8, 20, 8)
        toolbar_lay.setSpacing(10)

        filter_lbl = QLabel("引擎筛选:")
        filter_lbl.setStyleSheet(
            f"color: {t.color_text_muted}; font-size: 11px;"
            " background: transparent; border: none;")
        toolbar_lay.addWidget(filter_lbl)

        self._filter_combo = QComboBox()
        self._filter_combo.addItems(["全部", "RVC", "GPT-SoVITS", "TTS"])
        self._filter_combo.setMinimumHeight(28)
        self._filter_combo.setStyleSheet(self._combo_style(t))
        self._filter_combo.currentTextChanged.connect(self._on_filter_changed)
        toolbar_lay.addWidget(self._filter_combo)

        search_lbl = QLabel("搜索:")
        search_lbl.setStyleSheet(
            f"color: {t.color_text_muted}; font-size: 11px;"
            " background: transparent; border: none;")
        toolbar_lay.addWidget(search_lbl)

        self._search_input = QLineEdit()
        self._search_input.setPlaceholderText("按名称搜索音色模型...")
        self._search_input.setMinimumHeight(28)
        self._search_input.setStyleSheet(
            f"background-color: {t.color_surface}; color: {t.color_text};"
            f"border: 1px solid {t.color_border}; border-radius: 4px;"
            f"padding: 2px 8px; font-size: 11px;")
        self._search_input.textChanged.connect(self._on_filter_changed)
        toolbar_lay.addWidget(self._search_input, 1)

        # Add model button
        add_btn = QPushButton("添加模型")
        add_btn.setCursor(Qt.PointingHandCursor)
        add_btn.setStyleSheet(
            "QPushButton {"
            "background-color: #6366f1; color: white;"
            "border: none; border-radius: 6px;"
            "padding: 4px 14px; font-size: 11px; font-weight: bold;"
            "}"
            "QPushButton:hover { background-color: #5558e3; }")
        add_btn.clicked.connect(self._on_add_model)
        toolbar_lay.addWidget(add_btn)

        # Download model button
        dl_btn = QPushButton("下载模型")
        dl_btn.setCursor(Qt.PointingHandCursor)
        dl_btn.setStyleSheet(
            "QPushButton {"
            "background: rgba(255,255,255,0.06); color: rgba(255,255,255,0.85);"
            "border: 1px solid rgba(255,255,255,0.2); border-radius: 6px;"
            "padding: 4px 14px; font-size: 11px;"
            "}"
            "QPushButton:hover {"
            "color: white; border-color: #22c55e;"
            "background: rgba(34,197,94,0.1);"
            "}")
        dl_btn.clicked.connect(self._on_download_model)
        toolbar_lay.addWidget(dl_btn)

        # Batch delete button
        self._batch_delete_btn = QPushButton("批量删除")
        self._batch_delete_btn.setCursor(Qt.PointingHandCursor)
        self._batch_delete_btn.setStyleSheet(self._batch_delete_style(active=False))
        self._batch_delete_btn.clicked.connect(self._on_batch_delete)
        toolbar_lay.addWidget(self._batch_delete_btn)

        # Back button (hidden until batch mode)
        self._batch_back_btn = QPushButton("← 返回")
        self._batch_back_btn.setCursor(Qt.PointingHandCursor)
        self._batch_back_btn.setStyleSheet(
            "QPushButton {"
            "background: rgba(255,255,255,0.06); color: rgba(255,255,255,0.7);"
            "border: 1px solid rgba(255,255,255,0.15); border-radius: 6px;"
            "padding: 4px 14px; font-size: 11px;"
            "}"
            "QPushButton:hover {"
            "color: white; border-color: rgba(255,255,255,0.35);"
            "background: rgba(255,255,255,0.1);"
            "}")
        self._batch_back_btn.clicked.connect(self._exit_batch_mode)
        self._batch_back_btn.hide()
        toolbar_lay.addWidget(self._batch_back_btn)

        root.addWidget(toolbar)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet(
            f"QScrollArea {{ background-color: {t.color_bg}; border: none; }}"
            f"QScrollBar:vertical {{ background: {t.color_bg}; width: 6px; }}"
            f"QScrollBar::handle:vertical {{ background: {t.color_border};"
            f" border-radius: 3px; min-height: 20px; }}"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }")

        self._grid_content = QWidget()
        self._grid_content.setStyleSheet(f"background-color: {t.color_bg};")
        self._grid_layout = QGridLayout(self._grid_content)
        self._grid_layout.setContentsMargins(20, 12, 20, 12)
        self._grid_layout.setSpacing(12)
        self._grid_layout.setAlignment(Qt.AlignTop | Qt.AlignLeft)

        scroll.setWidget(self._grid_content)
        root.addWidget(scroll, 1)

        self._populate_grid(models)

    def _populate_grid(self, models):
        # Clear all items
        while self._grid_layout.count():
            item = self._grid_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        self._selected_models.clear()

        if not models:
            empty = QLabel("没有匹配的模型")
            empty.setAlignment(Qt.AlignCenter)
            empty.setStyleSheet(
                f"color: {self._t.color_text_muted}; font-size: 14px;"
                " background: transparent; border: none; padding: 60px 0;")
            self._grid_layout.addWidget(empty, 0, 0)
            return

        cols = 3
        for i, (name, info) in enumerate(models):
            card = self._make_model_card(name, info)
            row = i // cols
            col = i % cols
            self._grid_layout.addWidget(card, row, col)

        # Add column stretches to prevent cards from stretching
        last_col = (len(models) - 1) % cols
        for col_idx in range(last_col + 1, cols):
            spacer = QWidget()
            spacer.setStyleSheet("background: transparent;")
            spacer.setFixedWidth(1)
            self._grid_layout.addWidget(spacer, 0, col_idx)
            self._grid_layout.setColumnStretch(col_idx, 1)

        # Set all card columns to NOT stretch
        for col_idx in range(cols):
            self._grid_layout.setColumnStretch(col_idx, 0)

    def _make_model_card(self, name, info):
        t = self._t
        engine = info.get("engine", "RVC").lower()
        vtype = info.get("type", "自定义")
        tags = info.get("tags", [])
        model_path = info.get("model", "")
        ec, ebg = ENGINE_COLORS.get(engine, ENGINE_COLORS["rvc"])
        eng_label = engine.upper()

        card = QGroupBox()
        card.setStyleSheet(
            f"QGroupBox {{"
            f"background-color: {t.color_surface};"
            f"border: 1px solid {t.color_border};"
            f"border-radius: 10px; padding: 16px;"
            f"font-weight: normal;"
            f"}}")
        card.setFixedWidth(360)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        name_row = QHBoxLayout()
        name_lbl = QLabel(name)
        name_lbl.setStyleSheet(
            "color: white; font-size: 15px; font-weight: bold;"
            " background: transparent; border: none;")
        name_lbl.setWordWrap(True)
        name_row.addWidget(name_lbl, 1)
        name_row.addStretch()

        type_badge = QLabel(vtype)
        type_badge.setStyleSheet(
            f"background: rgba(99,102,241,0.12); color: #6366f1;"
            f" border-radius: 4px; padding: 2px 8px; font-size: 10px;"
            f" border: none;")
        name_row.addWidget(type_badge)
        lay.addLayout(name_row)

        eng_row = QHBoxLayout()
        eng_tag = QLabel(eng_label)
        eng_tag.setStyleSheet(
            f"background: {ebg}; color: {ec};"
            f" border-radius: 4px; padding: 2px 8px; font-size: 11px;"
            f" font-weight: bold; border: none;")
        eng_row.addWidget(eng_tag)
        dot = QLabel()
        dot.setFixedSize(6, 6)
        dot.setStyleSheet(
            "background-color: #22c55e; border-radius: 3px; border: none;")
        eng_row.addWidget(dot)
        eng_row.addStretch()
        lay.addLayout(eng_row)

        if model_path:
            path_short = model_path.replace("\\", "/")
            if len(path_short) > 38:
                path_short = "..." + path_short[-35:]
            path_lbl = QLabel(path_short)
            path_lbl.setStyleSheet(
                f"color: {t.color_text_muted}; font-size: 10px;"
                " background: transparent; border: none;"
                f" font-family: {t.font_mono};")
            path_lbl.setToolTip(model_path)
            lay.addWidget(path_lbl)

        if tags:
            tag_row = QHBoxLayout()
            tag_row.setSpacing(4)
            for tag in tags:
                t_lbl = QLabel(tag)
                t_lbl.setStyleSheet(
                    "color: rgba(255,255,255,0.45); font-size: 10px;"
                    " background: rgba(255,255,255,0.06); border-radius: 4px;"
                    " padding: 1px 6px; border: none;")
                tag_row.addWidget(t_lbl)
            tag_row.addStretch()
            lay.addLayout(tag_row)

        act_row = QHBoxLayout()
        act_row.setSpacing(6)

        detail_btn = QPushButton("详情")
        detail_btn.setFixedHeight(26)
        detail_btn.setCursor(Qt.PointingHandCursor)
        detail_btn.setStyleSheet(
            "QPushButton {"
            "background: #6366f1; color: white; border: none;"
            "border-radius: 5px; font-size: 11px; padding: 0 14px;"
            "}"
            "QPushButton:hover { background: #5558e3; }")
        detail_btn.clicked.connect(lambda checked=False, n=name, i=info: self._on_detail(n, i))
        act_row.addWidget(detail_btn)

        delete_btn = QPushButton("删除")
        delete_btn.setFixedHeight(26)
        delete_btn.setCursor(Qt.PointingHandCursor)
        delete_btn.setStyleSheet(
            "QPushButton {"
            "background: transparent; color: rgba(255,255,255,0.4);"
            "border: 1px solid rgba(255,255,255,0.1); border-radius: 5px;"
            "font-size: 11px; padding: 0 14px;"
            "}"
            "QPushButton:hover { color: #ff5252; border-color: rgba(255,82,82,0.3); }")
        delete_btn.clicked.connect(lambda checked=False, n=name, i=info: self._on_delete(n, i))
        act_row.addWidget(delete_btn)

        rename_btn = QPushButton("重命名")
        rename_btn.setFixedHeight(26)
        rename_btn.setCursor(Qt.PointingHandCursor)
        rename_btn.setStyleSheet(delete_btn.styleSheet())
        rename_btn.clicked.connect(lambda checked=False, n=name, i=info: self._on_rename(n, i))
        act_row.addWidget(rename_btn)

        act_row.addStretch()

        # Batch mode checkbox (hidden normally)
        model_key = (name, info.get("engine", "rvc"))
        chk = QCheckBox()
        chk.setCursor(Qt.PointingHandCursor)
        chk.setStyleSheet(
            "QCheckBox { background: transparent; border: none; spacing: 0px; }"
            "QCheckBox::indicator {"
            "width: 18px; height: 18px;"
            "border: 2px solid rgba(255,255,255,0.2); border-radius: 4px;"
            "background: transparent;"
            "}"
            "QCheckBox::indicator:checked {"
            "background: #6366f1; border-color: #6366f1;"
            "}")
        chk.toggled.connect(lambda checked, n=name, i=info, c=card:
                           self._on_card_toggled(n, i, c, checked))
        chk.hide()
        act_row.addWidget(chk)
        lay.addLayout(act_row)

        # Store checkbox reference on the card
        card._model_key = model_key
        card._model_name = name
        card._model_info = info
        card._checkbox = chk

        return card

    def _stat_card(self, label, value, accent):
        t = self._t
        card = QWidget()
        card.setStyleSheet(
            f"background-color: {t.color_surface};"
            f"border: 1px solid {t.color_border};"
            f"border-radius: 8px;")
        card.setFixedSize(120, 44)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(12, 6, 12, 6)
        lay.setSpacing(2)
        val_lbl = QLabel(value)
        val_lbl.setStyleSheet(
            f"color: {accent}; font-size: 19px; font-weight: bold;"
            " background: transparent; border: none;")
        lay.addWidget(val_lbl)
        lbl = QLabel(label)
        lbl.setStyleSheet(
            f"color: {t.color_text_muted}; font-size: 9px;"
            " background: transparent; border: none;")
        lay.addWidget(lbl)
        return card

    def _combo_style(self, t):
        return (
            f"QComboBox {{"
            f"background-color: {t.color_surface}; color: {t.color_text};"
            f"border: 1px solid {t.color_border}; border-radius: 4px;"
            f"padding: 2px 8px; font-size: 11px;"
            f"}}"
            f"QComboBox:hover {{ border-color: {t.color_primary}; }}"
            f"QComboBox QAbstractItemView {{"
            f"background-color: {t.color_surface}; color: {t.color_text};"
            f"selection-background-color: {t.color_primary};"
            f"border: 1px solid {t.color_border};"
            f"}}"
        )

    def _batch_delete_style(self, active):
        if active:
            return (
                "QPushButton {"
                "background-color: #dc2626; color: white;"
                "border: none; border-radius: 6px;"
                "padding: 4px 14px; font-size: 11px; font-weight: bold;"
                "}"
                "QPushButton:hover { background-color: #b91c1c; }"
            )
        return (
            "QPushButton {"
            "background-color: #6366f1; color: white;"
            "border: none; border-radius: 6px;"
            "padding: 4px 14px; font-size: 11px; font-weight: bold;"
            "}"
            "QPushButton:hover { background-color: #5558e3; }"
        )

    # ── Batch mode ──

    def _enter_batch_mode(self):
        self._batch_mode = True
        self._selected_models.clear()
        self._batch_delete_btn.setText("批量删除")
        self._batch_delete_btn.setStyleSheet(
            "QPushButton {"
            "background: rgba(255,255,255,0.06); color: rgba(255,255,255,0.30);"
            "border: 1px solid rgba(255,255,255,0.10); border-radius: 6px;"
            "padding: 4px 14px; font-size: 11px;"
            "}")
        self._batch_back_btn.show()

        # Show checkboxes on all cards in the grid
        for i in range(self._grid_layout.count()):
            w = self._grid_layout.itemAt(i).widget()
            if w and hasattr(w, '_checkbox'):
                w._checkbox.setChecked(False)
                w._checkbox.show()
                self._set_card_highlight(w, False)

    def _exit_batch_mode(self):
        self._batch_mode = False
        self._selected_models.clear()
        self._batch_delete_btn.setText("批量删除")
        self._batch_delete_btn.setStyleSheet(self._batch_delete_style(active=False))
        self._batch_delete_btn.clicked.disconnect()
        self._batch_delete_btn.clicked.connect(self._on_batch_delete)
        self._batch_back_btn.hide()

        for i in range(self._grid_layout.count()):
            w = self._grid_layout.itemAt(i).widget()
            if w and hasattr(w, '_checkbox'):
                w._checkbox.setChecked(False)
                w._checkbox.hide()
                self._set_card_highlight(w, False)

    def _on_batch_delete(self):
        if not self._batch_mode:
            self._enter_batch_mode()
            return

        # In batch mode with selections
        if len(self._selected_models) < 1:
            return

        names_list = "\n".join(
            f"  • {n} ({e.upper()})"
            for n, e in self._selected_models
        )
        if frameless_confirm(
                self, "确认批量删除",
                f"确定要删除以下 {len(self._selected_models)} 个模型吗？\n\n{names_list}\n\n此操作不可撤销。"):
            deleted = 0
            skipped = 0
            for n, e in self._selected_models:
                if delete_voice(n):
                    deleted += 1
                else:
                    skipped += 1
            self._exit_batch_mode()
            self._refresh_grid()
            if skipped:
                frameless_warning(self, "部分跳过",
                    f"已删除 {deleted} 个模型，{skipped} 个内置音色无法删除。")

    def _on_card_toggled(self, name, info, card, checked):
        engine = info.get("engine", "rvc")
        key = (name, engine)
        if checked:
            self._selected_models.add(key)
        else:
            self._selected_models.discard(key)
        self._set_card_highlight(card, checked)
        self._update_batch_delete_state()

    def _set_card_highlight(self, card, on):
        t = self._t
        if on:
            card.setStyleSheet(
                f"QGroupBox {{"
                f"background-color: rgba(99,102,241,0.10);"
                f"border: 2px solid #6366f1;"
                f"border-radius: 10px; padding: 16px;"
                f"font-weight: normal;"
                f"}}")
        else:
            card.setStyleSheet(
                f"QGroupBox {{"
                f"background-color: {t.color_surface};"
                f"border: 1px solid {t.color_border};"
                f"border-radius: 10px; padding: 16px;"
                f"font-weight: normal;"
                f"}}")

    def _update_batch_delete_state(self):
        active = len(self._selected_models) > 0
        count = len(self._selected_models)
        self._batch_delete_btn.setText(
            f"批量删除 ({count})" if active else "批量删除")
        self._batch_delete_btn.setStyleSheet(self._batch_delete_style(active=active))

    # ── Actions ──

    def _on_add_model(self):
        dlg = _ImportDialog(self._t, self)
        if dlg.exec() == _ImportDialog.Accepted:
            data = dlg.result()
            register_voice(data["name"], data["path"], tags=data["tags"])
            self._refresh_grid()

    def _on_download_model(self):
        """Show dialog with common RVC/GSV model download sites."""
        dlg = _ModelDownloadDialog(self._t, self)
        dlg.exec()

    def _on_detail(self, name, info):
        dialog = _ModelDetailDialog(name, info, self._t, self)
        if dialog.exec() == _ModelDetailDialog.Accepted:
            new_tags = dialog.result_tags()
            update_voice_tags(name, new_tags)
            info["tags"] = new_tags
            self._refresh_grid()

    def _on_delete(self, name, info):
        engine_name = info.get("engine", "RVC").upper()
        if frameless_confirm(self, "确认删除",
                             f"确定要删除模型 \"{name}\" ({engine_name}) 吗？\n此操作不可撤销。"):
            if delete_voice(name):
                self._refresh_grid()
            else:
                frameless_warning(self, "无法删除", f"模型 \"{name}\" 是内置音色，不能删除。")

    def _on_rename(self, name, info):
        new_name, ok = frameless_input_text(
            self, "重命名模型", "请输入新名称:", text=name)
        if ok and new_name.strip() and new_name.strip() != name:
            if rename_voice(name, new_name.strip()):
                self._refresh_grid()
            else:
                frameless_warning(self, "无法重命名",
                    f"模型 \"{name}\" 是内置音色或新名称已存在。")

    def _on_filter_changed(self):
        engine_filter = self._filter_combo.currentText()
        search = self._search_input.text().strip().lower()

        all_models = self._all_models()
        filtered = []
        for name, info in all_models:
            engine = info.get("engine", "rvc").lower()
            # Filter check — compare against lowercase engine IDs
            if engine_filter == "RVC" and engine != "rvc":
                continue
            if engine_filter == "GPT-SoVITS" and engine not in ("gsv", "gpt-sovits"):
                continue
            if engine_filter == "TTS" and engine != "tts":
                continue
            if search and search not in name.lower():
                continue
            filtered.append((name, info))

        self._populate_grid(filtered)

    def _refresh_grid(self):
        self._selected_models.clear()
        self._on_filter_changed()
        if self._batch_mode:
            self._enter_batch_mode()
        self.model_changed.emit()

    def refresh_theme(self, tokens):
        self._t = tokens
