"""Read-only research threads derived from archived web runs."""

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from itertools import combinations
import math
from statistics import mean
from urllib.parse import quote, urlencode

from api.deps import run_metadata
from portfolio_app.research_manifest import compare_run_manifests

from .portfolio_view import portfolio_baseline
from .run_integrity import archive_restriction


STAGES = ('dataset', 'factor', 'strategy', 'portfolio', 'experiment', 'showcase')
RUN_STAGES = {'factor', 'strategy', 'portfolio'}


def _mapping(value):
    return value if isinstance(value, dict) else {}


def _rows(value):
    return [row for row in value if isinstance(row, dict)] if isinstance(value, list) else []


def _date(run):
    date = datetime.fromisoformat(run['created_at'])
    return date.replace(tzinfo=timezone.utc) if date.tzinfo is None else date


def _context_key(run):
    context = run['context']
    return context.get('dataset_id'), context.get('as_of')


def _stage(run):
    if run['kind'] == 'portfolio' and run['context'].get('source_factor_run_id'):
        config = _mapping(_mapping(portfolio_baseline(run['result'])).get('config'))
        if config.get('strategy_key') == 'factor_rank':
            return 'strategy'
    return run['kind']


def _archive_blocks(run):
    result = run['result']
    baseline = _mapping(portfolio_baseline(result))
    payload = _mapping(result.get('result_payload'))
    return (payload or result) if run['kind'] == 'factor' else result, baseline, payload


def _symbols(run):
    result, baseline, _ = _archive_blocks(run)
    values = run['context'].get('symbols') or _mapping(baseline.get('inputs')).get('symbols')
    if not values and run['kind'] == 'factor':
        values = [row.get('symbol') for row in _rows(result.get('detail'))]
    return tuple(sorted({symbol for symbol in values if isinstance(symbol, str) and symbol})) if isinstance(values, (list, tuple)) else ()


def _group_key(run):
    result, baseline, payload = _archive_blocks(run)
    config = _mapping(result.get('config')) or _mapping(baseline.get('config'))
    manifest = _mapping(_mapping(payload.get('archive')).get('manifest'))
    strategy = _mapping(manifest.get('strategy')).get('strategy_id') or config.get('strategy_key')
    identity = (config.get('factor_id') if run['kind'] == 'factor' else
                strategy or result.get('strategy_id') or config.get('strategy_id'))
    dataset, as_of = _context_key(run)
    symbols = _symbols(run)
    if all(isinstance(value, str) and value for value in (dataset, as_of, identity)) and symbols:
        context = run['context']
        # Legacy runs with missing dimensions cannot stand in for a known version or basis.
        dimensions = tuple(context.get(key) for key in ('version', 'price_mode', 'bar_period'))
        if all(value is None or isinstance(value, str) for value in dimensions):
            return dataset, as_of, *dimensions, symbols, run['kind'], identity
    return None


def _parents(run):
    result, baseline, payload = _archive_blocks(run)
    config = _mapping(baseline.get('config'))
    sources = (run, run['context'], result, payload, baseline, config, _mapping(config.get('factor_source')))
    return dict.fromkeys(source[field] for source in sources for field in ('parent_run_id', 'source_factor_run_id')
                         if isinstance(source.get(field), str) and source[field])


def _number(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) else None


def _headline(run):
    if archive_restriction(run):
        return []
    result, baseline, _ = _archive_blocks(run)
    if run['kind'] == 'factor':
        analysis = _mapping(result.get('analysis'))
        values = [_number(row.get('ic')) for row in _rows(analysis.get('ic_series')) if row.get('status') == 'ok']
        values = [value for value in values if value is not None]
        return [{'key': 'ic_mean', 'label': 'IC 均值', 'value': mean(values) if values else None, 'format': 'ratio3'}]
    metrics = _mapping(baseline.get('metrics')) or _mapping(result.get('metrics'))
    return [{'key': 'total_return', 'label': '组合收益' if run['kind'] == 'portfolio' else '区间收益',
             'value': _number(metrics.get('total_return')), 'format': 'percent'}]


def _research_status(restriction, default):
    if restriction:
        return 'blocked' if restriction[0] == 'ARCHIVE_BLOCKED' else 'stale'
    return default


def _node(stage, run, dataset_ready):
    if run is not None:
        restriction = archive_restriction(run)
        return {'stage': stage, 'status': _research_status(restriction, 'ready'), 'run_id': run['run_id'],
                'updated_at': run['created_at'], 'headline': _headline(run),
                'blockers': [{'code': restriction[0], 'text': restriction[1]}] if restriction else []}
    ready = stage == 'dataset' and dataset_ready
    return {'stage': stage, 'status': 'ready' if ready else 'missing', 'run_id': None,
            'updated_at': None, 'headline': [], 'blockers': []}


def _same_input_context(parent, child):
    source = parent['context']
    target = child['context']
    return (
        _context_key(parent) == _context_key(child)
        and all(isinstance(value, str) and value for value in _context_key(parent))
        and source.get('version') == target.get('version')
        and all(source.get(key) is None or target.get(key) is None or source[key] == target[key]
                for key in ('price_mode', 'bar_period'))
    )


def linked_portfolios(store, strategy):
    """Find explicit child archives, including records outside the first page."""
    cursor = None
    while True:
        page = store.list(kind='portfolio', limit=500, cursor=cursor)
        for item in page['items']:
            if not _same_input_context(strategy, item):
                continue
            child = store.get(item['run_id'])
            if (child and strategy['run_id'] in _parents(child)
                    and _symbols(strategy) and _symbols(strategy) == _symbols(child)):
                yield child
        cursor = page['next_cursor']
        if cursor is None:
            break


def _group_runs(store):
    runs = {}
    cursor = None
    while True:
        page = store.list(limit=500, cursor=cursor)
        for summary in page['items']:
            run = store.get(summary['run_id'])
            if run and run.get('kind') in RUN_STAGES:
                runs[run['run_id']] = run
        cursor = page['next_cursor']
        if cursor is None:
            break

    roots = {run_id: run_id for run_id in runs}

    def root(run_id):
        while roots[run_id] != run_id:
            roots[run_id] = roots[roots[run_id]]
            run_id = roots[run_id]
        return run_id

    edges = []
    linked = set()
    parents = {run_id: _parents(run) for run_id, run in runs.items()}
    for child_id, parent_ids in parents.items():
        child = runs[child_id]
        for parent_id in parent_ids:
            parent = runs.get(parent_id)
            if parent is None or parent_id == child_id or not _same_input_context(parent, child):
                continue
            if parent['kind'] == 'strategy' and child['kind'] == 'portfolio':
                if not _symbols(parent) or _symbols(parent) != _symbols(child):
                    continue
            if _stage(child) != child['kind'] and (parent['kind'] != 'factor'
                    or child['context']['source_factor_run_id'] != parent_id):
                continue
            roots[root(child_id)] = root(parent_id)
            linked.update((parent_id, child_id))
            edges.append((parent_id, child_id))

    # Fall back only for runs without declared or accepted links. Anchor each
    # window at its first run so a sequence of short gaps cannot span days.
    windows = {}
    ordered = sorted(runs.values(), key=lambda run: (_date(run), run['run_id']))
    for run in ordered:
        run_id = run['run_id']
        key = _group_key(run)
        if run_id in linked or parents[run_id] or key is None:
            continue
        first = windows.get(key)
        if first is None or _date(run) - _date(first) > timedelta(hours=24):
            windows[key] = run
        else:
            roots[run_id] = first['run_id']

    groups = defaultdict(list)
    for run in ordered:
        groups[root(run['run_id'])].append(run)
    by_group = defaultdict(list)
    for parent, child in edges:
        by_group[root(child)].append({'from': f"{_stage(runs[parent])}:{parent}",
                                      'to': f"{_stage(runs[child])}:{child}", 'kind': 'derived_from'})
    return [(group, by_group[key]) for key, group in groups.items()]


def _next_action(by_stage, members, context):
    if not context.get('dataset_id'):
        return {'stage': 'dataset', 'label': '先选数据集', 'reason': '缺少归档数据集', 'href': '/data'}
    for stage in ('factor', 'strategy', 'portfolio'):
        if stage in by_stage and (restriction := archive_restriction(by_stage[stage])):
            code, reason = restriction
            if code == 'ARCHIVE_BLOCKED':
                href = '/runs/' + quote(by_stage[stage]['run_id'], safe='')
                return {'stage': stage, 'label': '查看归档限制', 'reason': reason, 'href': href}
            href = '/factors' if stage == 'factor' else f'/{stage}'
            return {'stage': stage, 'label': '重跑', 'reason': reason, 'href': href}
    if 'strategy' in by_stage and by_stage['strategy']['kind'] == 'strategy' and 'portfolio' not in by_stage:
        run_id = by_stage['strategy']['run_id']
        return {'stage': 'portfolio', 'label': '查看关联组合', 'reason': '按所选策略查询关联的组合归档',
                'href': '/portfolio?' + urlencode({'from_run': run_id})}
    for recent, older in combinations(reversed(members), 2):
        if recent['kind'] != older['kind'] or archive_restriction(recent) or archive_restriction(older):
            continue
        try:
            comparable = compare_run_manifests([recent['manifest'], older['manifest']])['ranking_allowed']
        except (TypeError, KeyError, ValueError):
            comparable = False
        if comparable:
            return {'stage': 'experiment', 'label': '去实验对比', 'reason': '存在两个清单可比的运行',
                    'href': '/experiments?' + urlencode({'kind': recent['kind'], 'runs': f"{recent['run_id']},{older['run_id']}"})}
    return None


def _run_title(run):
    result, _, payload = _archive_blocks(run)
    title = result.get('title')
    if run['kind'] == 'strategy':
        archive = _mapping(_mapping(payload.get('archive')).get('manifest'))
        config = _mapping(_mapping(archive.get('strategy')).get('config'))
        name = config.get('display_name')
        symbols = _symbols(run)
        if title:
            return title
        if name:
            return f'{name} · {symbols[0]}' if len(symbols) == 1 else name
    if run['kind'] == 'factor' and _mapping(result.get('config')).get('factor_id') == 'basic.return_5d':
        return '5 日收益率因子'
    return title or (run.get('title') if run.get('title') != f"{run['kind']} {run['run_id']}" else None) or run['run_id']


def _view(members, edges):
    first, last = members[0], members[-1]
    meta = run_metadata(last)
    context = meta['context']
    linked_strategies = {edge['to'].removeprefix('strategy:') for edge in edges
                         if edge['from'].startswith('factor:') and edge['to'].startswith('strategy:')}
    by_stage = {(_stage(run) if run['run_id'] in linked_strategies else run['kind']): run for run in members}
    symbols = sorted({symbol for run in members for symbol in _symbols(run)})
    title = _run_title(last)
    if edges and 'strategy' in by_stage and 'portfolio' in by_stage:
        title = f"{_run_title(by_stage['strategy'])} → {_run_title(by_stage['portfolio'])}"
    elif linked_strategies and 'factor' in by_stage:
        title = f"{_run_title(by_stage['factor'])} → {_run_title(by_stage['strategy'])}"
    return {
        'schema': 'thread-view.v1', 'thread_id': 'th-' + first['run_id'], 'title': title,
        'dataset': {**{key: context.get(key) for key in ('dataset_id', 'version', 'as_of')}, 'quality': None},
        'scope': {'symbols': symbols, 'bar_period': context.get('bar_period'), 'price_mode': context.get('price_mode')},
        'created_at': first['created_at'], 'updated_at': last['created_at'],
        'nodes': [_node(stage, by_stage.get(stage), bool(context.get('dataset_id') and context.get('as_of')))
                  for stage in STAGES],
        'edges': edges, 'next_action': _next_action(by_stage, members, context),
        'runs': [{**{key: run.get(key) for key in ('run_id', 'kind', 'created_at')},
                  'status': _research_status(archive_restriction(run), run['status']),
                  'title': _run_title(run), 'headline': _headline(run)} for run in reversed(members)],
    }


def list_threads(store, *, dataset_id=None, limit=50):
    groups = _group_runs(store)
    groups.sort(key=lambda group: (_date(group[0][-1]), group[0][-1]['run_id']), reverse=True)
    views = (_view(members, edges) for members, edges in groups
             if dataset_id is None or _context_key(members[-1])[0] == dataset_id)
    result = []
    for view in views:
        result.append({key: view[key] for key in
                       ('thread_id', 'title', 'dataset', 'scope', 'updated_at', 'nodes', 'next_action')})
        if len(result) == limit:
            break
    return result


def build_thread_view(store, thread_id):
    for members, edges in _group_runs(store):
        if thread_id == 'th-' + members[0]['run_id']:
            return _view(members, edges)
    return None
