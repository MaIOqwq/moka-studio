"""Collapsible advanced parameters card — RVC + GSV."""
from PySide6.QtWidgets import (
    QGroupBox, QVBoxLayout, QHBoxLayout, QWidget,
    QLabel, QSlider, QComboBox, QLineEdit, QPushButton,
    QDoubleSpinBox, QSpinBox,
)
from PySide6.QtCore import Qt, Signal

from .dialogs import frameless_file_open


class AdvancedCard(QGroupBox):
    def __init__(self, tokens, f0_methods, parent=None):
        super().__init__("高级参数", parent)
        self._t = tokens
        self._f0_methods = f0_methods
        self._collapsed = True
        self._active_engine = "rvc"
        self._build()

    def _build(self):
        self._main_lay = QVBoxLayout(self)
        self._main_lay.setContentsMargins(0, 8, 0, 8)

        # Header with toggle
        hdr = QWidget()
        hdr.setStyleSheet("background: transparent; border: none;")
        hdr_lay = QHBoxLayout(hdr)
        hdr_lay.setContentsMargins(0, 0, 0, 0)

        self._toggle_btn = QPushButton("展开 ▼")
        self._toggle_btn.setFixedWidth(80)
        self._toggle_btn.setCursor(Qt.PointingHandCursor)
        self._toggle_btn.setStyleSheet(
            "QPushButton {"
            "background: transparent; color: rgba(255,255,255,0.5);"
            "border: 1px solid rgba(255,255,255,0.15); border-radius: 4px;"
            "padding: 2px 8px; font-size: 10px;"
            "}"
            "QPushButton:hover {"
            "color: white; border-color: rgba(255,255,255,0.35);"
            "}")
        self._toggle_btn.clicked.connect(self._toggle)
        hdr_lay.addStretch()
        hdr_lay.addWidget(self._toggle_btn)
        self._main_lay.addWidget(hdr)

        # Collapsible body
        self._body = QWidget()
        self._body.setStyleSheet("background: transparent; border: none;")
        grid = QVBoxLayout(self._body)
        grid.setContentsMargins(0, 0, 0, 4)

        self._params = {}

        # Pitch
        self._add_slider(grid, "音高偏移", "pitch", -24, 24, 0, "%+d",
                         tooltip="调整声音音调高低，正值升高，负值降低")

        # F0 method
        self._add_combo(grid, "F0 算法", "f0_method", self._f0_methods, "rmvpe",
                        tooltip="基频提取算法，rmvpe 效果最佳，harvest 更平滑")

        # Index path
        self._add_path(grid, "索引文件", "index_path",
                       tooltip=".index 索引文件路径，含音色特征数据")

        # Index rate
        self._add_slider(grid, "Index 比率", "index_rate", 0, 100, 85, "%.2f",
                         scale=0.01, tooltip="索引特征混合比例，越高越接近目标音色")

        # Filter radius
        self._add_slider(grid, "滤波半径", "filter_radius", 0, 10, 2, "%d",
                         tooltip="中值滤波半径，用于平滑音高曲线减少杂音")

        # Resample
        self._add_combo(grid, "重采样率", "resample_sr",
                       ["0", "16000", "22050", "24000", "32000", "44100", "48000"], "0",
                        tooltip="输出音频采样率，0 表示保持原始采样率")

        # RMS mix
        self._add_slider(grid, "RMS 混合", "rms_mix", 0, 100, 20, "%.2f",
                         scale=0.01, tooltip="音量包络混合比例，控制响度跟随程度")

        # Protect
        self._add_slider(grid, "清音保护", "protect", 0, 50, 25, "%.2f",
                         scale=0.01, tooltip="清音/气声保护程度，防止呼吸声等被过度转换")

        self._body.setVisible(False)
        self._main_lay.addWidget(self._body)

        # ── GSV advanced params (hidden in RVC mode) ──
        self._gsv_body = QWidget()
        self._gsv_body.setStyleSheet("background: transparent; border: none;")
        gsv_grid = QVBoxLayout(self._gsv_body)
        gsv_grid.setContentsMargins(0, 0, 0, 4)
        self._gsv_params = {}

        self._add_gsv_spin(gsv_grid, "top_k", "top_k", 1, 100, 15,
                           tooltip="采样时保留概率最高的 K 个 token，值越小越稳定")
        self._add_gsv_spin(gsv_grid, "top_p", "top_p", 0.01, 1.0, 1.0, 0.01,
                           tooltip="核采样概率阈值，越低生成越保守，越高越多样")
        self._add_gsv_spin(gsv_grid, "temperature", "temperature", 0.01, 2.0, 1.0, 0.01,
                           tooltip="温度参数，越高输出越随机，越低越确定")

        self._gsv_body.setVisible(False)
        self._main_lay.addWidget(self._gsv_body)

    def _add_slider(self, parent, label, key, lo, hi, default, fmt, scale=1, tooltip=""):
        row = QWidget()
        row.setStyleSheet("background: transparent; border: none;")
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 2, 0, 2)

        lbl = QLabel(label)
        lbl.setFixedWidth(100)
        lbl.setStyleSheet(
            f"color: {self._t.color_text_secondary}; background: transparent;"
            f" border: none; font-size: {self._t.font_size_sm}pt;")
        if tooltip:
            lbl.setToolTip(tooltip)
        lay.addWidget(lbl)

        slider = QSlider(Qt.Horizontal)
        slider.setRange(lo, hi)
        slider.setValue(default)
        if tooltip:
            slider.setToolTip(tooltip)
        lay.addWidget(slider, 1)

        val_lbl = QLabel()
        val_lbl.setFixedWidth(48)
        val_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        val_lbl.setStyleSheet(
            f"color: {self._t.color_text}; background: transparent; border: none;")
        if tooltip:
            val_lbl.setToolTip(tooltip)
        lay.addWidget(val_lbl)

        def update_val(v):
            real = v * scale
            val_lbl.setText(fmt % real)

        slider.valueChanged.connect(update_val)
        update_val(default)

        self._params[key] = slider
        parent.addWidget(row)

    def _add_combo(self, parent, label, key, values, default, tooltip=""):
        row = QWidget()
        row.setStyleSheet("background: transparent; border: none;")
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 2, 0, 2)

        lbl = QLabel(label)
        lbl.setFixedWidth(100)
        lbl.setStyleSheet(
            f"color: {self._t.color_text_secondary}; background: transparent;"
            f" border: none; font-size: {self._t.font_size_sm}pt;")
        if tooltip:
            lbl.setToolTip(tooltip)
        lay.addWidget(lbl)

        combo = QComboBox()
        combo.addItems(values)
        combo.setCurrentText(default)
        combo.setMinimumHeight(self._t.widget_height_sm)
        if tooltip:
            combo.setToolTip(tooltip)
        lay.addWidget(combo, 1)

        self._params[key] = combo
        parent.addWidget(row)

    def _add_path(self, parent, label, key, tooltip=""):
        row = QWidget()
        row.setStyleSheet("background: transparent; border: none;")
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 2, 0, 2)

        lbl = QLabel(label)
        lbl.setFixedWidth(100)
        lbl.setStyleSheet(
            f"color: {self._t.color_text_secondary}; background: transparent;"
            f" border: none; font-size: {self._t.font_size_sm}pt;")
        if tooltip:
            lbl.setToolTip(tooltip)
        lay.addWidget(lbl)

        entry = QLineEdit()
        entry.setMinimumHeight(self._t.widget_height_sm)
        if tooltip:
            entry.setToolTip(tooltip)
        lay.addWidget(entry, 1)

        btn = QPushButton("浏览...")
        btn.setFixedWidth(60)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setStyleSheet(
            "QPushButton {"
            "background: rgba(255,255,255,0.06); color: rgba(255,255,255,0.7);"
            "border: 1px solid rgba(255,255,255,0.15); border-radius: 6px;"
            "padding: 4px 8px; font-size: 10px;"
            "}"
            "QPushButton:hover {"
            "color: white; border-color: rgba(255,255,255,0.35);"
            "background: rgba(255,255,255,0.1);"
            "}")
        btn.clicked.connect(lambda: self._browse_index(entry))

        lay.addWidget(btn)

        self._params[key] = entry
        parent.addWidget(row)

    def _browse_index(self, entry):
        from engine import RVC_DIR
        import os

        path, _ = frameless_file_open(
            self, "选择索引文件",
            os.path.join(RVC_DIR, "logs"),
            "Index 文件 (*.index);;所有文件 (*.*)")
        if path:
            entry.setText(path)

    def _toggle(self):
        self._collapsed = not self._collapsed
        if self._active_engine == "gsv":
            self._gsv_body.setVisible(not self._collapsed)
        else:
            self._body.setVisible(not self._collapsed)
        self._toggle_btn.setText("展开 ▼" if self._collapsed else "收起 ▲")

    def get_values(self) -> dict:
        """Return current param values as a dict for the conversion pipeline."""
        vals = {}
        for key, w in self._params.items():
            if isinstance(w, QSlider):
                vals[key] = w.value()
            elif isinstance(w, QComboBox):
                vals[key] = w.currentText()
            elif isinstance(w, QLineEdit):
                vals[key] = w.text().strip()
        return vals

    def set_index(self, path: str):
        if "index_path" in self._params:
            self._params["index_path"].setText(path)

    def get_gsv_params(self):
        """Return GSV advanced parameters."""
        vals = {}
        for key, w in self._gsv_params.items():
            vals[key] = w.value()
        return vals

    def set_engine(self, engine):
        """Show RVC or GSV params based on engine."""
        self._active_engine = engine
        if engine == "gsv":
            self._body.setVisible(False)
            self._gsv_body.setVisible(not self._collapsed)
        else:
            self._gsv_body.setVisible(False)
            self._body.setVisible(not self._collapsed)

    def _add_gsv_spin(self, parent, label, key, lo, hi, default, step=1, tooltip=""):
        row = QWidget()
        row.setStyleSheet("background: transparent; border: none;")
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 2, 0, 2)

        lbl = QLabel(label)
        lbl.setFixedWidth(100)
        lbl.setStyleSheet(
            f"color: {self._t.color_text_secondary}; background: transparent;"
            f" border: none; font-size: {self._t.font_size_sm}pt;")
        if tooltip:
            lbl.setToolTip(tooltip)
        lay.addWidget(lbl)

        if isinstance(default, float):
            spin = QDoubleSpinBox()
            spin.setRange(lo, hi)
            spin.setValue(default)
            spin.setSingleStep(step)
            spin.setDecimals(2)
        else:
            spin = QSpinBox()
            spin.setRange(int(lo), int(hi))
            spin.setValue(default)
            spin.setSingleStep(int(step))
        spin.setMinimumHeight(self._t.widget_height_sm)
        if tooltip:
            spin.setToolTip(tooltip)
        lay.addWidget(spin, 1)

        self._gsv_params[key] = spin
        parent.addWidget(row)
