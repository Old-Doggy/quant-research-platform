"""Provide isolated local-market responses to browser tests via stdin/stdout."""

import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from api.deps import get_run_store
from api.main import app
from api.routers import datasets
from portfolio_app.data import read_market_file


def main(paths):
    with TemporaryDirectory(prefix='quant-web-market-') as tmp:
        root = Path(tmp)
        os.environ.update(PORTFOLIO_MODE='local', PORTFOLIO_LOCAL_DATA_DIR=str(root / 'market'),
                          PORTFOLIO_STATE_DIR=str(root / 'state'), PORTFOLIO_WEB_STATE_DIR=str(root / 'runs'))
        datasets.FALLBACK_REGISTRY = root / 'fallback'
        datasets.FALLBACK_REGISTRY.mkdir()
        record = {'dataset_id': 'acceptance_20261106_upload', 'version': 'v001', 'manifest': {
            'source_kind': 'user_import', 'quality_status': 'warning', 'row_count': 12, 'symbol_count': 1,
        }}
        (datasets.FALLBACK_REGISTRY / 'index.json').write_text(
            json.dumps({'datasets': [record]}), encoding='utf-8')
        merged = root / 'market' / 'daily_qfq_merged'
        merged.mkdir(parents=True)
        market = read_market_file(Path('portfolio_app/sample_data/quant_demo_single_symbol.csv'))
        market.assign(symbol='000001.SZ', ts_code='000001.SZ', amount=123456).to_parquet(merged / '000001.SZ.parquet', index=False)
        if '/api/watch/watchlist' in paths:
            watchlist = root / 'watchlist.json'
            watchlist.write_text(json.dumps({'symbols': ['000001.SZ', '600000.SH', 'UNKNOWN']}), encoding='utf-8')
            os.environ['PORTFOLIO_WATCHLIST_PATH'] = str(watchlist)
            market.assign(symbol='600000.SH', ts_code='600000.SH', amount=123456).to_parquet(
                merged / '600000.SH.parquet', index=False)
        store = get_run_store()
        context = {'dataset_id': 'local-daily', 'version': 'qfq-2024-02-26', 'as_of': '2024-02-26',
                   'source': 'local_data', 'symbols': ['000001.SZ']}
        assert store.save('run-test-local-watch', kind='strategy', payload={}, context=context)
        with TestClient(app) as client:
            responses = {}
            for path in paths:
                response = client.get(path)
                response.raise_for_status()
                responses[path] = response.json()
            print(json.dumps(responses, ensure_ascii=True))


if __name__ == '__main__':
    main(sys.argv[1:])

