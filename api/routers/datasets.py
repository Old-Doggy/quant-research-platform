"""Read-only dataset inventory and reverse lineage from registry and run metadata."""
from pathlib import Path
import re
from uuid import NAMESPACE_URL, uuid5

from fastapi import APIRouter, Depends, HTTPException, Query

from api.deps import get_run_store
from api.services import dataset_imports, local_catalog
from portfolio_app.capability_mode import CapabilityMode, resolve_capability_mode
from portfolio_app.data import build_data_quality_report, read_market_file
from portfolio_app.dataset_registry import load_dataset_registry
from portfolio_app.state_paths import state_root


router = APIRouter(prefix='/api/datasets')
FALLBACK_REGISTRY = Path(__file__).resolve().parents[2] / '.local_state/dataset_registry'
DEMO_ID = 'seeded-demo'
DEMO_SAMPLE = Path(__file__).resolve().parents[2] / 'portfolio_app/sample_data/quant_demo_multi_symbol.csv'
ISSUE_FIELDS = (
    'missing_columns', 'missing_required_value_rows', 'invalid_ohlc_rows', 'non_positive_close_rows',
    'invalid_price_rows', 'duplicate_key_rows', 'non_monotonic_rows', 'invalid_activity_rows',
    'normalization_removed_duplicate_rows', 'normalization_removed_invalid_date_rows',
)


def _strings(value):
    return [item for item in value if isinstance(item, str) and item] if isinstance(value, list) else []


def _count(value):
    return value if type(value) is int and value >= 0 else None


def _mapping(value):
    return value if isinstance(value, dict) else {}


def _archived_counts(run, context):
    result = run['result']
    archive = _mapping(_mapping(result.get('result_payload')).get('archive'))
    dataset = _mapping(_mapping(archive.get('manifest')).get('dataset'))
    factor_result = _mapping(result.get('result_payload')) or result
    preflight = _mapping(factor_result.get('preflight')) if run['kind'] == 'factor' else {}
    inputs = _mapping(_mapping(result.get('baseline')).get('inputs'))
    rows = next((n for value in (context.get('rows'), dataset.get('rows'), preflight.get('rows'),
                                  inputs.get('rows')) if (n := _count(value)) is not None), None)
    symbols = _strings(context.get('symbols')) or _strings(inputs.get('symbols'))
    if not symbols and isinstance(dataset.get('symbol'), str):
        symbols = [dataset['symbol']]
    sessions = _strings(inputs.get('sessions'))
    # Portfolio baselines align every prepared symbol to the same observed sessions.
    if rows is None and symbols and sessions and run['kind'] == 'portfolio':
        rows = len(set(sessions)) * len(set(symbols))
    return rows, len(set(symbols)) if symbols else _count(preflight.get('effective_assets')), symbols


def _version(dataset_id, version, public):
    # Factor archives may use a content fingerprint as their version identifier.
    if public and isinstance(version, str) and re.fullmatch(r'(?:data-)?[0-9a-fA-F]{64}', version):
        return f'archive-{uuid5(NAMESPACE_URL, f"quant-dataset:{dataset_id}:{version}").hex[:12]}'
    return version


def registry_records():
    public = resolve_capability_mode() is CapabilityMode.PUBLIC
    registry = state_root() / 'dataset_registry'
    if not public and not (registry / 'index.json').is_file() and (FALLBACK_REGISTRY / 'index.json').is_file():
        registry = FALLBACK_REGISTRY
    return [record for record in load_dataset_registry(registry)['datasets'] if isinstance(record, dict)
            and (not public or _mapping(record.get('manifest')).get('source_kind') != dataset_imports.SOURCE_KIND)]


def _inventory(store, dataset_id=None, *, counts=False):
    public = resolve_capability_mode() is CapabilityMode.PUBLIC
    local_key = (local_catalog.DATASET_ID, local_catalog.VERSION)
    local_count = local_catalog.count() if not public and dataset_id in (None, local_key[0]) else 0
    has_local = not public and (
        local_count > 0 or
        dataset_id == local_key[0] and (local_catalog.local_root() / 'daily_qfq_merged').is_dir()
    )
    entries = {}
    manifests = {}
    lineage = []
    observed = {}
    registry = state_root() / 'dataset_registry'
    selections = {} if public else dataset_imports.active_versions(registry)
    uploaded = {}
    if has_local:
        entries[local_key] = {
            'id': local_key[0], 'version': local_key[1], 'as_of': None, 'rows': None,
            'symbols': local_count, 'quality': 'unknown', 'source': 'local_data', 'run_count': 0,
            'scope': 'catalog',
        }
    for record in registry_records():
        record = _mapping(record)
        identifier, version = record.get('dataset_id'), record.get('version')
        manifest = record.get('manifest')
        if not isinstance(identifier, str) or not isinstance(version, str) or not isinstance(manifest, dict):
            continue
        if identifier == local_key[0] or (dataset_id is not None and identifier != dataset_id):
            continue
        key = (identifier, version)
        entries[key] = {'id': identifier, 'version': _version(*key, public), 'as_of': manifest.get('end_date'),
                        'rows': _count(manifest.get('row_count')), 'symbols': _count(manifest.get('symbol_count')),
                        'quality': manifest.get('quality_status') or 'unknown', 'source': 'registry', 'run_count': 0}
        if manifest.get('source_kind') == 'user_import':
            entries[key].update(scope='manifest_only', data_available=False, quality='warning')
        if manifest.get('source_kind') == dataset_imports.SOURCE_KIND:
            entries[key].update(display_name=manifest.get('display_name'), active=False)
            uploaded.setdefault(identifier, []).append(version)
        if selections.get(identifier) == version:
            entries[key]['active'] = True
        manifests[key] = manifest
    for identifier, versions in uploaded.items():
        if (identifier, selections.get(identifier)) not in entries:
            entries[identifier, max(versions, key=dataset_imports.version_key)]['active'] = True
    cursor = None
    while True:
        page = store.list(limit=500, cursor=cursor)
        for run in page['items']:
            context = run['context']
            identifier, version = context.get('dataset_id'), context.get('version')
            if not isinstance(identifier, str) or not identifier or (version is not None and not isinstance(version, str)):
                continue
            if dataset_id is not None and identifier != dataset_id:
                continue
            if identifier == local_key[0]:
                if not has_local:
                    continue
                entries[local_key]['run_count'] += 1
                if dataset_id is not None:
                    lineage.append({'run_id': run['run_id'], 'title': run['title'], 'kind': run['kind'],
                                    'created_at': run['created_at'], 'as_of': context.get('as_of'),
                                    'version': _version(identifier, version, public)})
                continue
            key = (identifier, version)
            entry = entries.setdefault(key, {
                'id': identifier, 'version': _version(*key, public), 'as_of': context.get('as_of'),
                'rows': None, 'symbols': None, 'quality': 'unknown', 'source': 'derived_from_runs', 'run_count': 0,
            })
            entry['run_count'] += 1
            if counts and (detail := store.get(run['run_id'])):
                rows, symbols, names = _archived_counts(detail, context)
                sizes = observed.setdefault(key, {'rows': set(), 'symbols': set(), 'names': set(), 'universes': set()})
                for field, value in (('rows', rows), ('symbols', symbols)):
                    if value is not None:
                        sizes[field].add(value)
                sizes['names'].update(names)
                if names:
                    sizes['universes'].add(tuple(sorted(set(names))))
            cutoff = context.get('as_of')
            if key not in manifests and isinstance(cutoff, str) and cutoff > (entry['as_of'] or ''):
                entry['as_of'] = cutoff
            if dataset_id is not None:
                lineage.append({'run_id': run['run_id'], 'title': run['title'], 'kind': run['kind'],
                                'created_at': run['created_at'], 'as_of': cutoff, 'version': entry['version']})
        cursor = page['next_cursor']
        if cursor is None:
            break
    if counts:
        for key, entry in entries.items():
            sizes = observed.get(key, {})
            mixed = any(len(values) > 1 for field, values in sizes.items() if field != 'names')
            if mixed:
                entry['scope'] = 'mixed'
            for field in ('rows', 'symbols'):
                known = sizes.get(field, set())
                if len(known) > 1:
                    entry[field] = None
                    entry[f'{field}_range'] = {'min': min(known), 'max': max(known)}
                elif known and entry[field] is None:
                    entry[field] = next(iter(known))
    return entries, manifests, lineage, observed


def _detail_entry(store, dataset_id, version, *, counts=False):
    entries, manifests, runs, observed = _inventory(store, dataset_id, counts=counts)
    candidates = [key for key, entry in entries.items()
                  if version is None or (entry['version'] or '') == version]
    if not candidates:
        raise HTTPException(404, detail={'code': 'DATASET_NOT_FOUND', 'message': '数据集或版本不存在'})
    key = max(candidates, key=lambda candidate: (
        entries[candidate].get('active', False), entries[candidate]['as_of'] or '',
        candidate in manifests, candidate[1] == 'v001', candidate[1] or '',
    ))
    return entries[key], manifests.get(key, {}), runs, sorted(observed.get(key, {}).get('names', ()))


def _demo_coverage():
    frame = read_market_file(DEMO_SAMPLE)
    report = build_data_quality_report(frame)
    observed = frame.assign(month=frame.trade_date.dt.strftime('%Y-%m'))
    counts = observed.groupby(['symbol', 'month']).trade_date.nunique()
    coverage = [{'symbol': symbol, 'month': month, 'days': int(days)}
                for (symbol, month), days in counts.items()]
    issues = [{'field': field, 'value': report[field]} for field in ISSUE_FIELDS if report.get(field)]
    return {
        'sample_rows': report['rows'], 'coverage': coverage, 'quality_source': 'sample',
        'quality': {'status': report['status'], 'issues': issues},
        'coverage_start': report['start'], 'coverage_end': report['end'],
        'coverage_basis': '内置四标的演示样本 · 按月统计已记录的交易日期',
        'frequency': '1d', 'price_mode': 'synthetic',
    }


def _registry_coverage(manifest):
    coverage = []
    if isinstance(manifest.get('coverage'), list):
        for cell in manifest['coverage']:
            cell = _mapping(cell)
            symbol, month, days = cell.get('symbol'), cell.get('month'), _count(cell.get('days'))
            if isinstance(symbol, str) and isinstance(month, str) and re.fullmatch(r'\d{4}-\d{2}', month) and days is not None:
                coverage.append({'symbol': symbol, 'month': month, 'days': days})
    fields = ('start_date', 'end_date', 'frequency', 'price_mode', 'source_kind', 'redistribution')
    return {
        'symbols': _strings(manifest.get('symbols')),
        'quality_source': 'registry' if manifest.get('quality_status') not in (None, '', 'unknown') else 'unknown',
        'coverage': coverage, 'quality': {'status': manifest.get('quality_status') or 'unknown', 'issues': []},
        'coverage_basis': '登记清单' if coverage else None,
        'coverage_start': manifest.get(fields[0]), 'coverage_end': manifest.get(fields[1]),
        **{field: manifest.get(field) for field in fields[2:]},
        'capabilities': _strings(manifest.get('capabilities')),
    }


@router.get('')
def datasets(store=Depends(get_run_store)):
    entries, _, _, _ = _inventory(store, counts=True)
    return {'items': list(entries.values()), 'next_cursor': None}


@router.get('/local-daily/symbols')
def dataset_symbols(q: str = Query('', max_length=80), limit: int = Query(50, ge=1, le=100)):
    if resolve_capability_mode() is CapabilityMode.PUBLIC or not local_catalog.count():
        raise HTTPException(404, detail={'code': 'DATASET_NOT_FOUND', 'message': '数据集或版本不存在'})
    return {'items': local_catalog.search(q, limit)}


@router.get('/{dataset_id}')
def dataset(dataset_id: str, version: str | None = None, store=Depends(get_run_store)):
    entry, manifest, lineage, names = _detail_entry(store, dataset_id, version, counts=True)
    if entry['source'] == 'local_data':
        coverage = local_catalog.classified_coverage()
        return {**entry, **coverage, 'as_of': coverage['latest_date'],
                'symbol_count': coverage['total_symbols'], 'symbols': [],
                'symbols_sample': list(local_catalog.symbols()[:20]), 'coverage': [],
                'quality_source': 'not_computed', 'quality': {'status': 'unknown', 'issues': []},
                'frequency': '1d', 'price_mode': 'qfq', 'capabilities': [], 'runs': lineage[:50]}
    detail = _registry_coverage(manifest)
    if manifest.get('source_kind') == dataset_imports.SOURCE_KIND:
        preview = dataset_imports.version_preview(state_root() / 'dataset_registry', dataset_id, entry['version'])
        detail.update(data_available=preview is not None, import_preview=preview)
        if preview:
            quality = preview['quality']
            detail.update(symbols=preview['symbols'], quality={
                'status': quality['status'], 'issues': [{'field': field, 'value': quality[field]}
                                                       for field in ISSUE_FIELDS if quality.get(field)],
            })
    if entry.get('scope') == 'manifest_only':
        detail.update(quality={'status': 'warning', 'issues': []}, coverage=[], coverage_basis=None)
    detail['symbols'] = sorted(set(detail['symbols']).union(names))
    if dataset_id == DEMO_ID:
        sample = _demo_coverage()
        if detail['quality_source'] == 'registry':
            sample.pop('quality')
            sample.pop('quality_source')
        detail.update(sample)
        if not detail['symbols']:
            detail['symbols'] = sorted({cell['symbol'] for cell in sample['coverage']})
    runs = [run for run in lineage if run['version'] == entry['version']][:50]
    return {'scope': 'registry' if manifest else 'archive', **entry, **detail, 'runs': runs}


@router.get('/{dataset_id}/coverage')
def dataset_coverage(dataset_id: str, version: str | None = None, store=Depends(get_run_store)):
    return {'items': dataset(dataset_id, version, store)['coverage']}


@router.get('/{dataset_id}/runs')
def dataset_runs(dataset_id: str, version: str | None = None, store=Depends(get_run_store)):
    entry, _, lineage, _ = _detail_entry(store, dataset_id, version)
    if version is not None and entry['source'] != 'local_data':
        lineage = [run for run in lineage if run['version'] == entry['version']]
    return {'items': lineage[:50], 'next_cursor': None}
