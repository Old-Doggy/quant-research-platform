"""Root-keyed singleton and disclosure adaptation for API metadata."""
from functools import lru_cache
import re

from portfolio_app.capability_mode import CapabilityMode, resolve_capability_mode
from portfolio_app.research_manifest import export_run_manifest, valid_manifest
from portfolio_app.web_state import web_runs_root

from api.services.run_store import RunStore


@lru_cache(maxsize=8)
def _store(root):
    return RunStore(root)


def get_run_store():
    return _store(web_runs_root())


def run_metadata(run):
    public = resolve_capability_mode() is CapabilityMode.PUBLIC
    context = {key: value for key, value in run['context'].items()
               if key in {'dataset_id', 'version', 'as_of', 'bar_period', 'price_mode', 'symbols'}}
    if not public:
        context.update({key: run['context'][key] for key in ('source', 'display_name') if key in run['context']})
    if public:
        context = {key: value for key, value in context.items()
                   if key != 'version' or re.fullmatch(r'v[0-9]+', str(value))}
    result = {key: run[key] for key in ('run_id', 'kind', 'status', 'created_at', 'duration_ms', 'title', 'tags')}
    result['context'] = context
    if 'manifest' in run:
        manifest = run['manifest']
        if public:
            result['manifest'] = (export_run_manifest(manifest, mode='public_redacted', local_access=False)
                                  if valid_manifest(manifest) else
                                  {'disclosure': 'public_redacted', 'reproducibility': 'Local provenance retained; public fingerprints withheld.'})
        elif isinstance(manifest, dict):
            result['manifest'] = {key: manifest[key] for key in ('schema_version', 'checksum', 'hashes') if key in manifest}
        else:
            result['manifest'] = None
    return result
