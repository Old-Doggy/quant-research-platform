"""Construct signal prices from raw factor jumps and ledger visibility dates."""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from math import fsum

import numpy as np
import pandas as pd

from portfolio_app.corporate_actions import day_label, validate_event


@dataclass(frozen=True)
class FactorJump:
    day: str
    k: float
    previous_close: float
    signal_visible_at: str
    event_effective_at: str | None = None
    proof_available_at: str | None = None
    approximation: str | None = None
    cash_div_tax: float | None = None
    stk_div: float | None = None


@dataclass(frozen=True)
class JumpClassification:
    jump: FactorJump
    category: str
    implied_cash: float | None = None
    cash_error: float | None = None


def _session_index(index: pd.Index) -> pd.DatetimeIndex:
    sessions = index if isinstance(index, pd.DatetimeIndex) else pd.DatetimeIndex(
        [day_label(str(value), "trade_date") for value in index],
    )
    if sessions.tz is not None or sessions.hasnans or not sessions.equals(sessions.normalize()):
        raise ValueError("trade_date must contain local session dates without times")
    if not sessions.is_monotonic_increasing or not sessions.is_unique:
        raise ValueError("trade_date must be strictly increasing")
    return sessions


def event_factors(raw_frame: pd.DataFrame, events: Iterable[Mapping]) -> list[FactorJump]:
    """Enumerate every factor change for one symbol in a date-indexed raw frame.

    Supply close and adj_factor on consecutive available raw bars, and verified
    ledger events for that symbol. Event dates match raw session labels.
    """
    sessions = _session_index(raw_frame.index)
    closes, factors = (raw_frame[column].to_numpy(dtype=float)
                       for column in ("close", "adj_factor"))
    if not all(np.isfinite(values).all() and (values > 0).all() for values in (closes, factors)):
        raise ValueError("close and adj_factor must be finite and positive")

    by_date = defaultdict(list)
    first_seen = None
    for source in events:
        event = validate_event(source)
        visible_at = event["ann_date"] or event["factor_first_seen"]
        by_date[event["ex_date"]].append((event, visible_at, source.get("available_at")))

    jumps = []
    for i in np.flatnonzero(factors[1:] != factors[:-1]) + 1:
        day = sessions[i].date().isoformat()
        k = float(factors[i - 1]) / float(factors[i])
        previous_close = float(closes[i - 1])
        matched = by_date.get(day)
        if not matched:
            jumps.append(FactorJump(day, k, previous_close, signal_visible_at=day))
            continue

        visible_dates = []
        proofs = []
        uses_approximation = False
        for event, visible_at, proof in matched:
            if visible_at is None:
                if first_seen is None:
                    first_seen = {}
                    for factor, session in zip(factors, sessions):
                        first_seen.setdefault(factor, session.date().isoformat())
                visible_at = first_seen[factors[i]]
            uses_approximation |= event["ann_date"] is None
            visible_dates.append(visible_at)
            if proof is not None:
                proofs.append(day_label(proof, "available_at"))
        jumps.append(FactorJump(
            day, k, previous_close,
            signal_visible_at=max(visible_dates),
            event_effective_at=day,
            proof_available_at=max(proofs) if len(proofs) == len(matched) else None,
            approximation="factor_first_seen" if uses_approximation else None,
            cash_div_tax=fsum(event["cash_div_tax"] for event, _, _ in matched),
            stk_div=fsum(event["stk_div"] for event, _, _ in matched),
        ))
    return jumps


def adjust_asof(raw_close: pd.Series, jumps: Iterable[FactorJump], asof: str) -> pd.Series:
    """Return a float Series on the input index prefix through the as-of date."""
    sessions = _session_index(raw_close.index)
    cutoff = day_label(asof, "asof")
    end = sessions.searchsorted(pd.Timestamp(cutoff), side="right")
    result = raw_close.iloc[:end].astype(float)
    visible = [jump for jump in jumps if jump.signal_visible_at <= cutoff]
    if not visible or not end:
        return result

    # By placing k on the last bar strictly before the jump, one suffix product
    # applies it to every earlier bar. Several events may share a slot.
    slots = sessions[:end].searchsorted(pd.DatetimeIndex([jump.day for jump in visible])) - 1
    multipliers = np.array([jump.k for jump in visible])
    active = slots >= 0
    steps = np.ones(end)
    np.multiply.at(steps, slots[active], multipliers[active])
    return result * np.cumprod(steps[::-1])[::-1]


def build_signal_series(raw_close: pd.Series, jumps: Iterable[FactorJump]) -> pd.Series:
    """Chain daily gross returns using the factor visible on each jump day.

    Pass the symbol's raw session history before aligning portfolio dates.
    The first observation anchors the signal to its raw close.
    """
    sessions = _session_index(raw_close.index)
    closes = raw_close.to_numpy(dtype=float)
    if not np.isfinite(closes).all() or (closes <= 0).any():
        raise ValueError("close must be finite and positive")
    if not len(closes):
        return raw_close.astype(float)

    gross = np.ones(len(closes))
    gross[1:] = closes[1:] / closes[:-1]
    visible = [jump for jump in jumps if jump.signal_visible_at <= jump.day]
    positions = sessions.get_indexer(pd.DatetimeIndex([jump.day for jump in visible]))
    corrected = set()
    for pos, jump in zip(positions, visible, strict=True):
        if pos <= 0:
            continue
        if pos in corrected:
            raise ValueError(f"duplicate factor jump on {jump.day}")
        if not np.isfinite(jump.k) or jump.k <= 0:
            raise ValueError(f"invalid factor multiplier on {jump.day}")
        corrected.add(pos)
        gross[pos] /= jump.k
    return pd.Series(closes[0] * np.cumprod(gross), index=raw_close.index, name=raw_close.name)


def classify_jumps(jumps: Iterable[FactorJump]) -> list[JumpClassification]:
    """Audit cash in yuan per pre-event share, leaving raw multipliers intact."""
    classifications = []
    for jump in jumps:
        if jump.cash_div_tax is None:
            classifications.append(JumpClassification(jump, "unattributed"))
            continue
        implied_cash = jump.previous_close * (1 - (1 + jump.stk_div) * jump.k)
        error = abs(implied_cash - jump.cash_div_tax)
        if error <= 0.02:
            category = "explained"
        elif error <= 0.10:
            category = "explained_rounding"
        else:
            category = "unexplained"
        classifications.append(JumpClassification(jump, category, implied_cash, error))
    return classifications
