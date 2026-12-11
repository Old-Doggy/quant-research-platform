import base64
import binascii
import json
import math
import re
from datetime import date as calendar_date

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import HTMLResponse, JSONResponse
from api.services.experiments import strategy_title

from api.deps import get_run_store, run_metadata
from api.schemas.run import RunDetail, RunPage
from api.schemas.view import PortfolioView, StrategyView
from api.services.portfolio_view import (
    TABLE_FIELDS as PORTFOLIO_TABLE_FIELDS,
    build_portfolio_view, portfolio_baseline, portfolio_curve, portfolio_table_rows,
)
from api.services.factor_details import ic_section
from api.services.factor_view import _number as factor_number, build_factor_view
from api.services.report_html import plotly_source, render_report
from api.services.run_integrity import archive_restriction
from api.services.threads import linked_portfolios
from api.services.view_models import build_strategy_view
from portfolio_app.capability_mode import CapabilityMode, resolve_capability_mode
from portfolio_app.research_manifest import valid_manifest


router = APIRouter(prefix='/api/runs')

_VIEW_BUILDERS = {'strategy': build_strategy_view, 'factor': build_factor_view, 'portfolio': build_portfolio_view}
_SERIES = {'nav', 'benchmark_nav', 'drawdown', 'daily_return'}
_TABLE_FIELDS = {
    'trades': {'symbol': '标的', 'side': '方向', 'decision_date': '决策日期',
               'effective_date': '成交日期', 'status': '状态', 'quantity': '数量',
               'price': '价格', 'reason_text_public': '原因'},
    'positions': {'date': '日期', 'symbol': '标的', 'quantity': '数量',
                  'cash': '现金', 'market_value': '市值'},
}


def _stored_run(store, run_id):
    run = store.get(run_id)
    if run is None:
        raise HTTPException(404, detail={'code': 'RUN_NOT_FOUND', 'message': '运行不存在或记录已损坏'})
    return run


def _portfolio_archive(run):
    archive = portfolio_baseline(run['result'])
    if archive is None:
        raise HTTPException(422, detail={'code': 'INVALID_REQUEST', 'message': '组合运行缺少归档'})
    return archive


def _downsample(points):
    if len(points) <= 2000:
        return points
    selected = {0, len(points) - 1}
    interior = len(points) - 2
    for bucket in range(999):
        start = 1 + interior * bucket // 999
        end = 1 + interior * (bucket + 1) // 999
        valid = [index for index in range(start, end)
                 if isinstance(points[index]['y'], (int, float))
                 and not isinstance(points[index]['y'], bool)
                 and math.isfinite(points[index]['y'])]
        if valid:
            selected.add(min(valid, key=lambda index: points[index]['y']))
            selected.add(max(valid, key=lambda index: points[index]['y']))
        elif start < end:
            selected.add(start)
    return [points[index] for index in sorted(selected)]


@router.get('/{run_id}/series/{name}')
def get_run_series(run_id: str, name: str, store=Depends(get_run_store)):
    run = _stored_run(store, run_id)
    if run['kind'] == 'portfolio' and name in {'nav', 'drawdown'}:
        curve = portfolio_curve(_portfolio_archive(run))
    elif run['kind'] == 'strategy' and name in _SERIES:
        payload = run['result'].get('result_payload') or {}
        curve = (payload.get('performance') or {}).get('curve') or []
    else:
        raise HTTPException(422, detail={'code': 'INVALID_REQUEST', 'message': '序列名称无效'})
    points = [{'x': row.get('date'), 'y': row.get(name)} for row in curve if name in row]
    sampled = _downsample(points)
    return {'points': sampled, 'downsample': len(sampled) < len(points)}


@router.get('/{run_id}/tables/{name}')
def get_run_table(run_id: str, name: str, limit: int = Query(25, ge=1, le=200),
                  cursor: str | None = None, index: int | None = Query(None, ge=0),
                  date: str | None = None, store=Depends(get_run_store)):
    run = _stored_run(store, run_id)
    if run['kind'] == 'factor' and name == 'ic':
        try:
            if date is None or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', date) or cursor is not None or index is not None:
                raise ValueError
            calendar_date.fromisoformat(date)
        except ValueError:
            raise HTTPException(422, detail={'code': 'INVALID_REQUEST', 'message': '请提供有效的交易日期'})
        return ic_section(run['result'], date, limit, factor_number)
    if run['kind'] == 'portfolio' and name in PORTFOLIO_TABLE_FIELDS:
        rows = portfolio_table_rows(_portfolio_archive(run), name)
        labels = PORTFOLIO_TABLE_FIELDS[name]
    elif run['kind'] == 'strategy' and name in _TABLE_FIELDS:
        payload = run['result'].get('result_payload') or {}
        rows = (payload.get('details') or {}).get(name) or []
        labels = _TABLE_FIELDS[name]
        manifest = run.get('manifest') or {}
        if name == 'positions' and (manifest.get('engine') or {}).get('identity') == 'single-stock-close-proxy.v1':
            # This engine uses binary exposure for NAV. Its one-share events
            # produce nominal cash, which cannot be reconciled to that NAV.
            rows = [{'date': row.get('date'), 'symbol': row.get('symbol'),
                     'normalized_position': int(row['quantity'] > 0) if row.get('quantity') is not None else None,
                     'nominal_cash': row.get('cash')} for row in rows]
            labels = {'date': '日期', 'symbol': '标的', 'normalized_position': '归一化仓位（0–1）',
                      'nominal_cash': '名义现金（代理模型）'}
    else:
        raise HTTPException(422, detail={'code': 'INVALID_REQUEST', 'message': '表名称无效'})
    offset = 0
    if index is not None:
        if run['kind'] != 'strategy' or name != 'trades' or cursor is not None or index >= len(rows):
            raise HTTPException(422, detail={'code': 'INVALID_REQUEST', 'message': '交易行索引无效'})
        offset = index // limit * limit
    if cursor is not None:
        try:
            decoded = base64.b64decode(cursor.encode('ascii'), altchars=b'-_', validate=True)
            cursor_data = json.loads(decoded)
            offset = cursor_data['offset']
            if (cursor_data['run_id'] != run_id or cursor_data['name'] != name
                    or type(offset) is not int or not 0 < offset < len(rows)):
                raise ValueError('invalid cursor')
        except (ValueError, KeyError, TypeError, UnicodeError, binascii.Error):
            raise HTTPException(400, detail={'code': 'INVALID_CURSOR', 'message': '分页游标无效'})
    fields = [key for key in labels if any(key in row for row in rows)]
    page = [{key: row.get(key) for key in fields} for row in rows[offset:offset + limit]]
    next_offset = offset + len(page)
    next_cursor = None
    if next_offset < len(rows):
        value = {'run_id': run_id, 'name': name, 'offset': next_offset}
        next_cursor = base64.urlsafe_b64encode(json.dumps(value).encode('utf-8')).decode('ascii')
    return {'columns': [{'key': key, 'label': labels[key]} for key in fields],
            'rows': page, 'next_cursor': next_cursor, 'offset': offset}


def _replacement_badge(run, baseline, store):
    integrity = baseline.get('integrity') or {}
    target_id = integrity.get('superseded_by')
    if (integrity.get('status') != 'BLOCKED' or not isinstance(target_id, str)
            or not target_id or target_id == run['run_id']
            or resolve_capability_mode() is CapabilityMode.PUBLIC):
        return None
    target = store.get(target_id)
    target_archive = portfolio_baseline(target['result']) if target and target['kind'] == 'portfolio' else None
    if target_archive and not archive_restriction(target) and valid_manifest(target['manifest']):
        target_integrity = target_archive.get('integrity') or {}
        inputs = baseline.get('inputs') or {}
        target_inputs = target_archive.get('inputs') or {}
        strategy = (baseline.get('config') or {}).get('strategy_key')
        symbols = inputs.get('symbols')
        target_symbols = target_inputs.get('symbols')
        if (target_integrity.get('status') == 'VERIFIED' and target['context'].get('price_mode') == 'raw'
                and strategy and strategy == (target_archive.get('config') or {}).get('strategy_key')
                and inputs.get('sessions') and inputs['sessions'] == target_inputs.get('sessions')
                and isinstance(symbols, list) and isinstance(target_symbols, list)
                and symbols and all(isinstance(symbol, str) for symbol in [*symbols, *target_symbols])
                and set(symbols) == set(target_symbols)):
            return {'kind': 'archive-replacement', 'level': 'info',
                    'text': f'PIT 替代归档 · {target_id}', 'run_id': target_id}
    return {'kind': 'archive-replacement', 'level': 'warn', 'text': 'PIT 替代归档未通过本机核验'}


def _run_view(run, store):
    build_view = _VIEW_BUILDERS.get(run['kind'])
    if build_view is None:
        raise HTTPException(422, detail={'code': 'INVALID_REQUEST', 'message': '仅支持策略、因子和组合运行'})
    baseline = _portfolio_archive(run) if run['kind'] == 'portfolio' else None
    view = build_view(run, run['result'], run['manifest'], run['artifacts'])
    if baseline is not None:
        replacement = _replacement_badge(run, baseline, store)
        if replacement:
            view['badges'].append(replacement)
    return view


@router.get('/{run_id}/view', response_model=PortfolioView | StrategyView)
def get_run_view(run_id: str, store=Depends(get_run_store)):
    return _run_view(_stored_run(store, run_id), store)


@router.get('/{run_id}/report.html', response_class=HTMLResponse)
def get_report_html(run_id: str, store=Depends(get_run_store)):
    run = _stored_run(store, run_id)
    view = _run_view(run, store)
    try:
        source = plotly_source()
    except OSError:
        raise HTTPException(503, detail={'code': 'PLOTLY_UNAVAILABLE', 'message': '本地 Plotly 文件不可用'})
    filename = f"{run['kind']}-{run_id}-{run['created_at'][:10]}.html"
    return HTMLResponse(render_report(view, source), headers={
        'Content-Disposition': f'inline; filename="{filename}"',
        'Cache-Control': 'private, no-store',
    })


@router.get('', response_model=RunPage)
def list_runs(kind: str | None = None, limit: int = Query(50, ge=1, le=500),
              cursor: str | None = None, include_metrics: bool = False, store=Depends(get_run_store)):
    try:
        page = store.list(kind=kind, limit=limit, cursor=cursor)
    except ValueError:
        raise HTTPException(400, detail={'code': 'INVALID_CURSOR', 'message': '分页游标无效'})
    items = [run_metadata(row) for row in page['items']]
    if include_metrics and kind == 'strategy':
        for item in items:
            run = store.get(item['run_id'])
            if run is None:
                continue
            metrics = run['result'].get('metrics') or {}
            item['title'] = strategy_title(run)
            item['comparison_metrics'] = {key: metrics.get(key) for key in ('total_return', 'max_drawdown', 'sharpe')}
        return JSONResponse({**page, 'items': items})
    return {**page, 'items': items}


@router.get('/{run_id}/portfolios')
def get_linked_portfolios(run_id: str, store=Depends(get_run_store)):
    source = _stored_run(store, run_id)
    if source['kind'] != 'strategy':
        raise HTTPException(422, detail={'code': 'INVALID_REQUEST', 'message': '请选择策略运行'})
    items = []
    for child in linked_portfolios(store, source):
        restriction = archive_restriction(child)
        items.append({'run_id': child['run_id'], 'title': child['title'],
                      'restriction': restriction[1] if restriction else None})
    return {'strategy': {'run_id': run_id, 'title': strategy_title(source)}, 'items': items}


@router.get('/{run_id}', response_model=RunDetail)
def get_run(run_id: str, response: Response, store=Depends(get_run_store)):
    run = store.get(run_id)
    if run is None:
        raise HTTPException(404, detail={'code': 'RUN_NOT_FOUND', 'message': '运行不存在或记录已损坏'})
    response.headers['Cache-Control'] = 'private, max-age=3600'
    return run_metadata(run)
