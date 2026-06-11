"""EngineStatusBanner — inline warning shown at page top when required engines are missing."""
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton
from PySide6.QtCore import Qt, Signal
from engines import EngineRegistry


class EngineStatusBanner(QFrame):
    """Horizontal banner listing engine statuses. Hidden when all required engines OK.

    Usage:
        banner = EngineStatusBanner(["rvc", "gsv"])
        page_layout.insertWidget(0, banner)
        banner.check()
    """

    setup_requested = Signal(str)  # engine_id

    def __init__(self, required_engines: list, parent=None):
        super().__init__(parent)
        self._required = required_engines
        self.setVisible(False)
        self.setStyleSheet("""
            EngineStatusBanner {
                background-color: #1a1a20;
                border: 1px solid #2a2a35;
                border-radius: 6px;
            }
        """)
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(12, 8, 12, 8)
        self._layout.setSpacing(8)

    def check(self):
        """Re-check engine statuses. Show banner if any required engine is unavailable."""
        # Clear previous
        while self._layout.count():
            item = self._layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        any_missing = False
        for eid in self._required:
            try:
                engine = EngineRegistry.get(eid)
                available, missing, _ = engine.check_dependencies()
            except KeyError:
                available = False
                missing = ["引擎未注册"]

            name = engine.display_name if not isinstance(engine, KeyError) else eid.upper()
            if not available:
                any_missing = True
                msg = f"⚠ {name} 不可用"
                tip = "\n".join(missing)

                dot = QLabel("●")
                dot.setStyleSheet("color: #4a4a55; background: transparent; font-size: 11px; border: none;")
                self._layout.addWidget(dot)

                lbl = QLabel(msg)
                lbl.setToolTip(tip)
                lbl.setStyleSheet(
                    "color: #f59e0b; background: transparent; border: none; font-size: 12px;"
                )
                self._layout.addWidget(lbl)

                btn = QPushButton("设置")
                btn.setFixedHeight(24)
                btn.setStyleSheet("""
                    QPushButton {
                        background: #2a2a3a; color: #60a5fa; border: 1px solid #3a3a4a;
                        border-radius: 4px; padding: 2px 10px; font-size: 11px;
                    }
                    QPushButton:hover {
                        background: #3a3a4a; border-color: #4a4a5a;
                    }
                """)
                btn.clicked.connect(lambda checked, eid=eid: self.setup_requested.emit(eid))
                self._layout.addWidget(btn)

        if any_missing:
            self._layout.addStretch()
            self.setVisible(True)
        else:
            self.setVisible(False)
