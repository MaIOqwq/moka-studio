"""InfoBar — bottom-right toast notifications with slide-in animation."""
from PySide6.QtWidgets import QWidget, QLabel, QHBoxLayout, QGraphicsOpacityEffect
from PySide6.QtCore import Qt, QTimer, QPropertyAnimation, QPoint, QEasingCurve

ICONS = {"success": "✓", "warning": "⚠", "error": "✕", "info": "ℹ"}
COLORS = {"success": "#22c55e", "warning": "#f59e0b", "error": "#ef4444", "info": "#6366f1"}
TOAST_W = 320
TOAST_H = 44
GAP = 8
MARGIN = 16
MAX_VISIBLE = 5


class _Toast(QWidget):
    """Single notification bar — independent top-level window, slides in from right."""

    def __init__(self, message, kind, parent):
        super().__init__(None)
        self._parent = parent
        self._kind = kind
        self.setFixedSize(TOAST_W, TOAST_H)
        self.setWindowFlags(Qt.ToolTip | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TranslucentBackground, False)
        self.setStyleSheet(
            f"background-color: #16162a;"
            f"border: 1px solid {COLORS[kind]}; border-left: 3px solid {COLORS[kind]};"
            f"border-radius: 6px;")
        self._build(message)
        self.hide()

    def _build(self, message):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 0, 12, 0)
        layout.setSpacing(8)

        icon = QLabel(ICONS[self._kind])
        icon.setFixedWidth(18)
        icon.setStyleSheet(
            f"color: {COLORS[self._kind]}; background: transparent; border: none;"
            f"font-size: 13px; font-weight: bold;")
        layout.addWidget(icon)

        msg = QLabel(message)
        msg.setWordWrap(True)
        msg.setStyleSheet(
            "color: #e8e5f8; background: transparent; border: none; font-size: 12px;")
        layout.addWidget(msg, 1)

    def _screen_x(self):
        return self._parent.mapToGlobal(QPoint(0, 0)).x()

    def _screen_y(self, y):
        return self._parent.mapToGlobal(QPoint(0, y)).y()

    def show_at(self, y):
        """Slide in from right edge."""
        parent_w = self._parent.width()
        screen_x = self._screen_x()
        screen_y = self._screen_y(y)
        self.move(self._screen_x() + parent_w + TOAST_W, screen_y)
        self.show()

        target_x = screen_x + parent_w - TOAST_W - MARGIN
        anim = QPropertyAnimation(self, b"pos")
        anim.setDuration(300)
        anim.setStartValue(QPoint(screen_x + parent_w + TOAST_W, screen_y))
        anim.setEndValue(QPoint(target_x, screen_y))
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.start()

    def dismiss(self):
        effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(effect)
        anim = QPropertyAnimation(effect, b"opacity")
        anim.setDuration(200)
        anim.setStartValue(1.0)
        anim.setEndValue(0.0)
        anim.setEasingCurve(QEasingCurve.InCubic)
        anim.finished.connect(self.deleteLater)
        anim.start()


class InfoBar:
    """Singleton toast notification manager. Attach to a parent widget once."""

    _instance = None

    def __init__(self, parent):
        self._parent = parent
        self._toasts = []
        InfoBar._instance = self

    @classmethod
    def get(cls):
        return cls._instance

    def _toast_screen_x(self):
        return self._parent.mapToGlobal(QPoint(0, 0)).x()

    def _toast_screen_y(self, y):
        return self._parent.mapToGlobal(QPoint(0, y)).y()

    def _layout_toasts(self):
        """Reposition all visible toasts from bottom up."""
        parent_w = self._parent.width()
        base_y = self._parent.height() - MARGIN
        screen_x = self._toast_screen_x()
        for toast in self._toasts:
            base_y -= TOAST_H + GAP
            toast.move(screen_x + parent_w - TOAST_W - MARGIN,
                       self._toast_screen_y(base_y))

    def _push(self, message, kind, duration=3000):
        toast = _Toast(message, kind, self._parent)
        self._toasts.append(toast)

        while len(self._toasts) > MAX_VISIBLE:
            old = self._toasts.pop(0)
            old.dismiss()

        self._layout_toasts()
        base_y = self._parent.height() - MARGIN
        y = base_y - len(self._toasts) * (TOAST_H + GAP)
        toast.show_at(y)

        if duration > 0:
            QTimer.singleShot(duration, self._make_dismiss(toast))

    def _make_dismiss(self, toast):
        def _dismiss():
            toast.dismiss()
            if toast in self._toasts:
                self._toasts.remove(toast)
            QTimer.singleShot(250, self._layout_toasts)
        return _dismiss

    @classmethod
    def success(cls, message, duration=3000):
        inst = cls._instance
        if inst:
            inst._push(message, "success", duration)

    @classmethod
    def warning(cls, message, duration=3000):
        inst = cls._instance
        if inst:
            inst._push(message, "warning", duration)

    @classmethod
    def error(cls, message, duration=4000):
        inst = cls._instance
        if inst:
            inst._push(message, "error", duration)

    @classmethod
    def info(cls, message, duration=2500):
        inst = cls._instance
        if inst:
            inst._push(message, "info", duration)
