from datetime import datetime, timedelta, timezone
import json
import os

import pytest

from portfolio_app.market_update.storage import MarketStorage
from tools.market_maintenance import publish_snapshot, prune_backups


def test_retention_requires_both_cutoffs_and_preserves_pins(tmp_path, monkeypatch):
    storage = MarketStorage(tmp_path / 'market', tmp_path / 'runtime')
    monkeypatch.setenv('PORTFOLIO_STATE_DIR', str(tmp_path / 'state'))
    now = datetime(2026, 11, 27, tzinfo=timezone.utc)
    root = storage.runtime / 'backup'
    cases = {'a' * 32: 5, 'b' * 32: 40, 'c' * 32: 100, 'd' * 32: 150, 'e' * 32: 180}
    for job, age in cases.items():
        path = root / job
        path.mkdir(parents=True)
        stamp = (now - timedelta(days=age)).timestamp()
        os.utime(path, (stamp, stamp))
    (root / 'notes').mkdir()

    assert prune_backups(storage, days=90, recent=3, keep=['e' * 32], now=now) == ['d' * 32]
    assert (root / ('d' * 32)).is_dir()
    assert prune_backups(storage, days=90, recent=3, keep=['e' * 32], now=now, apply=True) == ['d' * 32]
    assert {entry.name for entry in root.iterdir()} == (set(cases) - {'d' * 32}) | {'notes'}


def test_backup_prune_refuses_registry_overlap(tmp_path, monkeypatch):
    storage = MarketStorage(tmp_path / 'market', tmp_path / 'state' / 'dataset_registry')
    monkeypatch.setenv('PORTFOLIO_STATE_DIR', str(tmp_path / 'state'))
    with pytest.raises(ValueError, match='protected'):
        prune_backups(storage, apply=True)
    assert not storage.runtime.exists()


def test_snapshot_uses_actual_qfq_inventory(tmp_path, monkeypatch):
    root = tmp_path / 'market'
    runtime = tmp_path / 'runtime'
    monkeypatch.setenv('PORTFOLIO_LOCAL_DATA_DIR', str(root))
    monkeypatch.setenv('PORTFOLIO_MARKET_UPDATE_DIR', str(runtime))
    monkeypatch.setenv('PORTFOLIO_STATE_DIR', str(tmp_path / 'state'))
    storage = MarketStorage(root, runtime)
    result = publish_snapshot(storage)
    assert result['freshness'] == 'empty' and result['latest_date'] is None
    assert result['eligible_count'] is None and result['excluded_count'] is None
    assert json.loads((runtime / 'audit' / 'latest.json').read_text(encoding='utf-8')) == result
    assert not root.exists()
