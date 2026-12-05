"""Project summaries composed from the reviewed public evidence bundle."""
from functools import lru_cache
import os
from pathlib import Path
from threading import Lock

from fastapi import APIRouter, Depends, HTTPException, Response

from api.services.showcase_figures import showcase_charts
from portfolio_app.project_artifact_registry import read_project_artifact

from portfolio_app.project_dossiers import build_project_dossiers
from portfolio_app.project_evidence import build_project_evidence
from portfolio_app.showcase import SHOWCASE_ARTIFACTS, build_strategy_showcases


ROOT = Path(__file__).resolve().parents[2]
router = APIRouter(prefix='/api/showcase')
METRICS = {
    'annual_return': ('年化收益', 'percent'),
    'sharpe': ('夏普', 'decimal'),
    'max_drawdown': ('最大回撤', 'percent'),
}


EVIDENCE_FILES = tuple(relative for group in SHOWCASE_ARTIFACTS.values() for _, relative in group)
_projection_lock = Lock()


def evidence_root() -> Path:
    configured = os.environ.get('PORTFOLIO_EVIDENCE_ROOT')
    return Path(configured).expanduser() if configured else ROOT


def _stamp(path):
    try:
        stat = path.stat()
    except OSError:
        return None
    return stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size


@lru_cache(maxsize=8)
def _public_projection(root, _revision):
    cards = build_strategy_showcases(root, public_only=True)
    dossiers = {item['model_id']: item for item in build_project_dossiers(root)}
    evidence = {card['model_id']: build_project_evidence(root, card) for card in cards}
    charts = {key: showcase_charts(key, evidence[key], {item['artifact_id'] for item in dossier['artifacts']})
              for key, dossier in dossiers.items()}
    return cards, dossiers, evidence, charts


def _public_bundle(root):
    # Reuse the reviewed projection while the allowlisted input files stay unchanged.
    revision = tuple(_stamp(root / relative) for relative in EVIDENCE_FILES)
    with _projection_lock:
        return _public_projection(root, revision)


def _summary(card, charts):
    count = len(card['evidence_layers'])
    return {
        'project_id': card['model_id'], 'title': card['title'], 'question': card['research_question'],
        'status': card['status'], 'status_label': card['status_label'],
        'evidence_count': count, 'summary_available': bool(count), 'disclosure': 'public_redacted',
        'evidence_series': bool(charts),
    }


def _evidence_card(layer):
    metrics = []
    for key, value in layer['metrics'].items():
        label, format_name = METRICS[key]
        metrics.append({'key': key, 'label': label, 'value': value, 'format': format_name,
                        'display': f'{value:.2%}' if format_name == 'percent' else f'{value:.2f}'})
    return {
        'id': layer['key'], 'label': layer['label'], 'status': layer['status'],
        'status_label': layer['status_label'], 'period': layer['period'],
        'cost_assumption': layer['cost_assumption'], 'metrics': metrics,
        'limitations': [layer['limitations']] if layer['limitations'] else [],
    }


def _claim(summary, evidence):
    if not evidence:
        return {'text': '此副本暂无经过审查的公开结果。', 'evidence_ids': []}
    first = evidence[0]
    if summary['status'] == 'review_required':
        text = f"{first['label']}仍需复核，研究验收未通过。"
    elif first['metrics']:
        headline = '、'.join(f"{item['label']} {item['display']}" for item in first['metrics'])
        text = f"{first['label']}显示{headline}。"
    else:
        text = first['status_label'] + '。'
    return {'text': text, 'evidence_ids': [first['id']]}


@router.get('')
def showcase(root=Depends(evidence_root)):
    cards, _, _, charts = _public_bundle(root)
    return {'items': [_summary(card, charts[card['model_id']]) for card in cards]}


@router.get('/{project_id}')
def project(project_id: str, root=Depends(evidence_root)):
    if project_id not in SHOWCASE_ARTIFACTS:
        raise HTTPException(404, detail={'code': 'PROJECT_NOT_FOUND', 'message': '作品不存在'})
    cards, dossiers, raw_evidence, charts = _public_bundle(root)
    card = next(card for card in cards if card['model_id'] == project_id)
    dossier = dossiers[project_id]
    figures = charts[project_id]
    summary = _summary(card, figures)
    evidence = [_evidence_card(layer) for layer in raw_evidence[project_id]['layers']]
    artifacts = []
    if figures:
        for item in dossier['artifacts']:
            identifier = item['artifact_id']
            try:
                size = len(read_project_artifact(root, identifier))
            except ValueError:
                continue
            filename = f'{identifier}.csv'
            artifacts.append({'label': item['label'], 'available': True, 'filename': filename, 'size': size,
                              'download_url': f'/api/showcase/{project_id}/artifacts/{filename}'})
    return {
        **summary, 'claims': [_claim(summary, evidence)], 'evidence': evidence,
        'method': {
            'data': dossier['data_summary'], 'steps': card['methods'], 'engine': None,
        },
        'limitations': dossier['limitations'],
        'artifacts': artifacts, 'charts': figures,
    }


@router.get('/{project_id}/artifacts/{filename:path}')
def artifact(project_id: str, filename: str, root=Depends(evidence_root)):
    if project_id not in SHOWCASE_ARTIFACTS:
        raise HTTPException(404, detail={'code': 'PROJECT_NOT_FOUND', 'message': '作品不存在'})
    if not filename or '/' in filename or '\\' in filename or '..' in filename:
        raise HTTPException(400, detail={'code': 'INVALID_ARTIFACT_NAME', 'message': '产物名称无效'})
    allowed = {Path(relative).name for _, relative in SHOWCASE_ARTIFACTS[project_id]}
    if filename not in allowed:
        raise HTTPException(404, detail={'code': 'ARTIFACT_NOT_FOUND', 'message': '产物不存在'})
    _, _, _, charts = _public_bundle(root)
    if not charts[project_id]:
        raise HTTPException(404, detail={'code': 'ARTIFACT_NOT_FOUND', 'message': '没有可下载的公开序列产物'})
    try:
        content = read_project_artifact(root, filename.removesuffix('.csv'))
    except ValueError:
        raise HTTPException(404, detail={'code': 'ARTIFACT_NOT_FOUND', 'message': '产物不可用'})
    return Response(content, media_type='text/csv', headers={
        'Content-Disposition': f'attachment; filename="{filename}"',
        'Cache-Control': 'private, no-store',
        'X-Content-Type-Options': 'nosniff',
    })
