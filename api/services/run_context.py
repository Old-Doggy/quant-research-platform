"""Extract dataset identity only from documented result payload fields."""
from collections.abc import Mapping
from dataclasses import fields, is_dataclass
from datetime import date, datetime


def _mapping(value):
    if isinstance(value, Mapping):
        return value
    if is_dataclass(value) and not isinstance(value, type):
        return {field.name: getattr(value, field.name) for field in fields(value)}
    return {}


def _text(value):
    if value is None:
        return None
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return str(value)


def extract_context(payload):
    payload = _mapping(payload)
    result = _mapping(payload.get('result_payload'))
    archive = _mapping(result.get('archive'))
    dataset = _mapping(_mapping(archive.get('manifest')).get('dataset'))
    if dataset.get('dataset_id'):
        context = dict(dataset_id=_text(dataset.get('dataset_id')), version=_text(dataset.get('data_version')),
                       as_of=_text(dataset.get('coverage_end')), source='strategy_archive')
        if dataset.get('symbol'):
            context['symbols'] = [_text(dataset['symbol'])]
        return context

    inputs = _mapping(_mapping(payload.get('baseline')).get('inputs'))
    dataset = _mapping(inputs.get('dataset'))
    if dataset.get('dataset_id'):
        sessions = inputs.get('sessions') or []
        context = dict(dataset_id=_text(dataset.get('dataset_id')), version=_text(dataset.get('version')),
                       as_of=_text(sessions[-1]) if len(sessions) else None, source='portfolio_inputs')
        if inputs.get('symbols'):
            context['symbols'] = [_text(symbol) for symbol in inputs['symbols']]
        return context

    config = _mapping(payload.get('config'))
    if config.get('dataset_id'):
        return dict(dataset_id=_text(config.get('dataset_id')), version=_text(config.get('data_version')),
                    as_of=_text(config.get('date_end')), source='factor_config')

    for manifest in (payload.get('run_manifest'), inputs.get('run_manifest')):
        processing = _mapping(_mapping(manifest).get('processing'))
        dataset = _mapping(processing.get('dataset_version'))
        if dataset.get('dataset_id'):
            return dict(dataset_id=_text(dataset.get('dataset_id')), version=_text(dataset.get('version')),
                        as_of=None, source='run_manifest')
    return dict(dataset_id=None, version=None, as_of=None, source='unavailable')
