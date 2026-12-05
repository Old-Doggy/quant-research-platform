from api.services.run_store import RunStore
from api.services.strategy_demo import build_full_strategy_payload


def seed_store(tmp_path, monkeypatch):
    from api.services.run_context import extract_context
    monkeypatch.setenv('PORTFOLIO_WEB_STATE_DIR', str(tmp_path / 'runs'))
    store = RunStore()
    payload = build_full_strategy_payload()
    assert store.save('run-full-demo', kind='strategy', payload=payload, context=extract_context(payload))
    return store


def seed_factor_store(tmp_path, monkeypatch):
    from api.services.factor_demo import save_factor_demo

    monkeypatch.setenv('PORTFOLIO_WEB_STATE_DIR', str(tmp_path / 'runs'))
    store = RunStore()
    save_factor_demo(store)
    return store


def seed_portfolio_store(tmp_path, monkeypatch):
    from api.services.portfolio_demo import save_portfolio_demo

    monkeypatch.setenv('PORTFOLIO_WEB_STATE_DIR', str(tmp_path / 'runs'))
    store = RunStore()
    save_portfolio_demo(store)
    return store
