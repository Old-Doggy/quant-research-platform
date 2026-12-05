"""Stage 21.02 isolated responsive shell prototype."""
from __future__ import annotations

from pathlib import Path
import shutil


ROOT = Path(__file__).resolve().parents[2]
FRONTEND = Path(__file__).resolve().parent / "workbench_shell"

NAV_ITEMS = (
    {"id": "watchlist", "label": "看盘", "label_en": "Watchlist", "icon": "chart"},
    {"id": "factors", "label": "因子", "label_en": "Factors", "icon": "activity"},
    {"id": "strategies", "label": "策略", "label_en": "Strategies", "icon": "sliders"},
    {"id": "portfolio", "label": "组合", "label_en": "Portfolio", "icon": "layers"},
    {"id": "data", "label": "数据", "label_en": "Data", "icon": "database"},
    {"id": "experiments", "label": "实验", "label_en": "Experiments", "icon": "flask"},
    {"id": "showcase", "label": "作品", "label_en": "Showcase", "icon": "briefcase"},
)


def build_shell_state() -> dict[str, object]:
    """Return safe, deterministic shell state without reading application data."""

    return {
        "active_page": "watchlist",
        "navigation": [dict(item) for item in NAV_ITEMS],
        "data_mode": "seeded_demo",
        "as_of": "2026-02-27",
        "run_state": "draft",
        "evidence_state": "READY",
        "symbol": "DEMO",
        "period": "日线",
    }


def prepare_shell_frontend(target: Path) -> Path:
    """Copy the isolated shell to a fresh external directory."""

    target = target.resolve()
    if target.is_relative_to(ROOT):
        raise ValueError("prototype frontend must be outside the repository")
    target.mkdir(parents=True, exist_ok=False)
    for name in ("index.html", "shell.css", "shell.js"):
        shutil.copyfile(FRONTEND / name, target / name)
    return target
