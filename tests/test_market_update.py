import json

import pandas as pd
import pytest

from portfolio_app.market_update.normalize import normalize, symbol_code
from portfolio_app.market_update.service import MarketUpdater, UpdateRequest
from portfolio_app.market_update.storage import MarketStorage, UpdateBusy


def bars(symbol='000001.SZ', dates=('2024-01-02',), closes=(10,)):
    return pd.DataFrame([
        dict(ts_code=symbol, trade_date=day, open=close, high=close + 1, low=close - 1,
             close=close, pre_close=close, change=0, pct_chg=0, vol=100, amount=1)
        for day, close in zip(dates, closes, strict=True)
    ])


@pytest.fixture
def storage(tmp_path):
    return MarketStorage(tmp_path / 'data', tmp_path / 'runtime')


class FakeProvider:
    name = 'fake'
    requires_token = False
    capabilities = frozenset({'stock_basic'})

    def stock_basic(self):
        return pd.DataFrame({'ts_code': ['600000.SH', '430047']})


def test_normalize_canonical_dates_and_reject_invalid_bars():
    frame = bars('000001', ('20240103', '2024-01-02'), (10, 11)).assign(extra=42)
    result = normalize(frame, 'qfq')
    assert result.trade_date.tolist() == ['20240102', '20240103']
    assert result.ts_code.tolist() == ['000001.SZ', '000001.SZ']
    assert result.extra.tolist() == [42, 42]
    assert [symbol_code(n) for n in ['900001', '300001', '830047', '430047']] == [
        '900001.SH', '300001.SZ', '830047.BJ', '430047.BJ',
    ]
    with pytest.raises(ValueError, match='OHLC'):
        normalize(frame.assign(high=0), 'qfq')
    with pytest.raises(ValueError, match='主键重复'):
        normalize(pd.concat([frame, frame]), 'qfq')
    with pytest.raises(ValueError):
        normalize(frame.assign(trade_date='20240230'), 'qfq')


def test_daily_cutoff_excludes_live_session():
    from datetime import datetime

    from portfolio_app.market_update.service import latest_completed_day

    assert latest_completed_day(datetime(2026, 11, 25, 12, 59)) == '20261124'
    assert latest_completed_day(datetime(2026, 11, 25, 15, 1)) == '20261125'


def test_scheduled_window_uses_market_calendar_and_limits_lookback():
    from datetime import datetime

    from tools.run_market_update_daily import daily_window

    class Calendar:
        def trading_days(self, start, end):
            assert (start, end) == ('20261113', '20261126')
            return ['20261125', '20261126']

    assert daily_window(datetime(2026, 11, 27, 9), Calendar()) == ('20261113', '20261126')
    with pytest.raises(ValueError, match='已收盘'):
        daily_window(datetime(2026, 11, 27, 9), Calendar(), '20261127')


def test_publish_validation_backup_and_manifest(storage):
    symbol = '000001.SZ'
    storage.publish('a' * 32, symbol, {'qfq': bars()})
    original = storage.path('qfq', symbol).read_bytes()
    with pytest.raises(ValueError):
        storage.publish('b' * 32, symbol, {'qfq': bars(dates=('20240103',))})
    assert storage.path('qfq', symbol).read_bytes() == original
    assert (storage.stage_dir('b' * 32) / 'qfq' / f'{symbol}.parquet').exists()
    storage.publish('b' * 32, symbol, {'qfq': bars(dates=('20240102', '20240103'), closes=(10, 11))})
    backup = storage.runtime / 'backup' / ('b' * 32) / 'qfq' / f'{symbol}.parquet'
    assert backup.read_bytes() == original
    assert storage.read('qfq', symbol).trade_date.tolist() == ['20240102', '20240103']
    job = {'job_id': 'b' * 32, 'state': 'succeeded'}
    storage.save(job)
    assert storage.get(job['job_id']) == job


def test_atomic_pair_failure_rolls_back(storage, monkeypatch):
    import os

    symbol = '000001.SZ'
    storage.publish('a' * 32, symbol, {'raw': bars(), 'qfq': bars()})
    before = {mode: storage.path(mode, symbol).read_bytes() for mode in ('raw', 'qfq')}
    replace = os.replace

    def fail_qfq(source, target):
        if target == storage.path('qfq', symbol):
            raise OSError('blocked destination')
        return replace(source, target)

    monkeypatch.setattr(os, 'replace', fail_qfq)
    with pytest.raises(OSError, match='blocked destination'):
        storage.publish('b' * 32, symbol, {'raw': bars(closes=(11,)), 'qfq': bars(closes=(11,))})
    assert {mode: storage.path(mode, symbol).read_bytes() for mode in before} == before


def test_legacy_schema_is_preserved_and_restore_is_exact(storage, monkeypatch):
    import hashlib

    symbol = '000001.SZ'
    target = storage.path('qfq', symbol)
    target.parent.mkdir(parents=True)
    original = bars(dates=('20240102',)).assign(**{f'extra_{i}': i for i in range(25)})
    original.to_parquet(target, index=False, compression=None)
    before = target.read_bytes()

    updated = bars(dates=('20240102', '20240103'), closes=(12, 13)).assign(vol=200)
    storage.publish('b' * 32, symbol, {'qfq': updated})
    actual = storage.read('qfq', symbol)
    assert len(actual.columns) == 36
    assert actual.columns.tolist() == original.columns.tolist()
    assert actual.close.tolist() == [12, 13]
    assert actual.vol.tolist() == [200, 200]

    backup = storage.runtime / 'backup' / ('b' * 32) / 'qfq' / target.name
    assert backup.read_bytes() == before
    displaced = target.read_bytes()
    with monkeypatch.context() as patch:
        def forbid_reencoding(*args, **kwargs):
            pytest.fail('restore must copy the parquet bytes')

        patch.setattr(pd, 'read_parquet', forbid_reencoding)
        restored = storage.restore_backup('b' * 32, symbol, 'qfq')
    assert hashlib.sha256(target.read_bytes()).digest() == hashlib.sha256(before).digest()
    assert target.read_bytes() == before
    assert storage.read('qfq', symbol).columns.tolist() == original.columns.tolist()
    assert (storage.runtime / 'backup' / restored / 'qfq' / target.name).read_bytes() == displaced


@pytest.mark.parametrize('width', [25, 28, 32])
def test_daily_schema_migration_preserves_original_values(storage, width):
    from portfolio_app.market_update.schema_migration import QFQ_COLUMNS, migrate_daily_schema

    symbol = '000001.SZ'
    original = bars(dates=('20240102', '20240103'), closes=(10, 11))
    original = original.assign(**{column: 1.25 for column in QFQ_COLUMNS[len(original.columns):width]})
    before = {}
    for mode in ('raw', 'qfq'):
        target = storage.path(mode, symbol)
        target.parent.mkdir(parents=True)
        original.to_parquet(target, index=False)
        before[mode] = target.read_bytes()
    factors = storage.data_root / 'market_adjustment_factors' / f'{symbol}.parquet'
    factors.parent.mkdir()
    original[['trade_date']].assign(adj_factor=[2.0, 3.0]).to_parquet(factors, index=False)

    report = migrate_daily_schema(storage, latest_date='20240103')
    assert [item['state'] for item in report['files']] == ['migrated', 'migrated']
    for mode in ('raw', 'qfq'):
        actual = storage.read(mode, symbol)
        expected = (*QFQ_COLUMNS, 'adj_factor') if mode == 'raw' else QFQ_COLUMNS
        assert tuple(actual.columns) == expected
        pd.testing.assert_frame_equal(actual[original.columns], original)
        assert actual[list(QFQ_COLUMNS[width:])].isna().all().all()
        backup = storage.runtime / 'backup' / report['job_id'] / mode / f'{symbol}.parquet'
        assert backup.read_bytes() == before[mode]
    assert storage.read('raw', symbol).adj_factor.tolist() == [2.0, 3.0]


def test_schema_migration_excludes_invalid_history(storage):
    from portfolio_app.market_update.schema_migration import migrate_daily_schema, schema_exclusions

    target = storage.path('qfq', '000001.SZ')
    target.parent.mkdir(parents=True)
    bars(dates=('20240102', '20240102'), closes=(10, 11)).to_parquet(target, index=False)
    before = target.read_bytes()
    report = migrate_daily_schema(storage, latest_date='20240103')
    assert schema_exclusions(storage) == report['files']
    assert '主键重复' in report['files'][0]['reason']
    assert target.read_bytes() == before


def test_process_interruption_is_recovered_under_next_lock(storage, monkeypatch):
    import os

    symbol = '000001.SZ'
    storage.publish('a' * 32, symbol, {'raw': bars(), 'qfq': bars()})
    before = storage.path('raw', symbol).read_bytes()
    replace = os.replace

    def interrupt(source, target):
        if target == storage.path('qfq', symbol):
            raise KeyboardInterrupt
        return replace(source, target)

    with pytest.raises(KeyboardInterrupt), monkeypatch.context() as patch:
        patch.setattr(os, 'replace', interrupt)
        storage.publish('b' * 32, symbol, {'raw': bars(closes=(11,)), 'qfq': bars(closes=(11,))})
    assert storage.path('raw', symbol).read_bytes() != before
    assert (storage.stage_dir('b' * 32) / f'pending-{symbol}.json').is_file()
    with storage.lock():
        assert storage.path('raw', symbol).read_bytes() == before
    assert not (storage.stage_dir('b' * 32) / 'pending.json').exists()
    assert not list(storage.stage_dir('b' * 32).glob('pending-*.json'))


def test_single_instance_lock_and_universes(storage, tmp_path):
    with storage.lock():
        with pytest.raises(UpdateBusy):
            with storage.lock():
                pytest.fail('second lock unexpectedly acquired')
    with storage.lock():
        pass
    storage.publish('a' * 32, '000001.SZ', {'qfq': bars()})
    watchlist = tmp_path / 'watchlist.json'
    watchlist.write_text(json.dumps({'symbols': ['600000.SH']}), encoding='utf-8')
    weights = storage.data_root / 'index_weights' / 'weight_000300.SH.parquet'
    weights.parent.mkdir()
    pd.DataFrame({'con_code': ['000001.SZ', '000002.SZ'], 'trade_date': ['20250630', '20250701'],
                  'weight': [.5, .6]}).to_parquet(weights)
    updater = MarketUpdater(storage, watchlist)
    assert updater.symbols(UpdateRequest(universe='existing')) == ['000001.SZ']
    assert updater.symbols(UpdateRequest(), FakeProvider()) == ['000001.SZ', '430047.BJ', '600000.SH']
    assert updater.symbols(UpdateRequest(universe='csi300')) == ['000001.SZ']
    assert updater.symbols(UpdateRequest(universe='tracking')) == ['000001.SZ', '600000.SH']
    assert updater.symbols(UpdateRequest(universe='watchlist')) == ['600000.SH']


def test_dry_run_counts_parquet_end_dates_without_writes(storage, tmp_path, monkeypatch, capsys):
    from tools.update_market import main

    first = storage.path('qfq', '000001.SZ')
    first.parent.mkdir(parents=True)
    pd.DataFrame({'trade_date': ['20240104', '20240102']}).to_parquet(first, row_group_size=1)
    second = storage.path('qfq', '000002.SZ')
    pd.DataFrame({'trade_date': ['20240105']}).to_parquet(second, write_statistics=False)
    storage.path('qfq', '000003.SZ').write_bytes(b'invalid parquet')

    def forbid_network():
        pytest.fail('dry-run must not instantiate providers')

    updater = MarketUpdater(storage, tmp_path / 'watchlist', {'akshare': forbid_network})
    monkeypatch.delenv('TUSHARE_TOKEN', raising=False)
    args = ['--source', 'auto', '--universe', 'all', '--mode', 'incremental', '--end', '20240105', '--dry-run']
    assert main(args, updater=updater) == 0
    result = json.loads(capsys.readouterr().out)
    assert result['local_candidates'] == 3
    assert result['latest_date_distribution'] == {'20240104': 1, '20240105': 1}
    assert result['unknown_latest_date'] == 1
    assert result['provider_catalog_checked'] is False
    assert result['request_estimate']['provider'] == 'akshare'
    assert result['request_estimate']['requests'] == 3
    assert not storage.runtime.exists()


class FakeTushare(FakeProvider):
    name = 'tushare'
    capabilities = frozenset({'stock_basic', 'bulk_daily', 'adj_factor'})
    dates = ('20240102', '20240103', '20240104')
    symbols = ('000001.SZ', '000002.SZ', '600000.SH')

    def __init__(self):
        self.calls = []
        self.calendar_calls = []
        self.fail_dates = set()

    def stock_basic(self):
        return pd.DataFrame({'ts_code': self.symbols})

    def trading_days(self, start, end):
        self.calendar_calls.append((start, end))
        return [day for day in self.dates if start <= day <= end]

    def bulk_daily(self, trade_date):
        self.calls.append(trade_date)
        if trade_date in self.fail_dates:
            from portfolio_app.market_update.providers.base import ProviderError
            raise ProviderError('日期请求失败')
        close = {'20240102': 10, '20240103': 11, '20240104': 6}[trade_date]
        return pd.concat([bars(symbol, (trade_date,), (close,)) for symbol in self.symbols])

    def bulk_adj_factor(self, trade_date):
        return pd.DataFrame({'ts_code': self.symbols, 'trade_date': trade_date,
                             'adj_factor': [2 if trade_date == '20240104' else 1, 1, 1]})


def test_tushare_backfill_incremental_rebuild_and_append(storage, tmp_path):
    provider = FakeTushare()
    updater = MarketUpdater(storage, tmp_path / 'watchlist', {'tushare': lambda: provider})
    backfill = UpdateRequest(source='tushare', mode='backfill', start='20240102', end='20240103')
    assert updater.run(backfill)['updated_symbols'] == 3
    untouched = storage.read('qfq', '000002.SZ').close.tolist()
    incremental = UpdateRequest(source='tushare', end='20240104')
    job = updater.run(incremental)
    assert (job['state'], job['done'], job['total']) == ('succeeded', 3, 3)
    assert provider.calls == list(provider.dates)
    for symbol in provider.symbols:
        raw, qfq = (storage.read(mode, symbol) for mode in ('raw', 'qfq'))
        expected_close = (raw.close * raw.adj_factor / raw.adj_factor.iloc[-1]).rename('close')
        pd.testing.assert_series_equal(qfq.close, expected_close)
    assert storage.read('qfq', '000001.SZ').close.tolist() == [5, 5.5, 6]
    assert storage.read('qfq', '000002.SZ').close.tolist() == [*untouched, 6]
    no_change = updater.run(incremental)
    assert (no_change['state'], no_change['updated_symbols'], no_change['latest_date']) == ('succeeded', 0, '20240104')
    assert provider.calls == list(provider.dates)


def test_tushare_resumes_failed_dates_without_refetching_successes(storage, tmp_path):
    provider = FakeTushare()
    updater = MarketUpdater(storage, tmp_path / 'watchlist', {'tushare': lambda: provider})
    request = UpdateRequest(source='tushare', mode='backfill', start='20240102', end='20240104')
    provider.fail_dates.add('20240103')
    first = updater.run(request)
    assert first['state'] == 'failed'
    assert first['bulk']['failed_dates'] == {'20240103': '日期请求失败'}
    assert not list(storage.data_root.glob('**/*.parquet'))
    provider.fail_dates.clear()
    second = updater.run(request)
    assert (second['job_id'], second['state'], second['done']) == (first['job_id'], 'succeeded', 3)
    assert provider.calls == ['20240102', '20240103', '20240104', '20240103']
    assert second['bulk']['failed_dates'] == {}


def test_tushare_uses_legacy_local_factors_and_only_fetches_incremental_days(storage, tmp_path, capsys):
    from tools.update_market import main

    provider = FakeTushare()
    updater = MarketUpdater(storage, tmp_path / 'watchlist', {'tushare': lambda: provider})
    symbol = '000001.SZ'
    extra = {f'extra_{i}': i for i in range(24)}
    legacy = {
        'raw': bars(dates=('20240102',)).assign(pe=16, **extra),
        'qfq': bars(dates=('20240102', '20240103'), closes=(10, 11)).assign(qfq_extra=2, **extra),
    }
    for mode, frame in legacy.items():
        target = storage.path(mode, symbol)
        target.parent.mkdir(parents=True)
        frame.to_parquet(target, index=False)
    before = {mode: storage.path(mode, symbol).read_bytes() for mode in legacy}
    local = storage.data_root / 'market_adjustment_factors' / f'{symbol}.parquet'
    local.parent.mkdir()
    pd.DataFrame({'trade_date': ['2024-01-02'], 'adj_factor': [1.0]}).to_parquet(local, index=False)
    factors_before = local.read_bytes()

    args = ['--source', 'tushare', '--universe', 'existing', '--start', '20240101', '--end', '20240104']
    assert main([*args, '--dry-run'], updater=updater) == 0
    preview = json.loads(capsys.readouterr().out)
    assert preview['windows_sample'] == {symbol: ['20240103', '20240104']}
    assert preview['fetch_window'] == ['20240103', '20240104']
    assert preview['active_symbols'] == 1 and preview['planning_error_count'] == 0
    assert provider.calendar_calls == provider.calls == []
    assert not storage.runtime.exists()

    job = updater.run(UpdateRequest(source='tushare', universe='existing', start='20240101', end='20240104'))
    assert (job['state'], job['done']) == ('succeeded', 1)
    assert job['bulk']['windows'] == {symbol: ('20240103', '20240104')}
    assert provider.calendar_calls == [('20240103', '20240104')]
    assert provider.calls == ['20240103', '20240104']
    raw, qfq = (storage.read(mode, symbol) for mode in legacy)
    assert raw.columns.tolist() == [*legacy['raw'].columns, 'adj_factor']
    assert qfq.columns.tolist() == legacy['qfq'].columns.tolist()
    assert (len(raw.columns), len(qfq.columns)) == (37, 36)
    assert raw.pe.iloc[0] == 16
    assert qfq.qfq_extra.iloc[0] == 2
    assert raw.trade_date.tolist() == qfq.trade_date.tolist() == list(provider.dates)
    assert raw.adj_factor.tolist() == [1, 1, 2]
    assert qfq.close.tolist() == [5, 5.5, 6]
    assert local.read_bytes() == factors_before
    for mode, original in before.items():
        assert (storage.runtime / 'backup' / job['job_id'] / mode / local.name).read_bytes() == original


@pytest.mark.parametrize('local_dates', [[], ['20240102']])
def test_tushare_incomplete_legacy_factors_stop_before_calendar(storage, tmp_path, local_dates):
    provider = FakeTushare()
    updater = MarketUpdater(storage, tmp_path / 'watchlist', {'tushare': lambda: provider})
    symbol = '000001.SZ'
    storage.publish('a' * 32, symbol, {'raw': bars(dates=('20240102', '20240103'), closes=(10, 11))})
    before = storage.path('raw', symbol).read_bytes()
    if local_dates:
        local = storage.data_root / 'market_adjustment_factors' / f'{symbol}.parquet'
        local.parent.mkdir()
        pd.DataFrame({'trade_date': local_dates, 'adj_factor': [1]}).to_parquet(local, index=False)

    job = updater.run(UpdateRequest(source='tushare', symbol=symbol, end='20240104'))
    assert (job['state'], job['done']) == ('failed', 0)
    assert '缺少有效复权因子' in job['errors'][symbol]
    assert provider.calendar_calls == provider.calls == []
    assert storage.path('raw', symbol).read_bytes() == before
    assert not storage.path('qfq', symbol).exists()


def test_tushare_appends_legacy_prices_without_recomputing_history(storage, tmp_path):
    provider = FakeTushare()
    updater = MarketUpdater(storage, tmp_path / 'watchlist', {'tushare': lambda: provider})
    symbol = '000002.SZ'
    raw = bars(symbol, ('20240102', '20240103'), (10, 11)).assign(**{f'extra_{i}': i for i in range(25)})
    # A rounded legacy price distinguishes preservation from historical recomputation.
    old_qfq = raw.assign(close=[9.99, 11.0])
    for mode, frame in [('raw', raw), ('qfq', old_qfq)]:
        path = storage.path(mode, symbol)
        path.parent.mkdir(parents=True)
        frame.to_parquet(path, index=False)
    local = storage.data_root / 'market_adjustment_factors' / f'{symbol}.parquet'
    local.parent.mkdir()
    raw[['trade_date']].assign(adj_factor=1.0).to_parquet(local, index=False)

    job = updater.run(UpdateRequest(source='tushare', symbol=symbol, end='20240104'))
    assert job['state'] == 'succeeded'
    qfq = storage.read('qfq', symbol)
    assert qfq.close.tolist() == [9.99, 11, 6]
    assert qfq.pre_close.iloc[-1] == 11
    assert qfq.columns.tolist() == old_qfq.columns.tolist()
    assert len(qfq.columns) == 36
    assert len(storage.read('raw', symbol).columns) == 37


def test_tushare_skips_symbols_without_raw(storage, tmp_path):
    provider = FakeTushare()
    updater = MarketUpdater(storage, tmp_path / 'watchlist', {'tushare': lambda: provider})
    symbol = '000001.SZ'
    storage.publish('a' * 32, symbol, {'qfq': bars(dates=('20240102',))})
    old_qfq = storage.path('qfq', symbol).read_bytes()
    job = updater.run(UpdateRequest(source='tushare', end='20240104'))
    assert (job['state'], job['done'], job['updated_symbols']) == ('succeeded', 3, 0)
    assert job['skipped'] == 3
    assert job['errors'] == {}
    assert {row['skipped'] for row in job['completed'].values()} == {'missing_raw'}
    assert job['completed'][symbol]['latest_date'] == '20240102'
    assert job['completed']['600000.SH']['latest_date'] is None
    assert provider.calendar_calls == provider.calls == []
    assert storage.path('qfq', symbol).read_bytes() == old_qfq


def test_parallel_tushare_matches_serial_and_resumes_after_cancel(tmp_path, monkeypatch):
    from threading import Barrier, Event

    from portfolio_app.market_update import bulk

    symbols = tuple(f'{i:06}.SZ' for i in range(1, 11))
    serial = MarketStorage(tmp_path / 'serial', tmp_path / 'serial-runtime')
    parallel = MarketStorage(tmp_path / 'parallel', tmp_path / 'parallel-runtime')
    for store in (serial, parallel):
        for symbol in symbols:
            raw = bars(symbol, ('20240103',), (11,)).assign(adj_factor=1.0)
            store.publish('a' * 32, symbol, {'raw': raw, 'qfq': raw.drop(columns='adj_factor')})
    provider = FakeTushare()
    provider.symbols = symbols
    monkeypatch.setattr(provider, 'bulk_adj_factor', lambda day: pd.DataFrame({
        'ts_code': symbols, 'trade_date': day, 'adj_factor': 1.0,
    }))
    request = UpdateRequest(source='tushare', end='20240104', workers=1)
    assert MarketUpdater(serial, tmp_path / 'watchlist', {'tushare': lambda: provider}).run(request)['done'] == 10

    updater = MarketUpdater(parallel, tmp_path / 'watchlist', {'tushare': lambda: provider})
    cancelled = Event()
    execute = bulk._publish
    barrier = Barrier(4, action=cancelled.set, timeout=5)

    def publish(*args):
        barrier.wait()
        return execute(*args)

    with monkeypatch.context() as patch:
        patch.setattr(bulk, '_publish', publish)
        interrupted = updater.run(UpdateRequest(source='tushare', end='20240104', workers=4),
                                  cancelled=cancelled.is_set)
    assert (interrupted['state'], interrupted['done']) == ('cancelled', 4)
    for symbol in symbols:
        dates = ['20240103', '20240104'] if symbol in interrupted['completed'] else ['20240103']
        assert parallel.read('raw', symbol).trade_date.tolist() == dates
        assert parallel.read('qfq', symbol).trade_date.tolist() == dates
    assert not list(parallel.stage_dir(interrupted['job_id']).glob('pending*.json'))
    before = provider.calls.copy()
    resumed = updater.run(request)
    assert (resumed['job_id'], resumed['state'], resumed['done']) == (interrupted['job_id'], 'succeeded', 10)
    assert provider.calls == before
    for symbol in symbols:
        for mode in ('raw', 'qfq'):
            pd.testing.assert_frame_equal(serial.read(mode, symbol), parallel.read(mode, symbol))


def test_tushare_rejects_old_incremental_checkpoint_before_fetch(storage, tmp_path):
    provider = FakeTushare()
    updater = MarketUpdater(storage, tmp_path / 'watchlist', {'tushare': lambda: provider})
    symbol = '000001.SZ'
    request = UpdateRequest(source='tushare', symbol=symbol, end='20240104').checked()
    failed = updater._new_or_resume(request)
    failed.update(state='failed', bulk={'windows': {symbol: ['20140102', '20240104']}})
    storage.save(failed)

    job = updater.run(request)
    assert (job['job_id'], job['state'], job['done']) == (failed['job_id'], 'failed', 0)
    assert '旧版增量断点' in job['provider_errors']['tushare']
    assert provider.calendar_calls == provider.calls == []
    assert not storage.stage_dir(job['job_id']).exists()


def test_coverage_repair_initializes_missing_raw_and_keeps_excluded_files(storage):
    from portfolio_app.market_update.coverage import scan_coverage
    from portfolio_app.market_update.coverage_repair import repair_coverage

    active, delisted = '000001.SZ', '000002.SZ'
    storage.publish('a' * 32, delisted, {'qfq': bars(delisted)})
    original = storage.path('qfq', delisted).read_bytes()
    listings = {active: {'status': 'L', 'list_date': '20240102'}, delisted: {'status': 'D'}}
    rows = scan_coverage(storage, '20240103', listings=listings, target_symbols={active})

    class History:
        def symbol_history(self, endpoint, symbol, start, end):
            assert (symbol, start, end) == (active, '20240102', '20240103')
            frame = bars(active, (start, end), (10, 11))
            return frame if endpoint == 'daily' else frame[['ts_code', 'trade_date']].assign(adj_factor=[1., 2.])

    result = repair_coverage(storage, History(), rows, listings)
    assert result['errors'] == {} and result['excluded'] == {delisted: 'delisted'}
    assert result['completed'][active]['latest_date'] == '20240103'
    raw, qfq = (storage.read(mode, active) for mode in ('raw', 'qfq'))
    assert (len(raw.columns), len(qfq.columns)) == (37, 36)
    assert raw.adj_factor.tolist() == [1, 2]
    assert qfq.close.tolist() == [5, 11]
    assert storage.path('qfq', delisted).read_bytes() == original


def test_coverage_repair_preserves_backup_and_only_fetches_after_raw_max(storage):
    from portfolio_app.market_update.coverage import scan_coverage
    from portfolio_app.market_update.coverage_repair import repair_coverage

    symbol = '000001.SZ'
    opening = bars(symbol, ('20240102',), (11.,))
    storage.publish('a' * 32, symbol, {'raw': opening.assign(adj_factor=1.), 'qfq': opening})
    before = {kind: storage.path(kind, symbol).read_bytes() for kind in ('raw', 'qfq')}
    listings = {symbol: {'status': 'L', 'list_date': '20140102'}}
    rows = scan_coverage(storage, '20240103', listings=listings, target_symbols={symbol})

    class History:
        def symbol_history(self, endpoint, requested, start, end):
            assert (requested, start, end) == (symbol, '20240103', '20240103')
            frame = bars(symbol, (end,), (12.,))
            return frame if endpoint == 'daily' else frame[['ts_code', 'trade_date']].assign(adj_factor=1.)

    result = repair_coverage(storage, History(), rows, listings)
    assert result['errors'] == {} and result['excluded'] == {}
    assert storage.read('qfq', symbol).close.tolist() == [11, 12]
    for kind, contents in before.items():
        assert (storage.runtime / 'backup' / result['job_id'] / kind / f'{symbol}.parquet').read_bytes() == contents


def test_akshare_maps_columns_retries_and_limits(monkeypatch):
    from portfolio_app.market_update.providers.akshare import AkShareProvider

    class Module:
        attempts = 0

        def stock_zh_a_hist(self, **kwargs):
            self.attempts += 1
            if self.attempts == 1:
                raise RuntimeError('temporary')
            return pd.DataFrame({
                '日期': ['2024-01-02'], '开盘': ['10'], '最高': ['11'], '最低': ['9'],
                '收盘': ['10.5'], '涨跌额': ['.5'], '涨跌幅': ['5'], '成交量': ['100'],
                '成交额': ['1000'],
            })

    module = Module()
    provider = AkShareProvider(module, requests_per_second=1000, retries=2)
    monkeypatch.setattr(provider._limit, 'wait', lambda: None)
    result = provider.symbol_history('000001.SZ', '20240101', '20240103', 'qfq')
    assert module.attempts == 2
    assert result.loc[0, 'ts_code'] == '000001.SZ'
    assert result.loc[0, 'pre_close'] == 10
    assert list(result.columns) == ['ts_code', 'trade_date', 'open', 'high', 'low', 'close',
                                    'pre_close', 'change', 'pct_chg', 'vol', 'amount']


@pytest.mark.parametrize('source', ['auto', 'akshare'])
def test_akshare_rate_limit_retries_then_falls_back(storage, tmp_path, monkeypatch, source):
    from portfolio_app.market_update.providers import akshare

    class Push2RateLimitError(RuntimeError):
        pass

    calls = []
    pauses = []

    class AkModule:
        def stock_zh_a_hist(self, **kwargs):
            calls.append(('akshare', kwargs['symbol']))
            raise Push2RateLimitError()

    class BackupProvider:
        capabilities = frozenset({'symbol_qfq'})

        def symbol_history(self, symbol, start, end, adjust):
            calls.append(('baostock', symbol))
            return bars(symbol, ('20240102', '20240103'), (10, 11))

    monkeypatch.delenv('TUSHARE_TOKEN', raising=False)
    provider = akshare.AkShareProvider(AkModule())
    monkeypatch.setattr(provider._limit, 'wait', lambda: None)
    monkeypatch.setattr(akshare, 'sleep', pauses.append)
    updater = MarketUpdater(storage, tmp_path / 'watchlist', {'akshare': lambda: provider, 'baostock': BackupProvider})
    result = updater.run(UpdateRequest(source=source, symbol='000001.SZ', end='20240103'))

    assert pauses == [60, 60, 60]
    assert calls == [('akshare', '000001')] * 4 + [('baostock', '000001.SZ')]
    assert result['state'] == 'succeeded' and result['provider'] == 'baostock'
    assert 'Push2RateLimitError' in result['provider_errors']['akshare']
    assert storage.read('qfq', '000001.SZ').close.tolist() == [10, 11]


def test_baostock_maps_code_and_adjustflag():
    from portfolio_app.market_update.providers.baostock import BaoStockProvider

    class Login:
        error_code = '0'

    class Cursor:
        error_code = '0'
        fields = ['date', 'open', 'high', 'low', 'close', 'preclose', 'volume', 'amount', 'pctChg', 'tradestatus']
        remaining = iter([
            ['2024-01-02', '10', '11', '9', '10.5', '10', '100', '1000', '5', '1'],
            ['2024-01-03', '11', '12', '10', '11.5', '10.5', '200', '2000', '9.52', '1'],
        ])

        def next(self):
            self.current = next(self.remaining, None)
            return self.current is not None

        def get_row_data(self):
            return self.current

    class Module:
        def login(self):
            return Login()

        def query_history_k_data_plus(self, *args, **kwargs):
            assert args[0] == 'sz.000001' and kwargs['adjustflag'] == '2'
            return Cursor()

        def logout(self):
            pass

    result = BaoStockProvider(Module()).symbol_history('000001.SZ', '20240101', '20240103', 'qfq')
    assert result.loc[0, 'ts_code'] == '000001.SZ'
    assert result.loc[0, 'change'] == .5
    assert result.trade_date.tolist() == ['2024-01-02', '2024-01-03']


def test_auto_fallback_keeps_raw_and_resumes_completed_symbols(storage, tmp_path, monkeypatch):
    from portfolio_app.market_update.providers.base import ProviderError

    symbols = ['000001.SZ', '000002.SZ', '000003.SZ']
    for symbol in symbols:
        storage.publish('a' * 32, symbol, {'raw': bars(symbol), 'qfq': bars(symbol)})
    calls = []

    class FakeHistory:
        capabilities = frozenset({'symbol_qfq'})

        def __init__(self, name, failures):
            self.name = name
            self.failures = failures

        def symbol_history(self, symbol, start, end, adjust):
            calls.append((self.name, symbol, start, end, adjust))
            if symbol in self.failures:
                raise ProviderError('来源不可用')
            return bars(symbol, ('20240102', '20240103'), (5, 6))

    monkeypatch.delenv('TUSHARE_TOKEN', raising=False)
    ak = FakeHistory('akshare', symbols[1:])
    bs = FakeHistory('baostock', symbols[2:])
    updater = MarketUpdater(storage, tmp_path / 'watchlist', {'akshare': lambda: ak, 'baostock': lambda: bs})
    request = UpdateRequest(universe='existing', end='20240103')
    first = updater.run(request)
    assert (first['state'], first['done']) == ('partial', 2)
    assert [(source, symbol) for source, symbol, *_ in calls] == [
        ('akshare', symbols[0]), ('akshare', symbols[1]), ('akshare', symbols[2]),
        ('baostock', symbols[1]), ('baostock', symbols[2]),
    ]
    ak.failures = []
    second = updater.run(request)
    assert (second['job_id'], second['state'], second['done']) == (first['job_id'], 'succeeded', 3)
    assert calls[-1] == ('akshare', symbols[2], '20240102', '20240103', 'qfq')
    assert storage.read('raw', symbols[0]).close.tolist() == [10]
    assert storage.read('qfq', symbols[0]).close.tolist() == [5, 6]
