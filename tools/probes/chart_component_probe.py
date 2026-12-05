"""Stage 20.05 isolated adapter; never imported by the production workbench."""
from __future__ import annotations

import json
import math
from pathlib import Path
import shutil

from portfolio_app.chart_bridge import chart_bridge_html


ROOT = Path(__file__).resolve().parents[2]
FRONTEND = Path(__file__).resolve().parent / "chart_component"


def prepare_frontend(target: Path) -> Path:
    target = target.resolve()
    if target.is_relative_to(ROOT):
        raise ValueError("prototype frontend must be outside the repository")
    target.mkdir(parents=True, exist_ok=False)
    for name in ("index.html", "probe.js"):
        shutil.copyfile(FRONTEND / name, target / name)
    return target


def probe_html(payload: dict, context_id: str, chart_id: str) -> str:
    html = chart_bridge_html(payload, height=520)
    config = json.dumps({"context_id": context_id, "chart_id": chart_id}, ensure_ascii=True)
    if "</script" in config.lower():
        raise ValueError("unsafe context identifier")
    runtime = (FRONTEND / "selection.js").read_text(encoding="utf-8")
    return html.replace("</body>", f"<script>window.__PROBE_CONFIG__={config};</script><script>{runtime}</script></body>")


def decode_selection(value: object, payload: dict, context_id: str) -> dict | None:
    """Accept a bounded, current-context selection, never a path or executable."""
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) != {"schema", "context_id", "sequence", "selection", "visible_range"}:
        raise ValueError("invalid selection envelope")
    if type(value["schema"]) is not int or value["schema"] != 1 or value["context_id"] != context_id:
        raise ValueError("stale or unsupported selection context")
    if type(value["sequence"]) is not int or value["sequence"] < 1:
        raise ValueError("invalid sequence")
    selection, visible = value["selection"], value["visible_range"]
    if not isinstance(selection, dict) or set(selection) != {"time", "event_id"}:
        raise ValueError("invalid selection")
    times = {bar["time"] for bar in payload["bars"]}
    if not isinstance(selection["time"], str) or selection["time"] not in times:
        raise ValueError("selection date is not in the current chart")
    event_id = selection["event_id"]
    if event_id is not None and (not isinstance(event_id, str) or not any(
        marker["id"] == event_id and marker["time"] == selection["time"] for marker in payload["markers"]
    )):
        raise ValueError("unknown event or mismatched date")
    if not isinstance(visible, dict) or set(visible) != {"from", "to"}:
        raise ValueError("invalid visible range")
    if any(type(n) not in (int, float) or not math.isfinite(n) for n in visible.values()):
        raise ValueError("non-finite visible range")
    if not 0 <= visible["from"] <= visible["to"] <= len(times) - 1:
        raise ValueError("visible range outside chart history")
    return {**value, "selection": dict(selection), "visible_range": dict(visible)}
