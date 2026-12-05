from __future__ import annotations

import math

from portfolio_app.factor_research_view import build_factor_research_summary


def test_factor_research_summary_surfaces_ic_group_turnover_and_integrity() -> None:
    result = {
        "overview": {
            "factor_id": "basic.return_20d",
            "rows": 12,
            "valid_ic_sessions": 3,
            "portfolio_type": "research_equal_weight",
            "source": "offline_research_simulation",
        },
        "analysis": {
            "ic_series": [
                {"trade_date": "2026-01-01", "ic": 0.2, "status": "ok", "valid_n": 4},
                {"trade_date": "2026-01-02", "ic": -0.1, "status": "ok", "valid_n": 4},
                {"trade_date": "2026-01-03", "ic": None, "status": "constant_factor", "valid_n": 4},
                {"trade_date": "2026-01-04", "ic": 0.4, "status": "ok", "valid_n": 4},
            ],
            "group_returns": {
                "portfolio_type": "research_equal_weight",
                "cumulative": [
                    {"trade_date": "2026-01-04", "factor_quantile": 1, "cumulative_return": 0.05},
                    {"trade_date": "2026-01-04", "factor_quantile": 2, "cumulative_return": 0.15},
                    {"trade_date": "2026-01-04", "factor_quantile": 0, "cumulative_return": 0.10, "portfolio_type": "long_short_daily_spread"},
                ],
            },
            "turnover": {
                "rows": [
                    {"trade_date": "2026-01-01", "turnover": None},
                    {"trade_date": "2026-01-02", "turnover": 0.25},
                ],
                "coverage": {"input_rows": 20, "assigned_rows": 18, "coverage_ratio": 0.9, "exited_rows": 1},
                "rank_autocorrelation": {"valid_pairs": 1, "mean": 0.8},
            },
        },
        "integrity": {
            "input": {"status": "UNVERIFIED", "limitations": ["PIT needs review"]},
            "labels": {"horizon_sessions": 5, "incomplete_tail": 2},
        },
    }

    summary = build_factor_research_summary(result)

    assert summary["ic"]["valid_sessions"] == 3
    assert math.isclose(summary["ic"]["mean"], 1 / 6)
    assert math.isclose(summary["ic"]["median"], 0.2)
    assert math.isclose(summary["ic"]["std"], math.sqrt(19 / 300))
    assert math.isclose(summary["ic"]["positive_ratio"], 2 / 3)
    assert summary["groups"]["top_quantile"] == 2
    assert math.isclose(summary["groups"]["top_cumulative"], 0.15)
    assert math.isclose(summary["groups"]["bottom_cumulative"], 0.05)
    assert math.isclose(summary["groups"]["spread_cumulative"], 0.10)
    assert math.isclose(summary["turnover"]["mean"], 0.25)
    assert math.isclose(summary["turnover"]["coverage_ratio"], 0.9)
    assert summary["turnover"]["rank_autocorrelation"] == 0.8
    assert summary["integrity"]["label_horizon"] == 5
    assert summary["integrity"]["incomplete_tail"] == 2
    assert summary["integrity"]["pit_status"] == "UNVERIFIED"
    assert summary["cost"]["status"] == "not_applied"


def test_summary_excludes_nonfinite_ic_and_keeps_zero_in_positive_ratio_denominator():
    result = {"analysis": {"ic_series": [
        {"ic": value} for value in [None, math.nan, math.inf, -math.inf, 0.0, 0.4]
    ]}}
    summary = build_factor_research_summary(result)
    assert summary["ic"]["valid_sessions"] == 2
    assert summary["ic"]["mean"] == 0.2
    assert summary["ic"]["positive_ratio"] == 0.5
    assert math.isinf(result["analysis"]["ic_series"][2]["ic"])


def test_summary_preserves_explicit_zero_sessions_and_missing_sample_std():
    result = {"overview": {"valid_ic_sessions": 0}, "analysis": {"ic_series": [{"ic": 0.0}]}}
    summary = build_factor_research_summary(result)
    assert summary["ic"]["valid_sessions"] == 0
    assert summary["ic"]["std"] is None
    assert summary["ic"]["positive_ratio"] == 0.0


def test_explanation_exposes_label_timing_coverage_and_cost_boundaries():
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_string('''
from portfolio_app.factor_research_view import _render_factor_summary
_render_factor_summary({"overview": {"rows": 0}})
''').run()
    assert not app.exception
    explanation = " ".join(item.value for item in app.markdown)
    assert '第 h 个后续会话收盘价' in explanation
    assert 'ddof=1' in explanation
    captions = " ".join(item.value for item in app.caption)
    assert '未应用成本模型' in captions
    assert '不等于有效标签比例' in captions
    assert any('PIT：尚未完成真实 PIT 核验' in item.value for item in app.info)


def test_factor_research_summary_handles_empty_or_missing_diagnostics() -> None:
    summary = build_factor_research_summary({"overview": {}, "analysis": {}, "integrity": {}})

    assert summary["ic"]["valid_sessions"] == 0
    assert summary["ic"]["mean"] is None
    assert summary["groups"]["spread_cumulative"] is None
    assert summary["turnover"]["mean"] is None
    assert summary["turnover"]["coverage_ratio"] is None
    assert summary["integrity"]["pit_status"] == "UNKNOWN"
    assert summary["cost"]["status"] == "not_applied"


