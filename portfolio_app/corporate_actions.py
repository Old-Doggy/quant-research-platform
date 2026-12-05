"""Read-only corporate-action snapshots and conservative session alignment."""

from bisect import bisect_right
from datetime import date
from hashlib import sha256
import json
import math
from pathlib import Path
import re

from portfolio_app.temporal_contracts import SessionCalendar, build_session_calendar


LEDGER_ROOT = Path(__file__).resolve().parents[1] / "runtime_io/corporate_actions"
FIELDS = ("ts_code", "ann_date", "div_proc", "record_date", "ex_date", "pay_date",
          "cash_div_tax", "stk_div", "base_share")
SYMBOL = re.compile(r"[0-9]{6}\.(?:SH|SZ|BJ)")


def ledger_directory(dataset_id, root=LEDGER_ROOT):
    if not isinstance(dataset_id, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", dataset_id):
        raise ValueError("invalid dataset_id")
    root = Path(root).resolve()
    directory = root / dataset_id
    if directory.resolve() != directory:
        raise ValueError("redirected ledger directory")
    return directory


def day_label(value, field="date"):
    if isinstance(value, str) and re.fullmatch(r"\d{8}|\d{4}-\d{2}-\d{2}", value):
        try:
            return date.fromisoformat(value).isoformat()
        except ValueError:
            pass
    raise ValueError(f"{field}: expected a valid trading date label")


def validate_event(event):
    result = {key: event.get(key) for key in FIELDS}
    if not isinstance(result["ts_code"], str) or not SYMBOL.fullmatch(result["ts_code"]):
        raise ValueError("ts_code: invalid symbol")
    if result["div_proc"] != "实施":
        raise ValueError("div_proc: expected an implemented event")
    result["ex_date"] = day_label(result["ex_date"], "ex_date")
    for field in ("ann_date", "record_date", "pay_date", "factor_first_seen"):
        value = event.get(field)
        result[field] = None if value in (None, "") else day_label(value, field)
    for field in ("cash_div_tax", "stk_div", "base_share"):
        value = result[field]
        if value is None and field == "base_share":
            continue
        try:
            number = float(value)
        except (ValueError, TypeError, OverflowError):
            raise ValueError(f"{field}: expected a finite, non-negative number") from None
        if isinstance(value, bool) or not math.isfinite(number) or number < 0:
            raise ValueError(f"{field}: expected a finite, non-negative number")
        result[field] = number
    if result["ann_date"] is None and result["factor_first_seen"] is not None:
        result["approximation"] = "factor_first_seen"
    return result


def available_at(event, calendar: SessionCalendar):
    """Return a date label, or None when a required bound cannot be proved."""
    event = validate_event(event)
    seen = event["factor_first_seen"]
    if not calendar.can_align or seen is None or not calendar.is_session(seen):
        return None
    announced = event["ann_date"] or seen
    if min(announced, event["ex_date"]) < calendar.sessions[0]:
        return None
    next_announcement = bisect_right(calendar.sessions, announced)
    next_factor = bisect_right(calendar.sessions, seen)
    eligible = max(next_announcement, next_factor)
    if eligible == len(calendar.sessions) or event["ex_date"] > calendar.sessions[-1]:
        return None
    return max(event["ex_date"], calendar.sessions[eligible])


def payload_bytes(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                       allow_nan=False) + "\n").encode("utf-8")


def read_symbol(directory, symbol, entry):
    if not SYMBOL.fullmatch(symbol):
        raise ValueError("invalid ledger symbol")
    path = directory / f"{symbol}.json"
    if path.resolve() != path:
        raise ValueError("redirected symbol payload")
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != entry["payload_sha256"]:
        raise ValueError(f"payload SHA-256 mismatch: {symbol}")
    payload = json.loads(raw)
    if payload["symbol"] != symbol or len(payload["events"]) != entry["row_count"]:
        raise ValueError(f"payload inventory mismatch: {symbol}")
    return payload


def load_ledger(dataset_id, *, root=LEDGER_ROOT):
    directory = ledger_directory(dataset_id, root)
    path = directory / "index.json"
    if path.resolve() != path:
        raise ValueError("redirected ledger index")
    index = json.loads(path.read_bytes())
    if index["dataset_id"] != dataset_id:
        raise ValueError("ledger dataset_id mismatch")
    calendar = None
    if index.get("calendar_sessions"):
        calendar = build_session_calendar(index["calendar_sessions"], calendar_id="cn_stock_exchange",
                                          market="cn_stock", timezone="Asia/Shanghai")
    events = []
    for symbol, entry in index["symbols"].items():
        if entry["status"] not in ("ok", "empty"):
            continue
        payload = read_symbol(directory, symbol, entry)
        for event in payload["events"]:
            validated = validate_event(event)
            if validated["ts_code"] != symbol or calendar is None:
                raise ValueError(f"invalid event inventory: {symbol}")
            if event["available_at"] != available_at(validated, calendar):
                raise ValueError(f"available_at mismatch: {symbol}")
            events.append(validated | {"available_at": event["available_at"]})
    return {**index, "events": events}


def events_between(ledger, start, end, *, symbol=None, as_of=None):
    """Query inclusive ex dates, optionally applying the verified knowledge date."""
    start, end = day_label(start, "start"), day_label(end, "end")
    if start > end:
        raise ValueError("start must be on or before end")
    if as_of is not None:
        as_of = day_label(as_of, "as_of")
    return [event for event in ledger["events"]
            if start <= event["ex_date"] <= end
            and (symbol is None or event["ts_code"] == symbol)
            and (as_of is None or event["available_at"] is not None and event["available_at"] <= as_of)]
