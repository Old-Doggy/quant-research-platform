"""Populate the local web archive with runs from the bundled synthetic samples."""

from pathlib import Path
import sys

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from api.services.factor_demo import RUN_ID as FACTOR_ID, save_factor_demo
from api.services.portfolio_demo import (
    LINKED_RUN_ID, RUN_ID as PORTFOLIO_ID, save_linked_portfolio, save_portfolio_demo,
)
from api.services.run_context import extract_context
from api.services.run_store import RunStore
from api.services.strategy_demo import (
    PARENT_ID, RUN_ID as ALT_ID, build_full_strategy_payload, save_strategy_alt,
)


def save_full_strategy(store):
    payload = build_full_strategy_payload()
    if not store.save(PARENT_ID, kind='strategy', payload=payload, context=extract_context(payload)):
        raise RuntimeError(f'Could not save {PARENT_ID}')


def main():
    store = RunStore()
    demos = (
        (PARENT_ID, 'strategy', save_full_strategy),
        (ALT_ID, 'strategy', save_strategy_alt),
        (FACTOR_ID, 'factor', save_factor_demo),
        (PORTFOLIO_ID, 'portfolio', save_portfolio_demo),
        (LINKED_RUN_ID, 'portfolio', save_linked_portfolio),
    )

    def check(run_id, kind):
        run = store.get(run_id)
        path = store.root / run_id
        if run is None:
            if path.exists() or path.is_symlink():
                raise RuntimeError(f'{run_id} already exists and could not be read')
            return False
        context = run['context']
        if (run['kind'] != kind or context.get('dataset_id') != 'seeded-demo'
                or (run_id == LINKED_RUN_ID and context.get('parent_run_id') != PARENT_ID)):
            raise RuntimeError(f'{run_id} is occupied by another archive')
        return True

    try:
        existing = {run_id: check(run_id, kind) for run_id, kind, _ in demos}
        for run_id, kind, save in demos:
            if not existing[run_id]:
                save(store)
                if not check(run_id, kind):
                    raise RuntimeError(f'Could not read the saved run {run_id}')
            status = 'existing' if existing[run_id] else 'created'
            print(f'{run_id}\t{kind}\t{status}')
    except RuntimeError as error:
        print(str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

