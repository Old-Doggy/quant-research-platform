import json
import subprocess
import sys

import pandas as pd
import pytest

from portfolio_app.corporate_actions import available_at, events_between, load_ledger, validate_event
from portfolio_app.temporal_contracts import build_session_calendar
from tools.fetch_corporate_actions import fetch_dataset


SYMBOL = "000333.SZ"
EVENT = dict(ts_code=SYMBOL, ann_date="2026-11-26", div_proc="实施", record_date="2026-11-27",
             ex_date="2026-11-30", pay_date="2026-12-02", cash_div_tax=0.30, stk_div=0.0,
             base_share=100, factor_first_seen="2026-11-30")
SESSIONS = ("2026-11-25", "2026-11-26", "2026-11-27", "2026-11-30",
            "2026-12-01", "2026-12-02", "2026-12-03")


@pytest.mark.parametrize(("change", "message"), [
    ({"ex_date": None}, "ex_date"),
    ({"cash_div_tax": -0.1}, "cash_div_tax"),
    ({"stk_div": "invalid"}, "stk_div"),
])
def test_required_fields_fail_closed(change, message):
    with pytest.raises(ValueError, match=message):
        validate_event(EVENT | change)


@pytest.mark.parametrize(("change", "expected"), [
    ({"factor_first_seen": "2026-11-27"}, "2026-11-30"),
    ({"ann_date": None}, "2026-12-01"),
    ({"ann_date": "2026-12-02"}, "2026-12-03"),
    ({"ann_date": "2026-11-25", "factor_first_seen": "2026-12-01"}, "2026-12-02"),
])
def test_available_at_uses_latest_calendar_bound(change, expected):
    calendar = build_session_calendar(SESSIONS, calendar_id="cn_stock_exchange",
                                      market="cn_stock", timezone="Asia/Shanghai")
    event = validate_event(EVENT | change)
    assert available_at(event, calendar) == expected
    assert event.get("approximation") == ("factor_first_seen" if change.get("ann_date", "present") is None else None)


class FakeSource:
    def __init__(self):
        self.calls = []

    def dividend(self, **request):
        self.calls.append(request)
        return pd.DataFrame([{key: value for key, value in EVENT.items() if key != "factor_first_seen"}])

    def trading_days(self, start, end):
        return [day.replace("-", "") for day in SESSIONS if start <= day.replace("-", "") <= end]


def raw_fixture(root):
    folder = root / "daily_raw_merged"
    folder.mkdir(parents=True)
    pd.DataFrame({"trade_date": ["20261125", "20261126", "20261127", "20261130", "20261201", "20261202"],
                  "adj_factor": [5.8, 5.9213, 5.9213, 5.952, 5.952, 5.952]}).to_parquet(folder / f"{SYMBOL}.parquet")


def test_idempotent_fetch_resume_and_force_preserve_payload_hash(tmp_path):
    data_root = tmp_path / "market"
    raw_fixture(data_root)
    client = FakeSource()
    root = tmp_path / "ledger"
    kwargs = {"windows": {SYMBOL: [("2026-11-26", "2026-12-02")]}, "data_root": data_root,
              "root": root, "source_factory": lambda: (client, "file")}
    first = fetch_dataset("sample", **kwargs)
    first_hash = first["symbols"][SYMBOL]["payload_sha256"]
    assert len(client.calls) == 1
    index_before = (root / "sample" / "index.json").read_bytes()
    resumed = fetch_dataset("sample", **kwargs)
    assert resumed["symbols"][SYMBOL]["payload_sha256"] == first_hash
    assert (root / "sample" / "index.json").read_bytes() == index_before
    assert len(client.calls) == 1
    forced = fetch_dataset("sample", force=True, **kwargs)
    assert forced["symbols"][SYMBOL]["payload_sha256"] == first_hash
    assert len(client.calls) == 2
    assert sorted(p.name for p in (root / "sample").glob("*.json")) == [f"{SYMBOL}.json", "index.json"]
    assert forced == json.loads((root / "sample" / "index.json").read_bytes())
    ledger = load_ledger("sample", root=root)
    assert events_between(ledger, "2026-11-30", "2026-11-30", as_of="2026-11-30") == []
    assert len(events_between(ledger, "2026-11-30", "2026-11-30", as_of="2026-12-01")) == 1
    assert forced["cross_check"]["unexplained"] == [
        {"symbol": SYMBOL, "date": "2026-11-26", "before": 5.8, "after": 5.9213}
    ]


def test_unavailable_stops_later_symbols_without_saving_vendor_error(tmp_path):
    client = FakeSource()

    def denied(**request):
        client.calls.append(request)
        raise RuntimeError("没有访问该接口的权限 private-credential")

    client.dividend = denied
    index = fetch_dataset("sample", root=tmp_path, data_root=tmp_path / "market",
                          windows={symbol: [("2026-11-26", "2026-12-02")]
                                   for symbol in (SYMBOL, "000651.SZ")},
                          source_factory=lambda: (client, "env"))
    assert len(client.calls) == 1
    assert index["symbols"][SYMBOL]["reason"] == "permission_denied"
    assert index["symbols"]["000651.SZ"]["reason"] == "not_attempted_after_stop"
    assert "private-credential" not in (tmp_path / "sample/index.json").read_text(encoding="utf-8")


def test_import_does_not_use_socket():
    subprocess.run([sys.executable, "-B", "-c", """
import socket
import sys
from unittest.mock import patch
with patch.object(socket, 'socket', side_effect=AssertionError('socket used')) as create:
    import portfolio_app.corporate_actions
    create.assert_not_called()
assert 'tushare' not in sys.modules
"""], check=True)
