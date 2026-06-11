"""
Design tokens — single source of truth for all visual values.
Matches the Moka Studio design system spec:
- Primary bg: #0a0a0f, Secondary bg: #0d0d12
- Brand: #6366f1 (indigo)
- All widgets reference these tokens; never hardcode colors or sizes.
"""


class DesignTokens:
    """Light theme tokens (default)."""

    # ── Primary palette ──
    color_primary = "#6366f1"
    color_primary_dark = "#5558e3"
    color_primary_light = "#818cf8"
    color_primary_bg = "#1e1b4b"

    # ── Surfaces ──
    color_bg = "#f5f4f8"
    color_surface = "#ffffff"
    color_surface_hover = "#f3f2f8"

    # ── Text ──
    color_text = "#1e1b4b"
    color_text_secondary = "#6b6880"
    color_text_muted = "#9b98b8"
    color_text_inverse = "#ffffff"

    # ── Borders ──
    color_border = "#d8d5e6"
    color_border_strong = "#c5c0d8"
    color_border_focus = "#6366f1"

    # ── Semantic ──
    color_success = "#22c55e"
    color_error = "#e81123"
    color_warning = "#ff8c00"
    color_info = "#4da3f5"

    # ── Spacing (4px base grid) ──
    spacing_xs = 4
    spacing_sm = 8
    spacing_md = 12
    spacing_lg = 16
    spacing_xl = 24
    spacing_xxl = 32

    # ── Radius ──
    radius_sm = 4
    radius_md = 8
    radius_lg = 12
    radius_xl = 16

    # ── Typography (7-level system: 11-34px) ──
    font_family = "Microsoft YaHei"
    font_mono = "Consolas"
    font_size_xs = 9
    font_size_sm = 10
    font_size_md = 11
    font_size_lg = 13
    font_size_xl = 18
    font_size_title = 22
    font_size_display = 32

    # ── Sizing ──
    widget_height = 32
    widget_height_sm = 28
    sidebar_width = 240
    history_width = 280
    bottom_bar_height = 64
    top_nav_height = 56
    window_min_width = 1100
    window_min_height = 700


class DarkTokens(DesignTokens):
    """Dark theme tokens — matches Moka Studio design spec."""

    # ── Primary palette ──
    color_primary = "#6366f1"
    color_primary_dark = "#5558e3"
    color_primary_light = "#818cf8"
    color_primary_bg = "#1e1745"

    # ── Surfaces ──
    color_bg = "#0a0a0f"
    color_surface = "#0d0d12"
    color_surface_hover = "#16162a"

    # ── Text ──
    color_text = "#e8e5f8"
    color_text_secondary = "#b8b5cc"
    color_text_muted = "#7875a0"
    color_text_inverse = "#e8e5f8"

    # ── Borders ──
    color_border = "#2a2850"
    color_border_strong = "#3d3870"
    color_border_focus = "#6366f1"

    # ── Semantic (brighter for dark bg) ──
    color_success = "#3ec97e"
    color_error = "#ff5252"
    color_warning = "#ffaa33"
    color_info = "#4da3f5"
