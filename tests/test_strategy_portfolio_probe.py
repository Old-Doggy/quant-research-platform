from __future__ import annotations

from pathlib import Path
import shutil
from uuid import uuid4

import pytest

from tools.probes.strategy_portfolio_probe import (
    ACTIONS,
    STRATEGY_CATALOG,
    build_strategy_state,
    configure_strategy,
    decode_strategy_action,
    prepare_strategy_frontend,
    run_demo_backtest,
    strategy_html,
)


ROOT = Path(__file__).resolve().parents[1]


def test_default_strategy_workspace_is_a_draft_with_explicit_seeded_scope():
    state = build_strategy_state()

    assert state["strategy_key"] == "trend_follow_demo"
    assert state["status"] == "draft"
    assert state["data_mode"] == "seeded_demo"
    assert state["evidence_state"] == "READY"
    assert state["result"] is None
    assert state["portfolio_weights"]
    assert sum(item["target_weight"] for item in state["portfolio_weights"]) == pytest.approx(1.0)
    assert {item["key"] for item in STRATEGY_CATALOG} == {"trend_follow_demo", "reversal_demo"}


def test_configuration_rebuilds_context_and_clears_old_result():
    original = run_demo_backtest(build_strategy_state())
    changed = configure_strategy(original, "reversal_demo", 250000.0, 8.0)

    assert original["result"] is not None
    assert changed["strategy_key"] == "reversal_demo"
    assert changed["initial_cash"] == 250000.0
    assert changed["fee_bps"] == 8.0
    assert changed["context_id"] != original["context_id"]
    assert changed["result"] is None
    assert changed["status"] == "draft"
    assert changed["research_runs"] == original["research_runs"]


def test_run_produces_a_reconciled_result_with_portfolio_and_fill_ledger():
    state = run_demo_backtest(build_strategy_state())
    result = state["result"]

    assert state["status"] == "result"
    assert state["research_runs"] == 1
    assert result["run_id"].startswith("run21-05-")
    assert result["equity_curve"]
    assert result["fills"]
    assert {fill["side"] for fill in result["fills"]} == {"BUY", "SELL"}
    assert result["final_cash"] == pytest.approx(result["equity_curve"][-1]["cash"])
    assert result["ending_nav"] == pytest.approx(result["equity_curve"][-1]["nav"])
    assert result["fees"] == pytest.approx(sum(fill["fee"] for fill in result["fills"]))
    assert result["diagnostics"]["cash_reconciled"] is True
    assert result["diagnostics"]["seeded_demo_only"] is True


def test_action_boundary_accepts_current_context_and_rejects_stale_or_unknown_actions():
    state = build_strategy_state()
    assert set(ACTIONS) >= {"open_strategy", "run_demo", "open_result", "open_portfolio", "open_trades"}
    accepted = decode_strategy_action(
        {"schema": 1, "context_id": state["context_id"], "action": "run_demo"}, state
    )
    assert accepted["action"] == "run_demo"
    with pytest.raises(ValueError, match="current strategy context"):
        decode_strategy_action({"schema": 1, "context_id": "old", "action": "open_result"}, state)
    with pytest.raises(ValueError, match="unknown strategy action"):
        decode_strategy_action({"schema": 1, "context_id": state["context_id"], "action": "run_private"}, state)


def test_frontend_copy_is_external_and_non_overwriting():
    target = Path("D:/Python_project") / f"quant_v4_stage21_05_frontend_{uuid4().hex}" / "strategy"
    prepare_strategy_frontend(target)
    assert (target / "index.html").is_file()
    assert (target / "strategy.js").is_file()
    with pytest.raises(FileExistsError):
        prepare_strategy_frontend(target)
    with pytest.raises(ValueError):
        prepare_strategy_frontend(ROOT / "tools" / "probes" / "do-not-create-strategy")
    shutil.rmtree(target.parent)


def test_strategy_probe_does_not_reference_private_runtime_or_local_data():
    source = "\n".join(
        path.read_text(encoding="utf-8")
        for path in (
            ROOT / "tools" / "probes" / "strategy_portfolio_probe.py",
            ROOT / "tools" / "probes" / "strategy_portfolio" / "index.html",
            ROOT / "tools" / "probes" / "strategy_portfolio" / "strategy.js",
        )
    )
    assert "local_app" not in source
    assert "QMT" not in source
    assert "data/" not in source
    assert "private" not in source.lower()


def test_strategy_html_contains_draft_result_portfolio_and_fill_boundaries():
    html = strategy_html(build_strategy_state())
    assert "window.__STRATEGY_STATE__" in html
    assert "运行样例回测" in html
    assert "组合权重" in html
    assert "成交 / 资金" in html
    assert "probe:strategy-action" in html
    assert '<script src="http' not in html
