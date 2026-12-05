"""Compare archived artifact and market fingerprints without writing to the archive."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from portfolio_app.data import read_market_file
from portfolio_app.portfolio_workspace import _prepare, portfolio_data_fingerprint
from portfolio_app.research_manifest import frame_hash, semantic_hash


RUNS = ('run-real-portfolio-30', 'run-factor-strategy', 'run-real-portfolio')


def _without_integrity(payload):
    data = json.loads(payload)
    data['baseline'].pop('integrity', None)
    return data


def _matches(raw, item):
    return len(raw) == item['bytes'] and sha256(raw).hexdigest() == item['sha256']


def artifact_status(run, item, original_results=None):
    path = (run / item['path']).resolve()
    if not path.is_relative_to(run):
        return 'invalid_path'
    if not path.is_file():
        return 'missing'
    current = path.read_bytes()
    if _matches(current, item):
        return 'match'
    if original_results is not None and path == run / 'result.json':
        original = original_results / f'{run.name}.result.json'
        if original.is_file():
            saved = original.read_bytes()
            if (_matches(saved, item)
                    and json.loads(current)['baseline'].get('integrity', {}).get('status') == 'BLOCKED'
                    and 'integrity' not in json.loads(saved)['baseline']
                    and _without_integrity(current) == _without_integrity(saved)):
                return 'integrity_only'
    return 'drift'


def verify(run, market, original_results=None):
    run = run.resolve()
    items = json.loads((run / 'artifacts.json').read_bytes())['items']
    artifacts = {item['path']: artifact_status(run, item, original_results) for item in items}
    baseline = json.loads((run / 'result.json').read_bytes())['baseline']
    manifest = json.loads((run / 'manifest.json').read_bytes())
    metadata = json.loads((run / 'run.json').read_bytes())['context']
    inputs = baseline['inputs']
    try:
        sessions = pd.DatetimeIndex(inputs['sessions'])
        symbols = sorted(inputs['symbols'])
        dataset = inputs['dataset']
        if (dataset['dataset_id'] != 'local-daily' or dataset['price_basis'] != 'qfq'
                or metadata['dataset_id'] != dataset['dataset_id'] or metadata['version'] != dataset['version']
                or metadata['as_of'] != sessions[-1].date().isoformat()
                or sorted(metadata['symbols']) != symbols):
            raise ValueError('unsupported or inconsistent archive input')
        frames = {}
        for symbol in symbols:
            if not re.fullmatch(r'[0-9]{6}\.(?:SH|SZ|BJ)', symbol):
                raise ValueError('unsupported symbol')
            frame = read_market_file(market / 'daily_qfq_merged' / f'{symbol}.parquet')
            frames[symbol] = frame.loc[frame.trade_date.isin(sessions)]
        panel, _signal_inputs, prepared_sessions = _prepare(frames)
        if tuple(inputs['sessions']) != prepared_sessions:
            raise ValueError('current input is missing archived sessions')
        joined = pd.concat([frame.assign(symbol=symbol) for symbol, frame in panel.items()], ignore_index=True)
        current = {
            'portfolio': portfolio_data_fingerprint(panel),
            'manifest': semantic_hash({'values': frame_hash(joined), 'timing': {}}),
        }
        expected = {'portfolio': inputs['data_sha256'], 'manifest': manifest['hashes']['data']}
        return artifacts, expected, current, None
    except (OSError, ValueError, IndexError, KeyError, TypeError) as error:
        return artifacts, {}, {}, str(error)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, default=ROOT / 'runtime_io' / 'web_runs')
    parser.add_argument('--market', type=Path, default=ROOT / 'data')
    parser.add_argument('--original-results', type=Path)
    args = parser.parse_args()
    print('run | artifacts | portfolio digest (declared -> current) | manifest digest (declared -> current)')
    for name in RUNS:
        try:
            artifacts, expected, current, issue = verify(args.archive / name, args.market, args.original_results)
        except (OSError, ValueError, KeyError, TypeError) as error:
            print(f'{name} | unavailable: {error}')
            continue
        files = ', '.join(f'{path}:{status}' for path, status in artifacts.items())
        if issue:
            print(f'{name} | {files} | unavailable: {issue}')
            continue
        digests = []
        for key in ('portfolio', 'manifest'):
            status = 'match' if expected[key] == current[key] else 'drift'
            digests.append(f'{status}: {expected[key]} -> {current[key]}')
        print(f'{name} | {files} | ' + ' | '.join(digests))


if __name__ == '__main__':
    main()
