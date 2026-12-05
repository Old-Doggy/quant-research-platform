import json

from fastapi.testclient import TestClient
import pandas as pd

from api.deps import get_run_store
from api.main import app
from portfolio_app.data import read_market_file
from portfolio_app.market_periods import aggregate_ohlcv
from web_fixtures import seed_store


def test_watchlist_latest_quotes_are_bounded_and_read_only(tmp_path, monkeypatch):
    path = tmp_path / 'watchlist.json'
    market = tmp_path / 'daily_qfq_merged'
    market.mkdir()
    monkeypatch.setenv('PORTFOLIO_MODE', 'local')
    monkeypatch.setenv('PORTFOLIO_WATCHLIST_PATH', str(path))
    monkeypatch.setenv('PORTFOLIO_LOCAL_DATA_DIR', str(tmp_path))

    with TestClient(app) as client:
        url = '/api/watch/watchlist'
        assert client.get(url).json() == {'items': []}
        assert not path.exists()
        path.write_text(json.dumps({'symbols': [], 'recent': ['000001.SZ']}), encoding='utf-8')
        assert client.get(url).json() == {'items': []}
        path.write_bytes(b'\xff')
        assert client.get(url).json() == {'items': []}

        symbols = ['000001.SZ', 'UNKNOWN', '000002.SZ', *(f'{i:06}.SZ' for i in range(3, 24))]
        path.write_text(json.dumps({'symbols': ['000001.sz', *symbols], 'recent': []}), encoding='utf-8')
        original = path.read_bytes(), path.stat().st_mtime_ns
        frame = pd.DataFrame({
            'symbol': '000001.SZ', 'trade_date': ['2026-05-06', '2026-05-05'],
            'open': [11, 10], 'high': [11, 10], 'low': [11, 10], 'close': [11, 10],
            'vol': [450, 100],
        })
        frame.to_parquet(market / '000001.SZ.parquet', index=False)
        frame.iloc[[0]].assign(symbol='000002.SZ', vol=float('nan')).to_parquet(
            market / '000002.SZ.parquet', index=False)
        response = client.get(url)
        assert response.status_code == 200
        items = response.json()['items']
        assert [row['symbol'] for row in items] == symbols[:20]
        assert items[0] == {'symbol': '000001.SZ', 'close': 11, 'change': 1,
                            'change_pct': 0.1, 'volume': 450, 'as_of': '2026-05-06'}
        assert items[1] == {'symbol': 'UNKNOWN', 'close': None, 'change': None,
                            'change_pct': None, 'volume': None, 'as_of': None}
        assert items[2] == {'symbol': '000002.SZ', 'close': 11, 'change': None,
                            'change_pct': None, 'volume': None, 'as_of': '2026-05-06'}
        assert (path.read_bytes(), path.stat().st_mtime_ns) == original

        monkeypatch.setenv('PORTFOLIO_MODE', 'public')
        assert client.get(url).json() == {'items': []}


def test_daily_watch_returns_archived_fills_and_indicators(tmp_path, monkeypatch):
    store = seed_store(tmp_path, monkeypatch)
    with TestClient(app) as client:
        response = client.get('/api/watch/SYNTH_SINGLE', params={
            'dataset_id': 'seeded-demo', 'as_of': '2024-02-26', 'bar_period': '1d'})
    assert response.status_code == 200
    watch = response.json()
    bars = watch['payload']['bars']
    assert len(bars) == 300
    assert watch['quote']['date'] == bars[-1]['time'] == '2024-02-26'
    assert watch['quote']['close'] == bars[-1]['close']
    assert watch['quote']['pre_close'] == bars[-2]['close']
    assert watch['quote']['amount'] is None
    assert watch['quote']['volume'] == 149089
    assert watch['quality']['status'] == '通过'
    assert watch['quality']['rows'] == 300
    assert {item['key'] for item in watch['payload']['indicators']} == {'MA', 'BOLL', 'MACD', 'RSI'}
    trades = store.get('run-full-demo')['result']['result_payload']['details']['trades']
    assert {event['event_id'] for event in watch['events']} == {trade['fill_id'] for trade in trades}
    assert all(event['type'] == 'FILL' and event['symbol'] == 'SYNTH_SINGLE' for event in watch['events'])


def test_watch_week_and_month_aggregate_ohlcv_and_keep_daily_events(tmp_path, monkeypatch):
    store = seed_store(tmp_path, monkeypatch)
    daily = read_market_file('portfolio_app/sample_data/quant_demo_single_symbol.csv')
    expected = {'1w': aggregate_ohlcv(daily, '1w'), '1m': aggregate_ohlcv(daily, '1m')}
    trades = store.get('run-full-demo')['result']['result_payload']['details']['trades']
    with TestClient(app) as client:
        for period, aggregate in expected.items():
            response = client.get('/api/watch/SYNTH_SINGLE', params={
                'dataset_id': 'seeded-demo', 'as_of': '2024-02-26', 'bar_period': period})
            assert response.status_code == 200
            watch = response.json()
            bars = watch['payload']['bars']
            assert len(bars) == len(aggregate)
            assert bars[-1]['time'] == aggregate.iloc[-1]['trade_date'].strftime('%Y-%m-%d')
            for field in ('open', 'high', 'low', 'close'):
                assert bars[0][field] == aggregate.iloc[0][field]
            assert watch['quote']['date'] == bars[-1]['time']
            assert watch['quote']['pre_close'] == bars[-2]['close']
            assert watch['quality']['rows'] == 300
            assert watch['context']['bar_period'] == period
            assert {event['date'] for event in watch['events']} == {trade['effective_date'] for trade in trades}
            marker_times = {event_id: marker['time'] for marker in watch['payload']['markers']
                            for event_id in marker['event_ids']}
            assert all(marker_times[event['fill_id']] <= event['effective_date']
                       for event in trades for marker_id in [event['fill_id']]
                       if (marker_times.get(marker_id) is not None))

        invalid = client.get('/api/watch/SYNTH_SINGLE?bar_period=5d')
        assert invalid.status_code == 422
        assert invalid.json()['error']['code'] == 'INVALID_REQUEST'


def test_watch_cutoff_and_empty_archive(tmp_path, monkeypatch):
    seed_store(tmp_path, monkeypatch)
    with TestClient(app) as client:
        watch = client.get('/api/watch/SYNTH_SINGLE?as_of=2023-03-04').json()
        assert watch['quote']['date'] == '2023-03-03'
        assert all(bar['time'] <= '2023-03-04' for bar in watch['payload']['bars'])
        assert 0 < len(watch['events']) < 24
        assert all(event['date'] <= '2023-03-04' for event in watch['events'])
        monkeypatch.setenv('PORTFOLIO_WEB_STATE_DIR', str(tmp_path / 'empty'))
        assert client.get('/api/watch/SYNTH_SINGLE').json()['events'] == []


def test_watch_request_errors(tmp_path, monkeypatch):
    monkeypatch.setenv('PORTFOLIO_LOCAL_DATA_DIR', str(tmp_path / 'absent'))
    with TestClient(app) as client:
        response = client.get('/api/watch/UNKNOWN')
        assert response.status_code == 404
        assert response.json()['error']['code'] == 'SYMBOL_NOT_FOUND'
        for query in ('bar_period=5d', 'as_of=bad', 'as_of=2020-01-01', 'dataset_id=unknown', 'source=unknown'):
            response = client.get('/api/watch/SYNTH_SINGLE?' + query)
            assert response.status_code == 422
            assert response.json()['error']['code'] == 'INVALID_REQUEST'



def test_local_source_search_cutoff_and_latest_strategy(tmp_path, monkeypatch):
    monkeypatch.setenv('PORTFOLIO_MODE', 'local')
    monkeypatch.setenv('PORTFOLIO_LOCAL_DATA_DIR', str(tmp_path / 'market'))
    monkeypatch.setenv('PORTFOLIO_WEB_STATE_DIR', str(tmp_path / 'runs'))
    directory = tmp_path / 'market' / 'daily_qfq_merged'
    directory.mkdir(parents=True)
    symbol = '000001.SZ'
    bars = pd.DataFrame({
        'symbol': symbol, 'trade_date': pd.bdate_range(end='2024-02-27', periods=302),
        'open': 10.0, 'high': 11.0, 'low': 9.0, 'close': 10.5, 'vol': 1234, 'amount': 5678,
    })
    bars.to_parquet(directory / f'{symbol}.parquet', index=False)
    bars.drop(columns='amount').assign(symbol='000002.SZ').to_parquet(
        directory / '000002.SZ.parquet', index=False)

    def trade(fill_id, when, name=symbol):
        return {'fill_id': fill_id, 'symbol': name, 'effective_date': when,
                'side': 'BUY', 'price': 10.5, 'quantity': 100}

    store = get_run_store()
    context = {'dataset_id': 'local-daily', 'symbols': [symbol]}
    for run_id, kind, symbols, trades in (
        ('old', 'strategy', [symbol], [trade('old', '2024-02-22')]),
        ('match', 'strategy', [symbol], [
            trade('match', '2024-02-23'), trade('future', '2024-02-27'),
            trade('other', '2024-02-23', '000002.SZ'),
        ]),
        ('other', 'strategy', ['000002.SZ'], []),
        ('portfolio', 'portfolio', [symbol], [trade('portfolio', '2024-02-23')]),
    ):
        assert store.save(run_id, kind=kind, context={**context, 'symbols': symbols},
                          payload={'result_payload': {'details': {'trades': trades}}})
    with TestClient(app) as client:
        assert client.get('/api/watch/symbols?q=00000&limit=1').json() == {'items': [symbol]}
        assert client.get('/api/watch/symbols?limit=51').status_code == 422
        response = client.get(f'/api/watch/{symbol}?source=local&as_of=2024-02-26')
        assert response.status_code == 200
        watch = response.json()
        assert watch['context']['source'] == 'local'
        assert watch['context']['dataset_id'] == 'local-daily'
        assert watch['context']['event_run_id'] == 'match'
        assert len(watch['payload']['bars']) == watch['quality']['rows'] == 300
        assert watch['quote']['date'] == watch['payload']['bars'][-1]['time'] == '2024-02-26'
        assert watch['quote']['close'] == 10.5
        assert watch['quote']['amount'] == 5678 and watch['quote']['volume'] == 1234
        assert [row['event_id'] for row in watch['events']] == ['match']
        assert client.get(f'/api/watch/{symbol}').json()['context']['source'] == 'local'
        assert client.get('/api/watch/SYNTH_SINGLE').json()['context']['source'] == 'demo'
        other = client.get('/api/watch/000002.SZ?source=local').json()
        assert other['quote']['amount'] is None and other['events'] == []
        for key in ('000099.SZ', '..%5C000001.SZ', 'SYNTH_SINGLE'):
            failure = client.get(f'/api/watch/{key}?source=local')
            assert failure.status_code == 404
            assert failure.json()['error']['code'] == 'SYMBOL_NOT_FOUND'
        assert client.get(f'/api/watch/{symbol}?source=demo').status_code == 404
        monkeypatch.setenv('PORTFOLIO_MODE', 'public')
        assert client.get(f'/api/watch/{symbol}?source=local').status_code == 404
        assert client.get('/api/watch/symbols').json() == {'items': []}

