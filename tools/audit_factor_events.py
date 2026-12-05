"""Reconcile the frozen-run ledger with local raw factor histories."""

from collections import Counter, defaultdict
from dataclasses import replace
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

import numpy as np
import pandas as pd

from portfolio_app.corporate_actions import load_ledger
from portfolio_app.pit_adjustment import adjust_asof, classify_jumps, event_factors


DATASET_ID = "frozen-runs-v1"
CATEGORIES = ("explained", "explained_rounding", "unattributed", "unexplained")
EXPECTED_UNATTRIBUTED = {
    (symbol, "2023-06-01") for symbol in ("000001.SZ", "000002.SZ", "600000.SH", "600036.SH")
}
SEQUENCE_TOLERANCE = 1e-12


def _report_visibility(raw_close, jumps):
    """Check the actual 000333.SZ announcement against the local closes."""
    jump, = [jump for jump in jumps if jump.event_effective_at == "2025-11-18"]
    cutoff = "2025-09-26"
    baseline = adjust_asof(raw_close, [], cutoff)
    visible = adjust_asof(raw_close, [jump], cutoff)
    returns_error = float((visible.pct_change() - baseline.pct_change()).abs().max())
    scale = visible / baseline
    print(f"future_ex={jump.day} asof={cutoff} closes={len(visible)} k={jump.k:.17g} "
          f"scale_min={scale.min():.17g} scale_max={scale.max():.17g} max_return_error={returns_error:.17g}")

    delayed = adjust_asof(raw_close, [replace(jump, signal_visible_at="2025-09-27")], cutoff)
    delayed_error = float((delayed - baseline).abs().max())
    print(f"delayed_visibility=2025-09-27 max_price_error_vs_no_event={delayed_error:.17g}")

    initial = "2025-09-24"
    before = adjust_asof(raw_close, [jump], initial)
    before_error = float((before - raw_close.loc[:initial]).abs().max())
    print(f"000333.SZ signal={jump.signal_visible_at} effective={jump.event_effective_at} "
          f"proof={jump.proof_available_at} {initial}_close={before.iloc[-1]:.12f} "
          f"{initial}_max_price_error={before_error:.17g} "
          f"{cutoff}_raw_close={baseline.iloc[-1]:.12f} {cutoff}_pit_close={visible.iloc[-1]:.12f}")
    return (
        len(visible) > 1 and abs(1 - jump.k) > SEQUENCE_TOLERANCE
        and returns_error <= SEQUENCE_TOLERANCE
        and np.allclose(scale, jump.k, rtol=0, atol=SEQUENCE_TOLERANCE)
        and delayed.equals(baseline) and before_error == 0
        and jump.signal_visible_at == "2025-09-25" and jump.day > cutoff
    )


def main():
    ledger = load_ledger(DATASET_ID)
    if ledger["status"] != "ok":
        print(f"{DATASET_ID}: ledger status={ledger['status']}")
        return 2
    events = defaultdict(list)
    for event in ledger["events"]:
        events[event["ts_code"]].append(event)

    totals = Counter()
    unmatched = set()
    details = []
    worst = (-1., "", "")
    midea = None
    print("symbol | jumps | " + " | ".join(CATEGORIES))
    for symbol, windows in sorted(ledger["coverage"].items()):
        source = ROOT / "data" / "daily_raw_merged" / f"{symbol}.parquet"
        raw = pd.read_parquet(source, columns=["trade_date", "close", "adj_factor"])
        sessions = pd.to_datetime(raw.pop("trade_date").astype(str), format="%Y%m%d")
        raw = raw.set_index(sessions).sort_index()
        jumps = event_factors(raw, events[symbol])
        covered = [jump for jump in jumps
                   if any(window["start"] <= jump.day <= window["end"] for window in windows)]
        counts = Counter()
        for row in classify_jumps(covered):
            counts[row.category] += 1
            if row.category == "explained" and not row.jump.stk_div:
                continue
            jump = row.jump
            details.append(f"{row.category} {symbol} {jump.day} k={jump.k:.17g}")
            if row.category == "unattributed":
                unmatched.add((symbol, jump.day))
            else:
                details[-1] += (f" stk_div={jump.stk_div:g} implied_cash={row.implied_cash:.12f}"
                                f" cash_div_tax={jump.cash_div_tax:.12f} abs_error={row.cash_error:.12f}")
        totals.update(counts)
        print(symbol, len(covered), *(counts[category] for category in CATEGORIES), sep=" | ")

        # Force all raw jumps visible for reconstruction. Use the same raw
        # history for enumeration and for the denominator's final factor.
        last_day = raw.index[-1].date().isoformat()
        all_visible = max([last_day, *(jump.signal_visible_at for jump in jumps)])
        constructed = adjust_asof(raw["close"], jumps, all_visible)
        expected = raw["close"] * raw["adj_factor"] / raw["adj_factor"].iloc[-1]
        error = (constructed / expected - 1).abs()
        location = error.idxmax()
        if error.loc[location] > worst[0]:
            worst = (float(error.loc[location]), symbol, location.date().isoformat())
        if symbol == "000333.SZ":
            midea = (raw["close"], jumps)

    for detail in details:
        print(detail)
    print(f"summary symbols={len(ledger['coverage'])} jumps={totals.total()} "
          + " ".join(f"{category}={totals[category]}" for category in CATEGORIES))
    error, symbol, date = worst
    print(f"max_sequence_relative_error={error:.17g} symbol={symbol} date={date}")
    if error > SEQUENCE_TOLERANCE or unmatched != EXPECTED_UNATTRIBUTED:
        return 2
    visibility_ok = midea is not None and _report_visibility(*midea)
    return 0 if (
        visibility_ok and len(ledger["coverage"]) == 32
        and totals.total() == 49 and totals["unexplained"] == 0
    ) else 2


if __name__ == "__main__":
    raise SystemExit(main())
