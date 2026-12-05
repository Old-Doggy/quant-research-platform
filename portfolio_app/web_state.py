"""Independent disk root for web result snapshots."""
import os
from pathlib import Path


def web_runs_root() -> Path:
    configured = os.environ.get('PORTFOLIO_WEB_STATE_DIR')
    if configured:
        return Path(configured).expanduser().resolve()
    return Path(__file__).resolve().parents[1] / 'runtime_io' / 'web_runs'
