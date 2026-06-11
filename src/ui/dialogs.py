"""Frameless dialog system — all child windows inherit from FramelessDialog."""
from PySide6.QtWidgets import (
    QWidget, QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFileDialog, QMessageBox, QInputDialog,
)
from PySide6.QtCore import Qt, QPoint


class FramelessDialog(QDialog):
    """Base class for all child dialogs — frameless, draggable, with custom close.

    Usage: inherit from FramelessDialog instead of QDialog.
    Call _build_title_bar(title) at the top of your _build() method.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._drag_pos = QPoint()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground, False)

    def _build_title_bar(self, title_text):
        """Add a custom title bar with drag support and close button. Returns the bar widget."""
        bar = _DialogTitleBar(title_text, self)
        return bar

    def _start_drag(self, event):
        self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def _do_drag(self, event):
        if event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_pos)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
        super().mouseMoveEvent(event)


class _DialogTitleBar(QWidget):
    """Custom title bar for FramelessDialog — title text + close button."""

    def __init__(self, title, parent_dialog):
        super().__init__(parent_dialog)
        self._dialog = parent_dialog
        self.setFixedHeight(36)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 0, 6, 0)
        layout.setSpacing(0)

        lbl = QLabel(title)
        lbl.setStyleSheet(
            "color: #e8e5f8; font-size: 13px; font-weight: bold;"
            " background: transparent; border: none;")
        layout.addWidget(lbl)
        layout.addStretch()

        close_btn = QPushButton("✕")
        close_btn.setFixedSize(28, 22)
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.setStyleSheet(
            "QPushButton {"
            "color: #a09cc8; background: transparent; border: none;"
            "font-size: 12px; border-radius: 4px;"
            "}"
            "QPushButton:hover { color: white; background: #ef4444; }")
        close_btn.clicked.connect(parent_dialog.reject)
        layout.addWidget(close_btn)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._dialog._start_drag(event)
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        self._dialog._do_drag(event)
        super().mouseMoveEvent(event)


def frameless_file_open(parent, title, directory, filter_str):
    """Frameless QFileDialog.getOpenFileName replacement."""
    dlg = QFileDialog(parent, title, directory, filter_str)
    dlg.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
    dlg.setOption(QFileDialog.DontUseNativeDialog)
    dlg.setFileMode(QFileDialog.ExistingFile)
    dlg.setStyleSheet(_file_dialog_style())
    if dlg.exec() == QDialog.Accepted:
        files = dlg.selectedFiles()
        return (files[0] if files else "", dlg.selectedNameFilter())
    return ("", "")


def frameless_file_save(parent, title, directory, filter_str):
    """Frameless QFileDialog.getSaveFileName replacement."""
    dlg = QFileDialog(parent, title, directory, filter_str)
    dlg.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
    dlg.setOption(QFileDialog.DontUseNativeDialog)
    dlg.setAcceptMode(QFileDialog.AcceptSave)
    dlg.setStyleSheet(_file_dialog_style())
    if dlg.exec() == QDialog.Accepted:
        files = dlg.selectedFiles()
        return (files[0] if files else "", dlg.selectedNameFilter())
    return ("", "")


def frameless_dir_select(parent, title, directory):
    """Frameless QFileDialog.getExistingDirectory replacement."""
    dlg = QFileDialog(parent, title, directory)
    dlg.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
    dlg.setOption(QFileDialog.DontUseNativeDialog)
    dlg.setFileMode(QFileDialog.Directory)
    dlg.setStyleSheet(_file_dialog_style())
    if dlg.exec() == QDialog.Accepted:
        files = dlg.selectedFiles()
        return files[0] if files else ""
    return ""


def frameless_confirm(parent, title, message):
    """Frameless QMessageBox.question replacement. Returns True for Yes."""
    msg = QMessageBox(parent)
    msg.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
    msg.setWindowTitle(title)
    msg.setText(message)
    msg.setIcon(QMessageBox.Question)
    msg.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
    msg.setDefaultButton(QMessageBox.No)
    msg.setStyleSheet(_msgbox_style())
    return msg.exec() == QMessageBox.Yes


def frameless_warning(parent, title, message):
    """Frameless QMessageBox.warning replacement."""
    msg = QMessageBox(parent)
    msg.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
    msg.setWindowTitle(title)
    msg.setText(message)
    msg.setIcon(QMessageBox.Warning)
    msg.setStandardButtons(QMessageBox.Ok)
    msg.setStyleSheet(_msgbox_style())
    msg.exec()


def frameless_input_text(parent, title, label, text=""):
    """Frameless QInputDialog.getText replacement. Returns (text, ok)."""
    dlg = QInputDialog(parent)
    dlg.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
    dlg.setWindowTitle(title)
    dlg.setLabelText(label)
    dlg.setTextValue(text)
    dlg.setInputMode(QInputDialog.TextInput)
    dlg.setStyleSheet(_input_dialog_style())
    if dlg.exec() == QDialog.Accepted:
        return (dlg.textValue(), True)
    return ("", False)


def _file_dialog_style():
    return (
        "QFileDialog {"
        "background-color: #0d0d12; border: 1px solid #2a2850; border-radius: 8px;"
        "}"
        "QFileDialog QLabel { color: #e8e5f8; background: transparent; border: none; }"
        "QFileDialog QLineEdit {"
        "background-color: #16162a; color: #e8e5f8;"
        "border: 1px solid #2a2850; border-radius: 4px; padding: 4px 8px;"
        "}"
        "QFileDialog QPushButton {"
        "background-color: #6366f1; color: white; border: none;"
        "border-radius: 4px; padding: 4px 14px; font-weight: bold;"
        "}"
        "QFileDialog QPushButton:hover { background-color: #5558e3; }"
        "QFileDialog QTreeView, QFileDialog QListView {"
        "background-color: #16162a; color: #e8e5f8;"
        "border: 1px solid #2a2850; border-radius: 4px;"
        "}"
        "QFileDialog QTreeView::item:hover, QFileDialog QListView::item:hover {"
        "background-color: #1e1b4b;"
        "}"
        "QFileDialog QTreeView::item:selected, QFileDialog QListView::item:selected {"
        "background-color: #6366f1;"
        "}"
    )


def _msgbox_style():
    return (
        "QMessageBox {"
        "background-color: #0d0d12; border: 1px solid #2a2850; border-radius: 8px;"
        "}"
        "QMessageBox QLabel {"
        "color: #e8e5f8; background: transparent; border: none; font-size: 13px;"
        "}"
        "QMessageBox QPushButton {"
        "background-color: #6366f1; color: white; border: none;"
        "border-radius: 4px; padding: 6px 18px; font-weight: bold; min-width: 70px;"
        "}"
        "QMessageBox QPushButton:hover { background-color: #5558e3; }"
    )


def _input_dialog_style():
    return (
        "QInputDialog {"
        "background-color: #0d0d12; border: 1px solid #2a2850; border-radius: 8px;"
        "}"
        "QInputDialog QLabel {"
        "color: #e8e5f8; background: transparent; border: none; font-size: 13px;"
        "}"
        "QInputDialog QLineEdit {"
        "background-color: #16162a; color: #e8e5f8;"
        "border: 1px solid #2a2850; border-radius: 4px; padding: 6px 10px;"
        "}"
        "QInputDialog QPushButton {"
        "background-color: #6366f1; color: white; border: none;"
        "border-radius: 4px; padding: 6px 18px; font-weight: bold;"
        "}"
        "QInputDialog QPushButton:hover { background-color: #5558e3; }"
    )
