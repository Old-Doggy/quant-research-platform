"""Fetch Tushare corporate actions and cross-check them against local raw prices."""

import argparse
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd

from portfolio_app.corporate_actions import (
    FIELDS, LEDGER_ROOT, SYMBOL, available_at, day_label, ledger_directory,
    payload_bytes, read_symbol, validate_event,
)
from portfolio_app.market_update.providers.tushare import (
    TOKEN_ENV, TOKEN_FILE_ENV, TushareProvider, read_tushare_token,
)
from portfolio_app.market_update.storage import MarketStorage, atomic_json
from portfolio_app.temporal_contracts import build_session_calendar


ROOT = Path(__file__).resolve().parents[1]
RUN_IDS = ("run-real-portfolio-30", "run-factor-strategy", "run-real-portfolio")
FIELDS_PARAM = ",".join(FIELDS)
MIN_MATCH = .8


class FetchFailure(ValueError):
    """A reason code safe to report without the upstream response."""


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def windows_for_runs(root):
    windows = defaultdict(set)
    for run_id in RUN_IDS:
        result = json.loads((root / run_id / "result.json").read_bytes())
        inputs = result["baseline"]["inputs"]
        sessions = inputs["sessions"]
        for symbol in inputs["symbols"]:
            windows[symbol].add((day_label(min(sessions)), day_label(max(sessions))))
    return {symbol: sorted(windows[symbol]) for symbol in sorted(windows)}


def create_source():
    try:
        token = read_tushare_token()
    except (OSError, UnicodeError):
        raise FetchFailure("token_unreadable") from None
    if not token:
        raise FetchFailure("missing_token")
    source = "env" if os.environ.get(TOKEN_ENV, "").strip() else (
        "file" if os.environ.get(TOKEN_FILE_ENV) else "default"
    )
    import tushare
    client = tushare.pro_api(token)
    return DividendSource(client), source


class DividendSource:
    def __init__(self, client):
        self.client = client
        self.provider = TushareProvider(client=client)

    def dividend(self, **request):
        return self.client.dividend(**request)

    def trading_days(self, start, end):
        return self.provider.trading_days(start, end)


def request_failure(exc):
    # Inspect upstream messages only to classify them. Never serialize them.
    message = str(exc).lower()
    if any(word in message for word in ("频率", "限流", "每分钟", "每天最多", "配额", "quota", "rate limit", "429")):
        return "quota_or_rate_limit"
    if any(word in message for word in ("权限", "积分", "permission", "forbidden", "403")):
        return "permission_denied"
    if any(word in message for word in ("token", "401", "unauthorized")):
        return "token_rejected"
    return "network_or_provider_error"


def in_windows(day, windows):
    return any(start <= day <= end for start, end in windows)


def fetch_events(client, symbol, request, windows):
    try:
        frame = client.dividend(**request)
    except Exception as exc:
        raise FetchFailure(request_failure(exc)) from None
    if not isinstance(frame, pd.DataFrame) or (not frame.empty and not set(FIELDS) <= set(frame.columns)):
        raise FetchFailure("invalid_dividend_schema")
    if len(frame) >= 1000:
        raise FetchFailure("possible_dividend_truncation")
    events = {}
    for original in frame.to_dict("records"):
        if original.get("ts_code") != symbol:
            raise FetchFailure("dividend_symbol_mismatch")
        if original.get("div_proc") != "实施":
            continue
        row = {field: None if pd.isna(original[field]) or original[field] == "" else original[field] for field in FIELDS}
        try:
            ex_date = day_label(row["ex_date"], "ex_date")
            if in_windows(ex_date, windows):
                event = validate_event(row)
                events[payload_bytes(event)] = event
        except ValueError as exc:
            raise FetchFailure("invalid_dividend_field:" + str(exc).split(":", 1)[0]) from None
    return sorted(events.values(), key=lambda row: (row["ex_date"], payload_bytes(row))), len(frame)


def read_raw(path, symbol, windows):
    try:
        frame = pd.read_parquet(path, columns=["trade_date", "adj_factor"])
        bars = sorted((day_label(value.isoformat()[:10] if isinstance(value, date) else str(value), "trade_date"),
                       float(factor)) for value, factor in frame.itertuples(index=False, name=None))
    except (OSError, ValueError, TypeError, KeyError):
        raise FetchFailure("raw_factor_unavailable") from None
    if not bars or len({day for day, _ in bars}) != len(bars):
        raise FetchFailure("raw_empty_or_duplicate_dates")
    if any(not math.isfinite(factor) or factor <= 0 for _, factor in bars):
        raise FetchFailure("raw_invalid_factor")
    if bars[0][0] >= min(start for start, _ in windows) or bars[-1][0] < max(end for _, end in windows):
        raise FetchFailure("raw_range_incomplete")

    first = {}
    changes = {}
    previous = None
    for day, value in bars:
        first.setdefault(value, day)
        if previous is not None and previous != value and in_windows(day, windows):
            changes[day] = {"symbol": symbol, "date": day, "before": previous, "after": value}
        previous = value
    return first, changes


def trading_calendar(client, index, events, windows):
    earliest = min([start for start, _ in windows] + [
        event[key] for event in events for key in ("ann_date", "factor_first_seen") if event[key]
    ])
    latest = max([end for _, end in windows] + [
        event[key] for event in events for key in ("ann_date", "factor_first_seen") if event[key]
    ])
    start = (date.fromisoformat(earliest) - timedelta(days=7)).isoformat()
    end = (date.fromisoformat(latest) + timedelta(days=30)).isoformat()
    previous = index.get("calendar_request")
    if previous and previous["start"] <= start and previous["end"] >= end:
        days = index["calendar_sessions"]
    else:
        start = min(start, previous["start"]) if previous else start
        end = max(end, previous["end"]) if previous else end
        try:
            days = [day_label(value) for value in client.trading_days(start.replace("-", ""), end.replace("-", ""))]
        except Exception:
            raise FetchFailure("calendar_unavailable") from None
        if not days or days[-1] <= latest:
            raise FetchFailure("calendar_no_following_session")
        index["calendar_request"] = {"source": "Tushare trade_cal (SSE)", "start": start, "end": end}
        index["calendar_sessions"] = days
    try:
        return build_session_calendar(days, calendar_id="cn_stock_exchange",
                                      market="cn_stock", timezone="Asia/Shanghai")
    except ValueError:
        raise FetchFailure("calendar_invalid") from None


def cross_check(payloads):
    changes = supported = 0
    unexplained = []
    unsupported = []
    for payload in payloads.values():
        rows = payload["factor_change_dates"]
        events = payload["events"]
        ex_dates = {event["ex_date"] for event in events}
        change_days = {row["date"] for row in rows}
        changes += len(rows)
        supported += len(change_days & ex_dates)
        unexplained.extend(row for row in rows if row["date"] not in ex_dates)
        unsupported.extend({"symbol": event["ts_code"], "ex_date": event["ex_date"], "ann_date": event["ann_date"]}
                           for event in events if event["ex_date"] not in change_days)
    return {"jump_count": changes, "matched": supported, "match_rate": supported / changes if changes else None,
            "unexplained": unexplained, "unsupported_events": unsupported}


def fetch_dataset(dataset_id, *, windows, data_root, root=LEDGER_ROOT, source_factory=create_source, force=False):
    directory = ledger_directory(dataset_id, root)
    if not windows or any(not SYMBOL.fullmatch(symbol) for symbol in windows):
        raise ValueError("invalid symbol inventory")
    coverage = {symbol: [{"start": day_label(start), "end": day_label(end)} for start, end in periods]
                for symbol, periods in windows.items()}
    if any(not periods or any(period["start"] > period["end"] for period in periods)
           for periods in coverage.values()):
        raise ValueError("invalid coverage range")
    # Reuse the project's file lock and atomic JSON publication. No market paths are written.
    with MarketStorage(Path(data_root), directory).lock(recover=False):
        return fetch_locked(dataset_id, directory, coverage, Path(data_root), source_factory, force)


def fetch_locked(dataset_id, directory, coverage, data_root, source_factory, force):
    path = directory / "index.json"
    if path.resolve() != path:
        raise ValueError("redirected ledger index")
    old = json.loads(path.read_bytes()) if path.is_file() else {}
    if old and old["coverage"] != coverage:
        raise ValueError("dataset scope changed; use a new dataset_id")
    index = {"dataset_id": dataset_id, "source": "tushare.dividend", "coverage": coverage,
             "retrieved_at": utc_now(), "symbols": {}, "status": "unavailable"}
    for key in ("calendar_request", "calendar_sessions"):
        if key in old:
            index[key] = old[key]
    payloads = {}
    if not force:
        for symbol, entry in old.get("symbols", {}).items():
            if entry["status"] not in ("ok", "empty"):
                continue
            try:
                payloads[symbol] = read_symbol(directory, symbol, entry)
            except (OSError, ValueError, KeyError, TypeError):
                continue
            index["symbols"][symbol] = entry
        if old.get("status") in ("ok", "below_match_threshold") and payloads.keys() == coverage.keys():
            return old

    client = None
    stop = None
    for symbol, periods in coverage.items():
        if symbol in payloads:
            continue
        request = {"ts_code": symbol, "fields": FIELDS_PARAM}
        entry = {"coverage": periods, "request": request, "status": "unavailable",
                 "row_count": None, "payload_sha256": None, "token_source": None}
        index["symbols"][symbol] = entry
        if stop:
            entry["reason"] = "not_attempted_after_stop"
            continue
        windows = [(period["start"], period["end"]) for period in periods]
        try:
            if client is None:
                try:
                    client, token_source = source_factory()
                except FetchFailure:
                    raise
                except Exception as exc:
                    raise FetchFailure(request_failure(exc)) from None
            entry["token_source"] = token_source
            events, vendor_rows = fetch_events(client, symbol, request, windows)
            first, changes = read_raw(data_root / "daily_raw_merged" / f"{symbol}.parquet", symbol, windows)
            for event in events:
                change = changes.get(event["ex_date"])
                if change:
                    event["factor_first_seen"] = first[change["after"]]
                event.update(validate_event(event))
            calendar = trading_calendar(client, index, events, windows) if events else None
            for event in events:
                event["available_at"] = available_at(event, calendar)
            payload = {"symbol": symbol, "events": events, "factor_change_dates": list(changes.values())}
            target = directory / f"{symbol}.json"
            if target.resolve() != target:
                raise FetchFailure("redirected_payload")
            atomic_json(target, payload)
            payloads[symbol] = payload
            entry.update(status="ok" if events else "empty", row_count=len(events), vendor_rows=vendor_rows,
                         payload_sha256=sha256(target.read_bytes()).hexdigest(), retrieved_at=utc_now())
        except FetchFailure as exc:
            entry["reason"] = stop = str(exc)
        index["cross_check"] = cross_check(payloads)
        atomic_json(path, index)
    check = index["cross_check"] = cross_check(payloads)
    if not stop:
        index["status"] = "below_match_threshold" if check["match_rate"] is not None and check["match_rate"] < MIN_MATCH else "ok"
    else:
        index["reason"] = stop
    atomic_json(path, index)
    return index


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset-id", required=True)
    parser.add_argument("--symbols", nargs="+", help="Subset of the archived symbols, comma or space separated")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    windows = windows_for_runs(ROOT / "runtime_io/web_runs")
    if args.symbols:
        selected = {part.strip().upper() for chunk in args.symbols for part in chunk.split(",") if part.strip()}
        if not selected or selected - windows.keys():
            parser.error("--symbols must select from the three archived universes")
        windows = {symbol: periods for symbol, periods in windows.items() if symbol in selected}
    directory = ledger_directory(args.dataset_id)
    if args.dry_run:
        print(json.dumps({"dataset_id": args.dataset_id, "directory": str(directory),
                          "symbols": windows, "count": len(windows), "force": args.force}, ensure_ascii=False, indent=2))
        return 0
    index = fetch_dataset(args.dataset_id, windows=windows, data_root=ROOT / "data", force=args.force)
    print("symbol | events | coverage | status")
    for symbol, entry in index["symbols"].items():
        periods = ", ".join(f"{p['start']}..{p['end']}" for p in entry["coverage"])
        print(symbol, entry["row_count"] if entry["row_count"] is not None else "-", periods,
              entry["status"], entry.get("reason", ""), sep=" | ")
    print("summary", {status: sum(row["status"] == status for row in index["symbols"].values())
                      for status in ("ok", "empty", "unavailable")})
    print("cross_check", json.dumps(index["cross_check"], ensure_ascii=False))
    print("index", directory / "index.json", "| status", index["status"])
    return 0 if index["status"] == "ok" else 2


if __name__ == "__main__":
    raise SystemExit(main())
