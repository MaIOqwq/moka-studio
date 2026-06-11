"""AI Assistant page — chat-driven voice synthesis with Agent orchestration."""
import os
import threading
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QSplitter, QScrollArea,
    QPushButton, QLabel, QFrame, QPlainTextEdit, QGroupBox, QLineEdit,
    QFileDialog,
)
from PySide6.QtCore import Qt, Signal, QTimer

from engines import EngineRegistry
from ..voice_card import _ImportDialog
from ..settings_dialog import has_api_key
from ..infobar import InfoBar
from langchain_core.messages import HumanMessage, AIMessage


class _ChatInput(QPlainTextEdit):
    """QPlainTextEdit that sends on Enter, inserts newline on Shift+Enter."""
    send_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Return or event.key() == Qt.Key_Enter:
            if event.modifiers() & Qt.ShiftModifier:
                super().keyPressEvent(event)
            else:
                self.send_requested.emit()
        else:
            super().keyPressEvent(event)


class _CirclePlayButton(QPushButton):
    """32x32 circular play button drawn with QPainter."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self._hover = False
        self.setFixedSize(32, 32)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("播放")
        self.setStyleSheet("background: transparent; border: none;")

    def enterEvent(self, ev): self._hover = True; self.update()
    def leaveEvent(self, ev): self._hover = False; self.update()

    def paintEvent(self, ev):
        from PySide6.QtGui import QPainter, QPen, QColor, QPainterPath
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h, cx, cy = self.width(), self.height(), self.width() // 2, self.height() // 2
        if self._hover:
            p.setBrush(QColor("#6366f1"))
            p.setPen(Qt.NoPen)
            p.drawEllipse(cx - 14, cy - 14, 28, 28)
            p.setBrush(QColor("white"))
        else:
            p.setBrush(Qt.NoBrush)
            pen = QPen(QColor("#6366f1"), 2)
            pen.setCapStyle(Qt.RoundCap)
            p.setPen(pen)
            p.drawEllipse(cx - 14, cy - 14, 28, 28)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#6366f1"))
        # Play triangle
        tri = QPainterPath()
        tri.moveTo(cx - 4, cy - 6)
        tri.lineTo(cx - 4, cy + 6)
        tri.lineTo(cx + 6, cy)
        tri.closeSubpath()
        p.drawPath(tri)
        p.end()


class _TrashButton(QPushButton):
    """28x28 trash button drawn with QPainter."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self._hover = False
        self.setFixedSize(28, 28)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("删除")
        self.setStyleSheet("background: transparent; border: none;")

    def enterEvent(self, ev): self._hover = True; self.update()
    def leaveEvent(self, ev): self._hover = False; self.update()

    def paintEvent(self, ev):
        from PySide6.QtGui import QPainter, QPen, QColor
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h, cx, cy = self.width(), self.height(), self.width() // 2, self.height() // 2
        color = QColor("#ef4444") if self._hover else QColor("#6b6880")
        if self._hover:
            p.setBrush(QColor(239, 68, 68, 30))
            p.setPen(Qt.NoPen)
            p.drawEllipse(cx - 11, cy - 11, 22, 22)
        pen = QPen(color, 1.5)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        s = 4
        # Can body
        p.drawLine(cx - s + 1, cy - 5, cx + s - 1, cy - 5)
        p.drawLine(cx - s + 1, cy - 5, cx - s + 1, cy + 5)
        p.drawLine(cx + s - 1, cy - 5, cx + s - 1, cy + 5)
        p.drawLine(cx - s + 1, cy + 5, cx + s - 1, cy + 5)
        # Can lid
        p.drawLine(cx - s - 1, cy - 5, cx + s + 1, cy - 5)
        # Handle
        p.drawLine(cx - 1, cy - 6, cx - 1, cy - 8)
        p.drawLine(cx + 1, cy - 6, cx + 1, cy - 8)
        p.drawLine(cx - 1, cy - 8, cx + 1, cy - 8)
        # Vertical lines inside can
        p.drawLine(cx - 2, cy - 3, cx - 2, cy + 3)
        p.drawLine(cx, cy - 3, cx, cy + 3)
        p.drawLine(cx + 2, cy - 3, cx + 2, cy + 3)
        p.end()


class _ExpandCategory(QWidget):
    """Collapsible voice category in AI sidebar."""
    expand_toggled = Signal(bool)

    def __init__(self, name, count, color, tokens, parent=None):
        super().__init__(parent)
        self._t = tokens
        self._expanded = False
        self._count = count
        self._build(name)

    def _build(self, name):
        t = self._t
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(36)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 0, 12, 0)
        layout.setSpacing(6)

        self._arrow = QLabel("▶")
        self._arrow.setFixedWidth(14)
        self._arrow.setStyleSheet(
            f"color: {t.color_text_muted}; background: transparent; border: none;"
            f" font-size: 8px;")
        layout.addWidget(self._arrow)

        title = QLabel(name)
        title.setStyleSheet(
            f"color: {t.color_text}; font-size: 12px; font-weight: bold;"
            " background: transparent; border: none;")
        layout.addWidget(title, 1)

        count_lbl = QLabel(str(self._count))
        count_lbl.setStyleSheet(
            f"color: {t.color_text}; font-size: 10px; font-weight: bold;"
            " background: transparent; border: none;")
        layout.addWidget(count_lbl)

    def mousePressEvent(self, event):
        self._expanded = not self._expanded
        self._arrow.setText("▼" if self._expanded else "▶")
        self.expand_toggled.emit(self._expanded)
        super().mousePressEvent(event)

    @property
    def expanded(self):
        return self._expanded


MAX_CHAT_MESSAGES = 50


class AIAssistant(QWidget):
    """AI-driven voice synthesis — natural language interface."""

    play_requested = Signal(str, int)  # audio file path, volume 0-100
    _agent_done_signal = Signal(str)
    _agent_error_signal = Signal(str)

    def __init__(self, tokens, parent=None):
        super().__init__(parent)
        self._t = tokens
        self._chat_history = []  # LangChain message history
        self._busy = False
        self._build_ui()
        self._agent_done_signal.connect(self._on_agent_done)
        self._agent_error_signal.connect(self._on_agent_error)

    def _build_ui(self):
        t = self._t
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        splitter = QSplitter(Qt.Horizontal)
        splitter.setHandleWidth(1)
        splitter.setStyleSheet(
            f"QSplitter::handle {{ background-color: {t.color_border}; }}")

        # ── Left: voice categories ──
        left = self._build_voice_sidebar(t)
        splitter.addWidget(left)

        # ── Center: chat + steps ──
        center = self._build_chat_workspace(t)
        splitter.addWidget(center)

        # ── Right: history ──
        right = self._build_history(t)
        splitter.addWidget(right)

        splitter.setSizes([t.sidebar_width, 740, t.history_width])
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setStretchFactor(2, 0)
        root.addWidget(splitter, 1)

    def _build_voice_sidebar(self, t):
        panel = QWidget()
        panel.setStyleSheet("background-color: #0d0d12;")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        hdr = QWidget()
        hdr.setStyleSheet(
            f"background-color: #0d0d12; border-bottom: 1px solid {t.color_border};")
        hdr_lay = QHBoxLayout(hdr)
        hdr_lay.setContentsMargins(12, 0, 12, 0)
        title = QLabel("音色库")
        title.setStyleSheet(
            "color: white; font-size: 13px; font-weight: bold;"
            " background: transparent; border: none;")
        hdr_lay.addWidget(title)
        hdr_lay.addStretch()
        add_btn = QPushButton("+")
        add_btn.setFixedSize(24, 24)
        add_btn.setCursor(Qt.PointingHandCursor)
        add_btn.setToolTip("导入模型")
        add_btn.setStyleSheet(
            "QPushButton {"
            "background: transparent; color: rgba(255,255,255,0.65);"
            "border: 1px solid rgba(255,255,255,0.25); border-radius: 8px;"
            "font-size: 13px; font-weight: bold; padding: 0;"
            "}"
            "QPushButton:hover {"
            "color: white; border-color: rgba(255,255,255,0.5);"
            "background: rgba(255,255,255,0.08);"
            "}")
        add_btn.clicked.connect(self._on_import)
        hdr_lay.addWidget(add_btn)
        hdr.setFixedHeight(44)
        layout.addWidget(hdr)

        # Search box
        self._voice_search = QLineEdit()
        self._voice_search.setPlaceholderText("搜索音色...")
        self._voice_search.setClearButtonEnabled(True)
        self._voice_search.setStyleSheet(
            f"QLineEdit {{"
            f"background-color: {t.color_bg}; color: {t.color_text};"
            f"border: 1px solid {t.color_border}; border-radius: 6px;"
            "padding: 5px 8px; font-size: 11px; margin: 8px 10px 4px 10px;"
            "}"
            f"QLineEdit:focus {{ border-color: {t.color_primary}; }}")
        self._voice_search.textChanged.connect(self._on_voice_search)
        layout.addWidget(self._voice_search)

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
        self._cat_layout = QVBoxLayout(inner)
        self._cat_layout.setContentsMargins(0, 4, 0, 4)
        self._cat_layout.setSpacing(2)

        # Build voice categories
        engines_data = [
            ("TTS (Edge-TTS)", EngineRegistry.get("tts").get_voices(), "#60a5fa"),
            ("RVC (音色转换)", EngineRegistry.get("rvc").get_voices(), "#a78bfa"),
            ("GSV (GPT-SoVITS)", EngineRegistry.get("gsv").get_voices(), "#34d399"),
        ]
        self._cat_widgets = []
        self._voice_rows = []  # (widget, voice_name, category_index)
        for name, voices, color in engines_data:
            cat = _ExpandCategory(name, len(voices), color, t)
            self._cat_layout.addWidget(cat)

            # Voice list — hidden until expanded
            voice_list = QWidget()
            voice_list.setStyleSheet("background: transparent;")
            vl = QVBoxLayout(voice_list)
            vl.setContentsMargins(12, 2, 12, 6)
            vl.setSpacing(3)
            for vname, vinfo in voices.items():
                row = QLabel(f"  {vname}")
                row.setStyleSheet(
                    "color: rgba(255,255,255,0.4); font-size: 11px;"
                    " background: transparent; border: none; padding: 2px 0;")
                vl.addWidget(row)
                self._voice_rows.append((row, vname, len(self._cat_widgets)))
            voice_list.setVisible(False)
            self._cat_layout.addWidget(voice_list)

            cat.expand_toggled.connect(voice_list.setVisible)
            self._cat_widgets.append((cat, voice_list))

        self._cat_layout.addStretch()
        scroll.setWidget(inner)
        layout.addWidget(scroll, 1)
        return panel

    def _build_chat_workspace(self, t):
        ws = QWidget()
        ws.setStyleSheet(f"background-color: {t.color_bg};")
        wl = QVBoxLayout(ws)
        wl.setContentsMargins(0, 0, 0, 0)
        wl.setSpacing(0)

        # ── Chat header ──
        hdr = QWidget()
        hdr.setStyleSheet(
            f"background-color: {t.color_bg}; border-bottom: 1px solid {t.color_border};")
        hdr_lay = QHBoxLayout(hdr)
        hdr_lay.setContentsMargins(20, 8, 20, 8)
        title = QLabel("AI 智能助手")
        title.setStyleSheet(
            "color: white; font-size: 14px; font-weight: bold;"
            " background: transparent; border: none;")
        hdr_lay.addWidget(title)
        hdr_lay.addStretch()
        reset_btn = QPushButton("重置")
        reset_btn.setCursor(Qt.PointingHandCursor)
        reset_btn.setToolTip("清空对话历史")
        reset_btn.setStyleSheet(
            "QPushButton {"
            "background: transparent; color: rgba(255,255,255,0.45);"
            "border: 1px solid rgba(255,255,255,0.12); border-radius: 6px;"
            "padding: 3px 10px; font-size: 11px;"
            "}"
            "QPushButton:hover {"
            "color: #fca5a5; border-color: rgba(239,68,68,0.3);"
            "background: rgba(239,68,68,0.08);"
            "}")
        reset_btn.clicked.connect(self._reset_chat)
        hdr_lay.addWidget(reset_btn)
        hdr.setFixedHeight(44)
        wl.addWidget(hdr)

        # API not configured banner
        self._api_banner = QWidget()
        self._api_banner.setStyleSheet(
            "background: rgba(239,68,68,0.08);"
            "border-bottom: 1px solid rgba(239,68,68,0.2);")
        bl = QHBoxLayout(self._api_banner)
        bl.setContentsMargins(20, 8, 20, 8)
        bl.setSpacing(10)
        bw = QLabel("⚙ 未配置 API Key，AI 智能合成不可用")
        bw.setStyleSheet(
            "color: #fca5a5; font-size: 12px; background: transparent; border: none;")
        bl.addWidget(bw, 1)
        open_btn = QPushButton("打开设置")
        open_btn.setCursor(Qt.PointingHandCursor)
        open_btn.setStyleSheet(
            "QPushButton { background: rgba(239,68,68,0.2); color: #fca5a5;"
            "border: 1px solid rgba(239,68,68,0.3); border-radius: 4px;"
            "padding: 4px 12px; font-size: 11px; }"
            "QPushButton:hover { background: rgba(239,68,68,0.3); color: #fecaca; }")
        open_btn.clicked.connect(self._open_settings_from_banner)
        bl.addWidget(open_btn)
        self._api_banner.hide()
        wl.addWidget(self._api_banner)

        # ── Chat message area ──
        self._chat_scroll = QScrollArea()
        self._chat_scroll.setWidgetResizable(True)
        self._chat_scroll.setFrameShape(QFrame.NoFrame)
        self._chat_scroll.setStyleSheet(
            f"QScrollArea {{ background-color: {t.color_bg}; border: none; }}"
            f"QScrollBar:vertical {{ background: {t.color_bg}; width: 6px; }}"
            f"QScrollBar::handle:vertical {{ background: {t.color_border};"
            f" border-radius: 3px; min-height: 20px; }}"
            f"QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}")

        self._chat_inner = QWidget()
        self._chat_inner.setStyleSheet(f"background-color: {t.color_bg};")
        self._chat_layout = QVBoxLayout(self._chat_inner)
        self._chat_layout.setContentsMargins(20, 12, 20, 12)
        self._chat_layout.setSpacing(12)
        self._chat_layout.addStretch()
        self._chat_scroll.setWidget(self._chat_inner)
        wl.addWidget(self._chat_scroll, 1)

        # ── Chat input ──
        input_row = QWidget()
        input_row.setStyleSheet(
            f"background-color: {t.color_bg}; border-top: 1px solid {t.color_border};")
        input_lay = QHBoxLayout(input_row)
        input_lay.setContentsMargins(20, 10, 20, 10)
        input_lay.setSpacing(10)

        self._chat_input = _ChatInput()
        self._chat_input.setPlaceholderText("输入自然语言指令，例如：用活泼少女声音读'早上好'...")
        self._chat_input.setMaximumHeight(60)
        self._chat_input.setStyleSheet(
            f"background-color: {t.color_surface};"
            f" color: {t.color_text}; border: 1px solid {t.color_border};"
            f" border-radius: 8px; padding: 8px; font-size: 12px;")
        self._chat_input.send_requested.connect(self._on_send)
        input_lay.addWidget(self._chat_input, 1)

        # Upload reference audio button (for MOSS zero-shot)
        upload_btn = QPushButton("上传音频")
        upload_btn.setCursor(Qt.PointingHandCursor)
        upload_btn.setToolTip("上传参考音频用于 MOSS 零样本复刻 (.wav, 3-15秒)")
        upload_btn.setStyleSheet(
            "QPushButton {"
            "background-color: transparent; color: rgba(255,255,255,0.55);"
            "border: 1px solid rgba(255,255,255,0.18); border-radius: 8px;"
            "font-size: 11px; padding: 5px 10px;"
            "}"
            "QPushButton:hover {"
            "color: white; border-color: rgba(255,255,255,0.4);"
            "background-color: rgba(255,255,255,0.04);"
            "}")
        upload_btn.clicked.connect(self._on_upload_ref)
        input_lay.addWidget(upload_btn)

        send_btn = QPushButton("发送")
        send_btn.setFixedSize(64, 36)
        send_btn.setCursor(Qt.PointingHandCursor)
        send_btn.setStyleSheet(
            "QPushButton {"
            "background-color: #6366f1; color: white; border: none;"
            "border-radius: 8px; font-size: 12px; font-weight: bold;"
            "}"
            "QPushButton:hover { background-color: #5558e3; }")
        send_btn.clicked.connect(self._on_send)
        input_lay.addWidget(send_btn)
        wl.addWidget(input_row)

        return ws

    def _build_history(self, t):
        panel = QWidget()
        panel.setStyleSheet("background-color: #0d0d12;")
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        hdr = QWidget()
        hdr.setStyleSheet(
            f"background-color: #0d0d12; border-bottom: 1px solid {t.color_border};")
        hdr_lay = QHBoxLayout(hdr)
        hdr_lay.setContentsMargins(12, 0, 12, 0)
        lbl = QLabel("HISTORY")
        lbl.setStyleSheet(
            "color: white; font-size: 13px; font-weight: bold;"
            " background: transparent; border: none;")
        hdr_lay.addWidget(lbl)
        hdr_lay.addStretch()
        refresh_btn = QPushButton("↻")
        refresh_btn.setFixedSize(24, 24)
        refresh_btn.setCursor(Qt.PointingHandCursor)
        refresh_btn.setToolTip("刷新列表")
        refresh_btn.setStyleSheet(
            "QPushButton {"
            "background: transparent; color: rgba(255,255,255,0.55);"
            "border: none; border-radius: 6px; font-size: 14px;"
            "}"
            "QPushButton:hover { color: white; background: rgba(255,255,255,0.08); }")
        refresh_btn.clicked.connect(self._refresh_history)
        hdr_lay.addWidget(refresh_btn)
        hdr.setFixedHeight(44)
        lay.addWidget(hdr)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet(
            "QScrollArea { background-color: #0d0d12; border: none; }"
            f"QScrollBar:vertical {{ background: #0d0d12; width: 6px; }}"
            f"QScrollBar::handle:vertical {{ background: {t.color_border};"
            f" border-radius: 3px; min-height: 20px; }}"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }")

        hist_inner = QWidget()
        hist_inner.setStyleSheet("background-color: #0d0d12;")
        self._history_layout = QVBoxLayout(hist_inner)
        self._history_layout.setContentsMargins(8, 6, 8, 6)
        self._history_layout.setSpacing(8)
        self._history_layout.addStretch()
        scroll.setWidget(hist_inner)
        lay.addWidget(scroll, 1)
        return panel

    def _on_voice_search(self, text):
        query = text.strip().lower()
        cat_has_match = [False] * len(self._cat_widgets)
        for row, vname, cat_idx in self._voice_rows:
            match = query == "" or query in vname.lower()
            row.setVisible(match)
            if match:
                cat_has_match[cat_idx] = True
        # Auto-expand categories with matches, collapse others when searching
        for i, (cat, voice_list) in enumerate(self._cat_widgets):
            if query:
                should_expand = cat_has_match[i]
                cat._arrow.setText("▼" if should_expand else "▶")
                cat._expanded = should_expand
                voice_list.setVisible(should_expand)
            else:
                cat._arrow.setText("▶")
                cat._expanded = False
                voice_list.setVisible(False)

    def _on_import(self):
        dlg = _ImportDialog(self._t, self)
        if dlg.exec() == QDialog.Accepted:
            dlg.result()  # TODO: wire to model import pipeline

    def _open_settings_from_banner(self):
        from ..settings_dialog import SettingsDialog
        dlg = SettingsDialog(self)
        dlg.exec()
        self._update_api_banner()

    def _on_upload_ref(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "选择参考音频", "",
            "音频文件 (*.wav *.mp3 *.flac *.ogg *.m4a *.aac *.opus);;"
            "所有文件 (*.*)")
        if not path:
            return
        import shutil
        moss_refs_dir = os.path.join(
            os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
            "output", "moss_refs",
        )
        os.makedirs(moss_refs_dir, exist_ok=True)
        dst = os.path.join(moss_refs_dir, os.path.basename(path))
        if not os.path.exists(dst):
            shutil.copy2(path, dst)
        # Insert the file path into the input so user can add context before sending
        name = os.path.splitext(os.path.basename(path))[0]
        current = self._chat_input.toPlainText().strip()
        insert = f"参考音频: {dst}"
        if current:
            insert = current + "\n" + insert
        self._chat_input.setPlainText(insert)
        self._chat_input.setFocus()
        InfoBar.success(f"已选择参考音频: {name}", duration=3000)

    def _update_api_banner(self):
        if has_api_key():
            self._api_banner.hide()
        else:
            self._api_banner.show()

    def _reset_chat(self):
        """Clear chat history and all message bubbles."""
        self._chat_history.clear()
        # Remove all message widgets (keep the trailing stretch)
        cnt = self._chat_layout.count()
        while cnt > 1:
            item = self._chat_layout.itemAt(0)
            if item and item.widget():
                item.widget().deleteLater()
            cnt -= 1
        self._chat_input.clear()
        self._chat_input.setFocus()
        InfoBar.success("对话已重置", duration=2000)

    def showEvent(self, event):
        super().showEvent(event)
        self._update_api_banner()
        self._refresh_history()

    def _on_send(self):
        if not has_api_key():
            InfoBar.warning("请先在设置中配置 API Key，才能使用 AI 智能合成", duration=5000)
            self._api_banner.show()
            self._open_settings_from_banner()
            return

        text = self._chat_input.toPlainText().strip()
        if not text or self._busy:
            return
        self._busy = True
        self._add_message("user", text)
        self._chat_input.clear()
        self._chat_history.append(HumanMessage(content=text))

        self._add_message("agent", "正在分析...")

        threading.Thread(target=self._run_agent_thread, args=(text,), daemon=True).start()

    def _run_agent_thread(self, user_input):
        from agent.graph import run_agent  # lazy import — LangGraph is heavy
        try:
            result = run_agent(user_input, chat_history=self._chat_history[:-1])
            final_text = result.get("result", "")

            if final_text:
                self._chat_history.append(AIMessage(content=final_text))

            # Update UI from main thread via signal
            self._agent_done_signal.emit(final_text)
        except Exception as e:
            self._agent_error_signal.emit(str(e))

    def _on_agent_done(self, text):
        self._busy = False
        self._remove_last_agent_message()
        self._add_message("agent", text)
        self._refresh_history()

    def _on_agent_error(self, error):
        self._busy = False
        self._remove_last_agent_message()
        self._add_message("agent", f"抱歉，处理出错: {error}")

    def _remove_last_agent_message(self):
        cnt = self._chat_layout.count()
        if cnt >= 2:
            idx = cnt - 2  # last item is stretch, one before is the agent placeholder
            item = self._chat_layout.itemAt(idx)
            if item and item.widget():
                item.widget().deleteLater()

    def _add_message(self, role, text):
        t = self._t
        is_user = (role == "user")
        align = Qt.AlignRight if is_user else Qt.AlignLeft
        bg = "#6366f1" if is_user else t.color_surface
        fg = "white" if is_user else t.color_text
        radius = "10px 10px 4px 10px" if is_user else "10px 10px 10px 4px"

        # Trim chat history to prevent unbounded memory growth
        max_history = MAX_CHAT_MESSAGES * 2
        while len(self._chat_history) > max_history:
            self._chat_history.pop(0)

        bubble = QLabel(text)
        bubble.setWordWrap(True)
        bubble.setMaximumWidth(500)
        bubble.setStyleSheet(
            f"background-color: {bg}; color: {fg};"
            f" border-radius: {radius}; padding: 10px 14px;"
            f" font-size: 12px; border: none;")

        wrapper = QHBoxLayout()
        wrapper.setContentsMargins(0, 0, 0, 0)
        if is_user:
            wrapper.addStretch()
            wrapper.addWidget(bubble)
        else:
            wrapper.addWidget(bubble)
            wrapper.addStretch()

        w = QWidget()
        w.setStyleSheet("background: transparent;")
        w.setLayout(wrapper)

        cnt = self._chat_layout.count()
        self._chat_layout.insertWidget(max(0, cnt - 1), w)

        # Cap visible messages to MAX_CHAT_MESSAGES
        msg_count = self._chat_layout.count() - 1  # exclude trailing stretch
        while msg_count > MAX_CHAT_MESSAGES:
            oldest = self._chat_layout.itemAt(0)
            if oldest and oldest.widget():
                oldest.widget().deleteLater()
            msg_count -= 1

    _SRC_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    AGENT_OUTPUT_DIR = os.path.join(os.path.dirname(_SRC_DIR), "output", "agent")

    def _create_audio_card(self, audio_path, mtime):
        t = self._t
        from PySide6.QtWidgets import QSlider

        name = os.path.basename(audio_path)
        stem = os.path.splitext(name)[0]
        parts = stem.rsplit("_", 1)
        main = parts[0] if len(parts) == 2 else stem
        date_str = parts[1] if len(parts) == 2 else ""
        model_parts = main.split("_", 1)
        model = model_parts[0] if model_parts else ""
        text_snippet = model_parts[1] if len(model_parts) > 1 else ""

        card = QFrame()
        card.setStyleSheet(
            f"QFrame {{"
            f"background-color: #12121a;"
            f"border: 1px solid {t.color_border};"
            f"border-radius: 10px;"
            f"}}")
        card_lay = QVBoxLayout(card)
        card_lay.setContentsMargins(10, 8, 10, 8)
        card_lay.setSpacing(4)

        # ── Row 1: model name + date ──
        tag_row = QHBoxLayout()
        tag_row.setSpacing(6)
        model_lbl = QLabel(model)
        model_lbl.setStyleSheet(
            "color: #818cf8; font-size: 10px; font-weight: bold;"
            "background-color: rgba(99,102,241,0.15); border-radius: 4px;"
            "padding: 1px 6px; border: none;")
        tag_row.addWidget(model_lbl)
        tag_row.addStretch()
        if date_str:
            date_lbl = QLabel(date_str)
            date_lbl.setStyleSheet(
                "color: #7875a0; font-size: 9px;"
                "background-color: transparent; border: none;")
            tag_row.addWidget(date_lbl)
        card_lay.addLayout(tag_row)

        # ── Row 2: text snippet ──
        display_text = text_snippet.replace("_", " ") if text_snippet else stem
        text_lbl = QLabel(display_text)
        text_lbl.setWordWrap(True)
        text_lbl.setStyleSheet(
            "color: #e8e5f8; font-size: 11px; font-weight: bold;"
            "background-color: transparent; border: none;")
        text_lbl.setToolTip(audio_path)
        card_lay.addWidget(text_lbl)

        # ── Row 3: play + volume + delete ──
        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)

        play_btn = _CirclePlayButton()

        vol_slider = QSlider(Qt.Horizontal)
        vol_slider.setRange(0, 100)
        vol_slider.setValue(80)
        vol_slider.setFixedHeight(16)
        vol_slider.setCursor(Qt.PointingHandCursor)
        vol_slider.setStyleSheet(
            f"QSlider::groove:horizontal {{"
            f"background: {t.color_border}; height: 3px; border-radius: 1px;"
            f"}}"
            f"QSlider::handle:horizontal {{"
            f"background: #6366f1; width: 10px; height: 10px;"
            f"margin: -4px 0; border-radius: 5px;"
            f"}}"
            f"QSlider::sub-page:horizontal {{"
            f"background: #6366f1; height: 3px; border-radius: 1px;"
            f"}}")

        del_btn = _TrashButton()

        btn_row.addWidget(play_btn)
        btn_row.addWidget(vol_slider, 1)
        btn_row.addWidget(del_btn)
        card_lay.addLayout(btn_row)

        play_btn.clicked.connect(
            lambda checked, p=audio_path, s=vol_slider: self.play_requested.emit(p, s.value()))
        del_btn.clicked.connect(
            lambda checked, p=audio_path: self._delete_audio(p))
        return card

    def _refresh_history(self):
        """Clear and repopulate the history panel from the agent output folder."""
        while self._history_layout.count() > 1:
            item = self._history_layout.takeAt(0)
            if item and item.widget():
                item.widget().deleteLater()

        out_dir = self.AGENT_OUTPUT_DIR
        if not os.path.isdir(out_dir):
            return

        # Collect .wav files sorted by mtime newest first
        files = []
        for fname in os.listdir(out_dir):
            if fname.lower().endswith(".wav"):
                fpath = os.path.join(out_dir, fname)
                try:
                    mtime = os.path.getmtime(fpath)
                    files.append((fpath, mtime))
                except OSError:
                    pass
        files.sort(key=lambda x: x[1], reverse=True)

        # Insert cards before the trailing stretch
        for fpath, mtime in files:
            card = self._create_audio_card(fpath, mtime)
            self._history_layout.insertWidget(self._history_layout.count() - 1, card)

    def _delete_audio(self, path):
        """Delete an audio file and remove its card from history."""
        try:
            os.remove(path)
        except OSError:
            pass
        self._refresh_history()

    def refresh_theme(self, tokens):
        self._t = tokens
