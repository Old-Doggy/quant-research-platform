"""Research-use restrictions shared by archived-run consumers."""

from .portfolio_view import portfolio_baseline


def archive_restriction(run):
    result = run.get('result') or {}
    payload = result.get('result_payload') or result
    baseline = (portfolio_baseline(result) or {}) if run['kind'] == 'portfolio' else {}
    for source in (result, payload, baseline):
        integrity = source.get('integrity') if isinstance(source, dict) else None
        if isinstance(integrity, dict) and integrity.get('status') == 'BLOCKED':
            return ('ARCHIVE_BLOCKED', '归档未通过研究完整性核验，结论不可引用')
    for source in (run['context'], result):
        reason = source.get('stale_reason')
        if isinstance(reason, str) and reason:
            return ('ARCHIVE_STALE', reason)
        if source.get('status') == 'stale':
            return ('ARCHIVE_STALE', '归档标记为已过期')
    return None
