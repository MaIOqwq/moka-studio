"""Design System page — documents design tokens, colors, and components."""
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QScrollArea, QFrame, QPushButton,
)
from PySide6.QtCore import Qt


class DesignSystem(QWidget):
    """Design documentation page showing tokens, colors, typography."""

    def __init__(self, tokens, parent=None):
        super().__init__(parent)
        self._t = tokens
        self._build()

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
        title = QLabel("设计系统")
        title.setStyleSheet(
            "color: white; font-size: 16px; font-weight: bold;"
            " background: transparent; border: none;")
        hdr_lay.addWidget(title)
        sub = QLabel("Moka Studio 视觉设计规范与组件库")
        sub.setStyleSheet(
            f"color: {t.color_text_muted}; font-size: 11px;"
            " background: transparent; border: none;")
        hdr_lay.addWidget(sub)
        hdr_lay.addStretch()
        hdr.setFixedHeight(56)
        root.addWidget(hdr)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet(
            f"QScrollArea {{ background-color: {t.color_bg}; border: none; }}"
            f"QScrollBar:vertical {{ background: {t.color_bg}; width: 6px; }}"
            f"QScrollBar::handle:vertical {{ background: {t.color_border};"
            f" border-radius: 3px; min-height: 20px; }}"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }")

        content = QWidget()
        content.setStyleSheet(f"background-color: {t.color_bg};")
        cl = QVBoxLayout(content)
        cl.setContentsMargins(40, 24, 40, 24)
        cl.setSpacing(20)

        cl.addWidget(self._section_title("配色系统"))
        cl.addWidget(self._desc(
            "暗色主题为主，专业音频工具定位。"
            f"主背景 {t.color_bg}，次级背景 {t.color_surface}，品牌色 {t.color_primary}。"))

        swatches = QHBoxLayout()
        swatches.setSpacing(10)
        for name, color in [
            ("主背景\n#0a0a0f", "#0a0a0f"),
            ("次级背景\n#0d0d12", "#0d0d12"),
            ("品牌色\n#6366f1", "#6366f1"),
            ("主文字\n#e8e5f8", "#e8e5f8"),
            ("辅助文字\n#7875a0", "#7875a0"),
            ("边框\n#2a2850", "#2a2850"),
        ]:
            swatch = QLabel(name)
            swatch.setFixedSize(100, 64)
            swatch.setAlignment(Qt.AlignBottom | Qt.AlignHCenter)
            text_color = "#ffffff" if color not in ("#e8e5f8",) else "#0a0a0f"
            swatch.setStyleSheet(
                f"background-color: {color}; color: {text_color};"
                f"border-radius: 8px; font-size: 10px; padding: 8px;"
                f"border: 1px solid {t.color_border};")
            swatches.addWidget(swatch)
        swatches.addStretch()
        cl.addLayout(swatches)

        sem_row = QHBoxLayout()
        sem_row.setSpacing(10)
        for name, color in [
            ("成功 #22c55e", "#22c55e"),
            ("错误 #e81123", "#e81123"),
            ("警告 #ff8c00", "#ff8c00"),
            ("信息 #4da3f5", "#4da3f5"),
        ]:
            swatch = QLabel(name)
            swatch.setFixedSize(90, 40)
            swatch.setAlignment(Qt.AlignCenter)
            swatch.setStyleSheet(
                f"background-color: {color}; color: white;"
                f"border-radius: 6px; font-size: 10px;"
                f"border: 1px solid {t.color_border};")
            sem_row.addWidget(swatch)
        sem_row.addStretch()
        cl.addLayout(sem_row)

        cl.addWidget(self._section_title("字体系统"))
        cl.addWidget(self._desc(
            f"字体：{t.font_family}（等宽：{t.font_mono}），7 级字体体系。"))

        for size, label in [
            (34, "Display · 页面大标题"),
            (22, "Title · 区块标题"),
            (18, "XL · 卡片标题"),
            (14, "L · 正文 / 组件主字号"),
            (12, "M · 辅助信息"),
            (11, "SM · 标签 / 备注"),
            (10, "XS · 最小字号"),
        ]:
            row = QHBoxLayout()
            tl = QLabel(label)
            tl.setStyleSheet(
                f"color: {t.color_text}; font-size: {size}px;"
                " background: transparent; border: none;")
            row.addWidget(tl)
            row.addStretch()
            cl.addLayout(row)

        cl.addWidget(self._section_title("间距体系（4px 基准网格）"))
        sp_row = QHBoxLayout()
        sp_row.setSpacing(0)
        for val in [4, 8, 12, 16, 24, 32, 48]:
            spacer = QLabel(f"{val}px")
            spacer.setFixedSize(max(val, 28), 24)
            spacer.setAlignment(Qt.AlignCenter)
            spacer.setStyleSheet(
                f"background-color: #6366f1; color: white;"
                f"border-radius: 3px; font-size: 9px;"
                f"margin-right: 4px;")
            sp_row.addWidget(spacer)
        sp_row.addStretch()
        cl.addLayout(sp_row)

        cl.addWidget(self._section_title("布局原则"))
        cl.addWidget(self._desc(
            "三栏工作台（DAW 风格）：左侧音色库 240px · 中间弹性工作区 · 右侧历史 280px。"
            "底部全局播放条 64px。卡片圆角 8px，内边距 20px。所有页面统一顶部导航栏 56px。"))

        cl.addWidget(self._section_title("组件样式"))

        btn_row = QHBoxLayout()
        primary = QPushButton("主按钮")
        primary.setStyleSheet(
            "QPushButton {"
            "background-color: #6366f1; color: white; border: none;"
            "border-radius: 8px; font-size: 14px; font-weight: bold;"
            "padding: 10px 24px;"
            "}"
            "QPushButton:hover { background-color: #5558e3; }")
        btn_row.addWidget(primary)

        secondary = QPushButton("次级按钮")
        secondary.setStyleSheet(
            "QPushButton {"
            "background: rgba(255,255,255,0.04); color: #6366f1;"
            "border: 1px solid #6366f1; border-radius: 8px;"
            "font-size: 14px; font-weight: bold; padding: 10px 24px;"
            "}"
            "QPushButton:hover { background: rgba(99,102,241,0.08); }")
        btn_row.addWidget(secondary)

        ghost = QPushButton("幽灵按钮")
        ghost.setStyleSheet(
            "QPushButton {"
            "background: transparent; color: rgba(255,255,255,0.4);"
            "border: 1px solid rgba(255,255,255,0.1); border-radius: 8px;"
            "font-size: 14px; padding: 10px 24px;"
            "}"
            "QPushButton:hover { color: white; border-color: rgba(255,255,255,0.3); }")
        btn_row.addWidget(ghost)
        btn_row.addStretch()
        cl.addLayout(btn_row)

        badge_row = QHBoxLayout()
        for label_text, color, bg in [
            ("已完成", "#22c55e", "rgba(34,197,94,0.12)"),
            ("进行中", "#6366f1", "rgba(99,102,241,0.12)"),
            ("等待中", "rgba(255,255,255,0.3)", "rgba(255,255,255,0.04)"),
            ("可选", "rgba(255,255,255,0.2)", "rgba(255,255,255,0.04)"),
        ]:
            badge = QLabel(label_text)
            badge.setStyleSheet(
                f"color: {color}; background: {bg};"
                f"border-radius: 9px; padding: 2px 8px; font-size: 11px;"
                f"border: none;")
            badge_row.addWidget(badge)
        badge_row.addStretch()
        cl.addLayout(badge_row)

        cl.addWidget(self._section_title("动效规范"))
        cl.addWidget(self._desc(
            "过渡时长：快速 150ms / 正常 250ms / 慢速 400ms。"
            "缓动函数：ease-out 用于入场动画，ease-in-out 用于状态切换。"
            "6 类 Qt 原生动效：卡片滑入、面板展开/收起、hover 渐变、侧栏折叠、波形 pulse、状态指示灯。"))

        cl.addStretch()
        scroll.setWidget(content)
        root.addWidget(scroll, 1)

    def _section_title(self, text):
        lbl = QLabel(text)
        lbl.setStyleSheet(
            "color: white; font-size: 18px; font-weight: bold;"
            " background: transparent; border: none; margin-top: 12px;")
        return lbl

    def _desc(self, text):
        lbl = QLabel(text)
        lbl.setWordWrap(True)
        lbl.setStyleSheet(
            f"color: {self._t.color_text_secondary}; font-size: 12px;"
            " background: transparent; border: none;")
        return lbl

    def refresh_theme(self, tokens):
        self._t = tokens
