"""MOSS reference audio file browser — grouped by directory, tree-style."""
import os
import shutil
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTreeWidget, QTreeWidgetItem, QHeaderView, QScrollArea, QFrame,
    QFileDialog,
)
from PySide6.QtCore import Qt, Signal

# Dedicated directory for user-uploaded reference audio
_UPLOAD_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "output", "moss_refs",
)


def _scan_ref_dirs():
    """Scan only user-uploaded reference audio files."""
    groups = {}
    if not os.path.isdir(_UPLOAD_DIR):
        return groups
    for fname in sorted(os.listdir(_UPLOAD_DIR)):
        if fname.lower().endswith((".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aac", ".opus")):
            path = os.path.join(_UPLOAD_DIR, fname)
            groups[_UPLOAD_DIR] = groups.get(_UPLOAD_DIR, []) + [(fname, path)]
    return groups


class MossFileBrowser(QWidget):
    """File browser showing MOSS reference audio WAVs grouped by directory."""
    reference_selected = Signal(str, str)  # path, display_name
    play_requested = Signal(str)            # path

    def __init__(self, tokens, parent=None):
        super().__init__(parent)
        self._t = tokens
        self._ref_groups = {}
        self._item_paths = {}  # QTreeWidgetItem → file path
        self._build()
        self._refresh()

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
        title = QLabel("参考音频")
        title.setStyleSheet(
            f"color: {t.color_text}; font-size: 14px; font-weight: bold;"
            " background: transparent; border: none;")
        hdr_lay.addWidget(title)
        hdr_lay.addStretch()
        upload_btn = QPushButton("+")
        upload_btn.setFixedSize(24, 24)
        upload_btn.setCursor(Qt.PointingHandCursor)
        upload_btn.setToolTip("上传参考音频 (.wav)")
        upload_btn.setStyleSheet(
            "QPushButton {"
            "background-color: transparent; color: rgba(255,255,255,0.5);"
            "border: 1px solid rgba(255,255,255,0.15); border-radius: 8px;"
            "font-size: 14px; font-weight: bold; padding: 0;"
            "min-height: 24px; max-height: 24px;"
            "}"
            "QPushButton:hover {"
            "color: white; border-color: rgba(255,255,255,0.4);"
            "}")
        upload_btn.clicked.connect(self._upload)
        hdr_lay.addWidget(upload_btn)
        hdr_lay.addSpacing(4)
        self._refresh_btn = QPushButton("⟳")
        self._refresh_btn.setFixedSize(24, 24)
        self._refresh_btn.setCursor(Qt.PointingHandCursor)
        self._refresh_btn.setToolTip("刷新文件列表")
        self._refresh_btn.setStyleSheet(
            "QPushButton {"
            "background-color: transparent; color: rgba(255,255,255,0.5);"
            "border: 1px solid rgba(255,255,255,0.15); border-radius: 8px;"
            "font-size: 12px; padding: 0;"
            "min-height: 24px; max-height: 24px;"
            "}"
            "QPushButton:hover {"
            "color: white; border-color: rgba(255,255,255,0.4);"
            "}")
        self._refresh_btn.clicked.connect(self._refresh)
        hdr_lay.addWidget(self._refresh_btn)
        root.addWidget(hdr)
        hdr.setFixedHeight(50)

        self._tree = QTreeWidget()
        self._tree.setColumnCount(2)
        self._tree.setHeaderHidden(True)
        self._tree.setIndentation(16)
        self._tree.setRootIsDecorated(True)
        self._tree.setCursor(Qt.PointingHandCursor)
        self._tree.setStyleSheet(
            f"QTreeWidget {{"
            f"background-color: #0d0d12; color: {t.color_text};"
            f"border: none; font-size: 12px; outline: none;"
            f"}}"
            f"QTreeWidget::item {{"
            f"padding: 4px 8px; border: none;"
            f"}}"
            f"QTreeWidget::item:hover {{"
            f"background-color: rgba(255,255,255,0.05);"
            f"}}"
            f"QTreeWidget::item:selected {{"
            f"background-color: rgba(99,102,241,0.15);"
            f"color: white;"
            f"}}"
            f"QTreeWidget::branch {{"
            f"background-color: #0d0d12;"
            f"}}")
        self._tree.header().setStretchLastSection(False)
        self._tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self._tree.header().setSectionResizeMode(1, QHeaderView.Fixed)
        self._tree.header().resizeSection(1, 28)
        self._tree.itemClicked.connect(self._on_item_clicked)
        self._tree.itemDoubleClicked.connect(self._on_item_double_clicked)
        root.addWidget(self._tree, 1)

        ft = QWidget()
        ft.setStyleSheet(
            f"background-color: #0d0d12; border-top: 1px solid {t.color_border};")
        ft_lay = QHBoxLayout(ft)
        ft_lay.setContentsMargins(12, 4, 12, 4)
        self._count_label = QLabel("")
        self._count_label.setStyleSheet(
            "color: rgba(255,255,255,0.3); font-size: 11px;"
            " background: transparent; border: none;")
        self._count_label.setAlignment(Qt.AlignCenter)
        ft_lay.addWidget(self._count_label)
        root.addWidget(ft)

    def _upload(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "选择参考音频", "",
            "音频文件 (*.wav *.mp3 *.flac *.ogg *.m4a *.aac *.opus);;"
            "所有文件 (*.*)")
        if not paths:
            return
        os.makedirs(_UPLOAD_DIR, exist_ok=True)
        for src in paths:
            dst = os.path.join(_UPLOAD_DIR, os.path.basename(src))
            if not os.path.exists(dst):
                shutil.copy2(src, dst)
        self._refresh()

    def _delete_file(self, path):
        try:
            os.remove(path)
        except OSError:
            pass
        self._refresh()

    def _refresh(self):
        self._tree.clear()
        self._item_paths.clear()
        self._ref_groups = _scan_ref_dirs()

        total = 0
        for dir_path, files in sorted(self._ref_groups.items()):
            dir_item = QTreeWidgetItem(["我的上传"])
            dir_item.setFlags(dir_item.flags() & ~Qt.ItemIsSelectable)
            dir_item.setForeground(0, Qt.gray)
            font = dir_item.font(0)
            font.setBold(True)
            dir_item.setFont(0, font)
            self._tree.addTopLevelItem(dir_item)

            for name, path in sorted(files, key=lambda x: x[0]):
                file_item = QTreeWidgetItem([name, ""])
                file_item.setToolTip(0, path)
                self._item_paths[file_item] = path
                dir_item.addChild(file_item)
                # Red X delete button
                del_btn = QPushButton("×")
                del_btn.setFixedSize(20, 20)
                del_btn.setCursor(Qt.PointingHandCursor)
                del_btn.setToolTip("删除")
                del_btn.setStyleSheet(
                    "QPushButton {"
                    "color: rgba(255,255,255,0.35); background: transparent;"
                    "border: none; font-size: 14px; font-weight: bold;"
                    "padding: 0;"
                    "}"
                    "QPushButton:hover {"
                    "color: #ef4444; background: rgba(239,68,68,0.12);"
                    "border-radius: 4px;"
                    "}")
                del_btn.clicked.connect(lambda checked, p=path: self._delete_file(p))
                self._tree.setItemWidget(file_item, 1, del_btn)
                total += 1

            dir_item.setExpanded(True)

        self._count_label.setText(f"共 {total} 个参考音频")

    def _on_item_clicked(self, item, _col):
        path = self._item_paths.get(item)
        if path:
            self.reference_selected.emit(path, item.text(0))

    def _on_item_double_clicked(self, item, _col):
        path = self._item_paths.get(item)
        if path:
            self.play_requested.emit(path)

    def current_path(self):
        item = self._tree.currentItem()
        return self._item_paths.get(item, "")
