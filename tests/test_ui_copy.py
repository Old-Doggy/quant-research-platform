from __future__ import annotations

import pytest

from portfolio_app.ui_copy import (
    build_context_status,
    format_count,
    format_date,
    format_percent,
    format_price_basis,
    format_status,
    format_research_status,
    build_research_basis_notice,
    display_dataset_id,
    context_research_state,
    resolve_data_source,
)


def test_context_status_uses_fixed_bilingual_terms_and_explicit_as_of():
    status = build_context_status(
        workspace="watch",
        dataset_id="seeded_demo",
        as_of="2026-02-27",
        data_source="local_market",
        price_basis="qfq",
        bar_period="1d",
        state="draft",
    )

    assert status == {
        "workspace": "看盘 / Watch",
        "data": "本地行情 / Local market · dataset seeded_demo",
        "as_of": "截至 2026-02-27 / As of 2026-02-27",
        "basis": "前复权 / QFQ · 日线 / Daily",
        "state": "草案 / Draft",
        "mode": "历史离线研究模拟 / Historical offline research simulation",
    }
    assert "D:\\" not in " ".join(status.values())


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, "—"),
        (0, "0"),
        (1234, "1,234"),
        (1234.5, "1,234.50"),
    ],
)
def test_count_format_is_stable_and_uses_unknown_marker(value, expected):
    assert format_count(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [(None, "—"), (0, "0.00%"), (0.1234, "12.34%"), (-0.5, "-50.00%")],
)
def test_percent_format_is_stable(value, expected):
    assert format_percent(value) == expected


def test_date_and_basis_formatters_reject_ambiguous_values():
    assert format_date("2026-02-27") == "2026-02-27"
    assert format_price_basis("raw") == "原始价 / Raw"
    with pytest.raises(ValueError):
        format_date("20260227")
    with pytest.raises(ValueError):
        format_price_basis("unknown")


def test_status_formatter_keeps_failure_and_pending_visible_in_both_languages():
    assert format_status("failed") == "失败 / Failed"
    assert format_status("pending") == "待接入 / Pending"


def test_research_status_copy_exposes_real_lifecycle_and_recovery():
    assert format_research_status("draft") == "草案 / Draft · 尚未运行"
    assert format_research_status("queued") == "排队中 / Queued"
    assert format_research_status("running", phase="features") == "计算中 / Computing · 构造指标和标签 / Building features and labels"
    assert format_research_status("succeeded", cache_hit=True) == "已完成 / Complete · 命中缓存"
    assert format_research_status("failed", recoverable=True) == "失败 / Failed · 可恢复"
    assert format_research_status("stale") == "结果已过期 / Stale result · 配置已改变"


def test_research_status_copy_rejects_unknown_phase_or_state():
    with pytest.raises(ValueError, match="research status"):
        format_research_status("unknown")
    with pytest.raises(ValueError, match="research phase"):
        format_research_status("running", phase="made_up")


def test_context_research_state_normalizes_runner_states_for_status_bar():
    assert context_research_state(None) == "draft"
    assert context_research_state("queued") == "running"
    assert context_research_state("succeeded") == "result"
    assert context_research_state("stale") == "stale"
    with pytest.raises(ValueError, match="context research state"):
        context_research_state("mystery")


@pytest.mark.parametrize(
    ("dataset_id", "selected_source", "public_only", "expected"),
    [
        ("seeded_demo", None, False, "synthetic"),
        ("dashboard:local_market", None, False, "local_market"),
        ("uploaded:csv", None, False, "file_import"),
        ("anything", "本地行情", False, "local_market"),
        ("anything", "文件导入", False, "file_import"),
        ("anything", None, True, "synthetic"),
    ],
)
def test_resolve_data_source_uses_explicit_or_safe_dataset_evidence(
    dataset_id, selected_source, public_only, expected
):
    assert resolve_data_source(
        dataset_id=dataset_id,
        selected_source=selected_source,
        public_only=public_only,
    ) == expected


def test_resolve_data_source_does_not_infer_local_market_from_research_workspace():
    assert resolve_data_source(dataset_id="seeded_demo", workspace="strategy") == "synthetic"


def test_context_status_supports_curated_research_summary():
    status = build_context_status(
        workspace="showcase",
        dataset_id="curated_summary",
        as_of="2026-02-27",
        data_source="curated_research_summary",
        price_basis="raw",
        bar_period="1d",
        state="pending",
    )

    assert status["data"] == "公开研究摘要 / Curated research summary · dataset curated_summary"


def test_research_basis_notice_names_offline_mode_and_data_source():
    notice = build_research_basis_notice("local_market")

    assert "历史离线研究模拟 / Historical offline research simulation" in notice
    assert "本地行情 / Local market" in notice


@pytest.mark.parametrize(
    ("dataset_id", "data_source", "expected"),
    [
        ("seeded_demo", "synthetic", "seeded_demo"),
        ("seeded_demo", "local_market", "local_market"),
        ("seeded_demo", "file_import", "file_import"),
        ("seeded_demo", "curated_research_summary", "curated_summary"),
        ("user_dataset_v1", "local_market", "user_dataset_v1"),
    ],
)
def test_display_dataset_id_does_not_pair_seeded_demo_with_another_source(
    dataset_id, data_source, expected
):
    assert display_dataset_id(dataset_id, data_source) == expected
