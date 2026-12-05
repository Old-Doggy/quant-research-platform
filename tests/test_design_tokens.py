from __future__ import annotations

import pytest

from portfolio_app.design_tokens import (
    COLOR_TOKENS,
    FONT_SIZE_TOKENS,
    RADIUS_TOKENS,
    SPACING_TOKENS,
    UI_TOKENS,
    contrast_ratio,
    validate_design_tokens,
)


def test_tokens_cover_the_fixed_ux_contract_without_viewport_scaled_type():
    assert UI_TOKENS["background"] == "#F7F8FA"
    assert UI_TOKENS["surface"] == "#FFFFFF"
    assert UI_TOKENS["text"] == "#263238"
    assert UI_TOKENS["muted_text"] == "#59666F"
    assert UI_TOKENS["primary"] == "#176B5B"
    assert UI_TOKENS["research"] == "#3F6CB5"
    assert UI_TOKENS["up"] == "#C93B45"
    assert UI_TOKENS["down"] == "#16836C"
    assert FONT_SIZE_TOKENS == {
        "body": 14, "toolbar": 13, "table": 13, "page_title": 20,
        "section_title": 15, "price": 22, "key_metric": 18,
    }
    assert SPACING_TOKENS == (4, 8, 12, 16, 24)
    assert max(RADIUS_TOKENS.values()) <= 8
    assert validate_design_tokens() == []


def test_semantic_colors_meet_text_contrast_and_controls_have_stable_sizes():
    assert contrast_ratio(COLOR_TOKENS["text"], COLOR_TOKENS["surface"]) >= 4.5
    assert contrast_ratio(COLOR_TOKENS["muted_text"], COLOR_TOKENS["surface"]) >= 4.5
    assert contrast_ratio(COLOR_TOKENS["primary"], COLOR_TOKENS["surface"]) >= 4.5
    assert UI_TOKENS["desktop_icon_button_px"] == 32
    assert UI_TOKENS["mobile_touch_target_px"] >= 44


def test_tokens_are_immutable_and_reject_unsafe_or_ambiguous_values():
    with pytest.raises(TypeError):
        UI_TOKENS["background"] = "#000000"
    assert all("vw" not in str(value) for value in UI_TOKENS.values())
    assert all("rem" not in str(value) for value in UI_TOKENS.values())
    assert validate_design_tokens({"radius": {"card": 12}})
    assert validate_design_tokens({"font_size": {"body": "14px"}})


def test_long_labels_and_tooltips_have_explicit_layout_and_accessibility_contract():
    assert UI_TOKENS["label_wrap"] == "wrap"
    assert UI_TOKENS["numeric_alignment"] == "right"
    assert UI_TOKENS["unknown_value"] == "—"
    assert UI_TOKENS["icon_button_requires_tooltip"] is True
    assert UI_TOKENS["icon_button_requires_aria_label"] is True
    assert UI_TOKENS["max_simultaneous_indicator_panes"] == 3


def test_tokens_do_not_smuggle_production_page_or_chart_migration_behavior():
    assert "local_app" not in UI_TOKENS
    assert "chart_engine" not in UI_TOKENS
    assert "navigation" not in UI_TOKENS
