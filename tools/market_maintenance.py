"""Publish a local coverage snapshot and review or prune expired updater backups."""

import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import shutil
import sys

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from api.services.local_catalog import classified_coverage
from api.services.dataset_imports import protected_root
from portfolio_app.market_update.jobs import local_updater
from portfolio_app.market_update.storage import atomic_json
from portfolio_app.state_paths import state_root

JOB_ID = re.compile(r'[0-9a-f]{32}')
# These pre-update files reproduce the archived M21 input fingerprint.
RESEARCH_BACKUPS = {'45e01f130aa644eba78d054d21d44ed1', 'f4299b8b4878463da09ff243387bdbb6'}


def maintenance_path(storage, name):
    path = storage.runtime / name
    registry = (state_root() / 'dataset_registry').resolve()
    if (protected_root(path) != path or path.is_relative_to(registry)
            or registry.is_relative_to(path) or path.is_relative_to(storage.data_root)):
        raise ValueError('maintenance path overlaps protected storage or is redirected')
    return path


def publish_snapshot(storage):
    audit = maintenance_path(storage, 'audit')
    path = audit / 'latest.json'
    if path.resolve() != path:
        raise ValueError('audit file is redirected')
    snapshot = {'generated_at': datetime.now(timezone.utc).isoformat(), **classified_coverage()}
    atomic_json(path, snapshot)
    return snapshot


def prune_backups(storage, *, days=90, recent=10, keep=(), apply=False, now=None):
    if days < 1 or recent < 1 or any(not JOB_ID.fullmatch(job) for job in keep):
        raise ValueError('invalid retention criteria')
    root = maintenance_path(storage, 'backup')
    cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=days)
    with storage.lock(recover=False):
        if any((storage.runtime / 'staging').glob('*/pending*.json')):
            raise ValueError('pending updater transaction; finish recovery before pruning')
        candidates = sorted(
            ((path.stat().st_mtime, path) for path in root.glob('*')
             if JOB_ID.fullmatch(path.name) and path.is_dir() and path.resolve() == path),
            reverse=True,
        )
        protected = RESEARCH_BACKUPS | set(keep)
        expired = [path for stamp, path in candidates[recent:]
                   if stamp < cutoff.timestamp() and path.name not in protected]
        for path in expired if apply else ():
            shutil.rmtree(path)
    return [path.name for path in expired]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    sub.add_parser('snapshot')
    prune = sub.add_parser('prune')
    prune.add_argument('--days', type=int, default=90)
    prune.add_argument('--recent', type=int, default=10)
    prune.add_argument('--keep', action='append', default=[])
    prune.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    storage = local_updater().storage
    maintenance_path(storage, 'audit' if args.action == 'snapshot' else 'backup')
    if args.action == 'snapshot':
        with storage.lock(recover=False):
            result = publish_snapshot(storage)
    else:
        result = {'applied': args.apply, 'expired_jobs': prune_backups(
            storage, days=args.days, recent=args.recent, keep=args.keep, apply=args.apply)}
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
