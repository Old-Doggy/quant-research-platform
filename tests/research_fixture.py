"""Small generated archives for parser tests. All inputs are synthetic."""
import json

import pandas as pd
import pytest


@pytest.fixture(scope="session")
def research_fixture_root(tmp_path_factory):
    root = tmp_path_factory.mktemp("synthetic-research")

    def write(relative, name, document):
        path = root / relative / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.suffix == ".csv":
            pd.DataFrame(document).to_csv(path, index=False)
        elif path.suffix == ".json":
            path.write_text(json.dumps(document), encoding="utf-8")
        else:
            path.write_text(document, encoding="utf-8")

    metrics = dict(annual_return=.08, sharpe=1.2, max_drawdown=-.04)
    start, end = "2024-01-02", "2024-01-04"
    prices = [
        dict(trade_date=start, nav=1., equity=100., daily_return=0., daily_ret=0.),
        dict(trade_date=end, nav=1.01, equity=101., daily_return=.01, daily_ret=.01),
    ]

    model1 = "data/output/model1_formal_cost_stress_20260507"
    write(model1, "manifest.json", {"param": {"MAX_TOP_K_BUY": 2, "MAX_TOP_K_HOLD": 4, "MIN_Z_SCORE": 1}})
    write(model1, "model1_cost_stress.csv", [
        {**metrics, "case": case, "start_date": start, "end_date": end, "trade_days": 2}
        for case in ("base", "cost_x2")
    ])
    write(model1, "model1_stress_base_daily_curve.csv", prices)

    model2 = dict(ann=.03, sharpe=.5, dd=-.1, pool_id="synthetic_pool", pass_gate=False, source_trade_date=end)
    for folder in ("data/output/model2_pool_validation_smoke_decode", "data/model2_pool_validation/20260505_125747"):
        write(folder, "model2_pool_validation_summary.csv", [model2])

    model3 = "data/output/model3_vaa_formal_audit_full"
    oos = dict(annualized_return=.09, sharpe_ratio=1.1, max_drawdown=-.06, start=start, end=end, days=2)
    write(model3, "manifest.json", dict(wfo_metrics=oos, official_grid_param_count=3))
    write(model3, "model3_vaa_annual_oos.csv", [{**oos, "year": 2024}])
    write(model3, "model3_vaa_wfo_daily_returns.csv", prices)

    model4 = "data/output/model4_cb_execution_audit"
    write(model4, "model4_cb_execution_audit_summary.json", {
        "limitations": ["Synthetic research fixture"],
        "summaries": [
            dict(metrics, scenario="t_minus_1_next_open", cost_multiplier=cost, start=start, end=end,
                 trade_count=3, blocked_buys=1, blocked_sells=0, partial_fills=0, events=4)
            for cost in (1, 2, 3)
        ],
    })
    write(model4, "model4_cb_t_minus_1_next_open_cost2p0x_daily.csv", prices)

    model5 = "data/output/model5_pead_formal_audit/20260507_215750"
    write(model5, "model5_audit_summary.json", dict(
        base_wfo_metrics=metrics, manifest=dict(stocks=3, event_rows=4, start=start, end=end)))
    write(model5, "model5_cost_stress.csv", [dict(metrics, case="stress_cost_x2", days=2)])
    write(model5, "model5_wfo_daily_returns.csv", prices)
    write(model5, "model5_wfo_yearly.csv", [dict(metrics, year=2024, days=2)])

    model6 = "data/output/model6_locked_validation_raw"
    write(model6, "MODEL6_LOCKED_CANDIDATE_DECISION.md",
          "Synthetic fixture\ncostx1: annual=8% 2025+=4% 2026=2% Sharpe=1.2 DD=-4%\n")
    write(model6, "model6_locked_candidate_fixed_fold_summary.csv", [dict(positive_fold_count=1, fold_count=3)])
    write(model6, "model6_locked_candidate_daily_curves.csv", [dict(row, cost_multiplier=1) for row in prices])
    write(model6, "model6_locked_candidate_cost_sensitivity.csv", [
        dict(annual=.08, sharpe=1.2, max_drawdown=-.04, cost_multiplier=1, positive_fold_count=1, fold_count=3)
    ])

    model7 = "模型7/output/latest"
    write(model7, "manifest.json", dict(candidate_id="synthetic-candidate", published_at=end,
        params=dict(selection_validation=dict(full_sample_annual=.1))))
    write(model7, "model7_backtest_metrics.csv", [dict(period="full", annual=.08, sharpe=1.2, max_drawdown=-.04, days=2)])
    write(model7, "small_model2_top4_equal_top5_cap12_ind45_reb10_daily_curve.csv", prices)
    write(model7, "MODEL7_LOCAL_BACKTEST_REPORT.md", "# Synthetic backtest report\n")
    return root
