"""Unit tests for DesignTokens and DarkTokens — pure class attributes."""
from ui.tokens import DesignTokens, DarkTokens


class TestDesignTokens:
    def test_primary_palette_exists(self):
        assert DesignTokens.color_primary == "#6366f1"
        assert DesignTokens.color_primary_dark == "#5558e3"
        assert DesignTokens.color_primary_light == "#818cf8"
        assert DesignTokens.color_primary_bg == "#1e1b4b"

    def test_surfaces_exist(self):
        assert DesignTokens.color_bg == "#f5f4f8"
        assert DesignTokens.color_surface == "#ffffff"

    def test_text_colors_exist(self):
        assert DesignTokens.color_text == "#1e1b4b"
        assert DesignTokens.color_text_secondary == "#6b6880"

    def test_semantic_colors_exist(self):
        assert DesignTokens.color_success == "#22c55e"
        assert DesignTokens.color_error == "#e81123"
        assert DesignTokens.color_warning == "#ff8c00"
        assert DesignTokens.color_info == "#4da3f5"

    def test_spacing_values_4px_grid(self):
        assert DesignTokens.spacing_xs == 4
        assert DesignTokens.spacing_sm == 8
        assert DesignTokens.spacing_md == 12
        assert DesignTokens.spacing_lg == 16
        assert DesignTokens.spacing_xl == 24
        assert DesignTokens.spacing_xxl == 32

    def test_radius_values(self):
        assert DesignTokens.radius_sm == 4
        assert DesignTokens.radius_md == 8
        assert DesignTokens.radius_lg == 12
        assert DesignTokens.radius_xl == 16

    def test_typography_exists(self):
        assert DesignTokens.font_family == "Microsoft YaHei"
        assert DesignTokens.font_mono == "Consolas"
        assert DesignTokens.font_size_display == 32

    def test_sizing_exists(self):
        assert DesignTokens.widget_height == 32
        assert DesignTokens.sidebar_width == 240
        assert DesignTokens.window_min_width == 1100
        assert DesignTokens.window_min_height == 700


class TestDarkTokens:
    def test_inherits_spacing_from_light(self):
        assert DarkTokens.spacing_md == DesignTokens.spacing_md

    def test_inherits_radius_from_light(self):
        assert DarkTokens.radius_lg == DesignTokens.radius_lg

    def test_inherits_typography_from_light(self):
        assert DarkTokens.font_family == DesignTokens.font_family

    def test_overrides_colors(self):
        assert DarkTokens.color_bg != DesignTokens.color_bg
        assert DarkTokens.color_bg == "#0a0a0f"

    def test_overrides_text(self):
        assert DarkTokens.color_text == "#e8e5f8"

    def test_overrides_borders(self):
        assert DarkTokens.color_border == "#2a2850"
