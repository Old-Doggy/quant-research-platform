"""Stage 21.06 isolated public-redacted seven-project showcase prototype."""
from __future__ import annotations

from pathlib import Path
import hashlib
import json
import shutil

from portfolio_app.showcase import build_strategy_showcases


ROOT = Path(__file__).resolve().parents[2]
FRONTEND = Path(__file__).resolve().parent / "showcase_workspace"
ACTIONS = {"open_overview", "open_detail", "open_work", "open_evidence", "open_limits"}


def _context_id(selected_project: str, project_count: int, disclosure_mode: str) -> str:
    raw = json.dumps({"selected_project": selected_project, "project_count": project_count, "disclosure_mode": disclosure_mode}, sort_keys=True)
    return "showcase21-06-" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _safe_projects(root: Path) -> list[dict[str, object]]:
    cards = build_strategy_showcases(root, public_only=True)
    projects: list[dict[str, object]] = []
    for card in cards:
        # The existing public adapter is the canonical disclosure boundary. The
        # prototype keeps only fields needed for a portfolio page and drops the
        # broader result_view object before serializing to the browser.
        projects.append(
            {
                "model_id": card["model_id"],
                "title": card["title"],
                "category": card["category"],
                "summary": card["summary"],
                "research_question": card["research_question"],
                "work_completed": list(card["work_completed"]),
                "methods": list(card["methods"]),
                "validation": list(card["validation"]),
                "limitations": list(card["limitations"]),
                "status": card["status"],
                "status_label": card["status_label"],
                "evidence_layers": [
                    {
                        "key": layer["key"],
                        "label": layer["label"],
                        "status": layer["status"],
                        "status_label": layer["status_label"],
                        "period": layer["period"],
                        "metrics": dict(layer["metrics"]),
                        "cost_assumption": layer["cost_assumption"],
                        "limitations": layer["limitations"],
                        "source_label": layer["source_label"],
                    }
                    for layer in card["evidence_layers"]
                ],
                "metrics": dict(card["metrics"]),
                "artifacts": [
                    {"label": item["label"], "path": item["path"], "available": item["available"], "suffix": item["suffix"]}
                    for item in card["artifacts"]
                ],
                "disclosure_mode": card["disclosure_mode"],
            }
        )
    return projects


def _build_state(root: Path, selected_project: str = "model1", selected_action: str | None = None) -> dict[str, object]:
    projects = _safe_projects(root)
    valid = {item["model_id"] for item in projects}
    if selected_project not in valid:
        raise ValueError(f"unknown showcase project: {selected_project}")
    return {
        "projects": projects,
        "selected_project": selected_project,
        "selected_action": selected_action if selected_action in ACTIONS else None,
        "context_id": _context_id(selected_project, len(projects), "public_redacted"),
        "project_count": len(projects),
        "status": "ready",
        "disclosure_mode": "public_redacted",
        "as_of_label": "curated research summaries · local review fixture",
    }


def build_showcase_state(project_root: str | Path = ROOT) -> dict[str, object]:
    return _build_state(Path(project_root))


def switch_project(state: dict[str, object], selected_project: str) -> dict[str, object]:
    return _build_state(ROOT, selected_project)


def decode_showcase_action(value: object, state: dict[str, object]) -> dict[str, object]:
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) != {"schema", "context_id", "action"}:
        raise ValueError("invalid showcase action envelope")
    if value["schema"] != 1 or value["context_id"] != state["context_id"]:
        raise ValueError("action is not in the current showcase context")
    if value["action"] not in ACTIONS:
        raise ValueError(f"unknown showcase action: {value['action']}")
    return {**state, "selected_action": value["action"]}


def showcase_html(state: dict[str, object]) -> str:
    serialized = json.dumps(state, ensure_ascii=False, separators=(",", ":"), default=str)
    if "</script" in serialized.lower():
        raise ValueError("showcase state contains unsafe script terminator")
    runtime = (FRONTEND / "showcase_runtime.js").read_text(encoding="utf-8")
    return f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>
*{{box-sizing:border-box}}html,body{{margin:0;min-height:720px;background:#f5f7fa;color:#24343c;font:13px Arial,"Microsoft YaHei",sans-serif}}#showcase-layout{{display:grid;grid-template-columns:190px minmax(0,1fr);min-height:720px}}#showcase-nav{{background:#fff;border-right:1px solid #dfe5e9;padding:16px}}#showcase-nav h1{{font-size:16px;margin:0 0 4px}}#showcase-nav p{{color:#657781;font-size:11px;margin:0 0 18px}}#showcase-nav button{{display:block;width:100%;padding:9px 8px;margin:0 0 5px;border:1px solid transparent;background:#fff;border-radius:4px;text-align:left;color:#52636c;cursor:pointer}}#showcase-nav button:hover,#showcase-nav button.selected{{background:#eaf4f1;color:#176b55;border-color:#b9ded2}}#showcase-main{{padding:18px;min-width:0}}#showcase-main header{{display:flex;justify-content:space-between;gap:12px;align-items:flex-start;margin-bottom:16px}}#showcase-main h2{{font-size:20px;margin:0 0 5px}}#showcase-main .sub{{color:#657781;margin:0}}.status{{border:1px solid #b9ded2;background:#eef8f4;color:#176b55;border-radius:14px;padding:5px 9px;white-space:nowrap;font-size:11px}}.grid{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}}.card{{background:#fff;border:1px solid #dfe5e9;border-radius:5px;padding:12px;margin-bottom:10px}}.card h3{{font-size:13px;margin:0 0 8px;color:#52636c}}.card strong{{font-size:15px}}.hint{{color:#657781;line-height:1.6}}.tag{{display:inline-block;border:1px solid #dfe5e9;border-radius:12px;padding:3px 7px;margin:3px 5px 3px 0;color:#52636c}}.review{{border-color:#dfc98b;background:#fffaf0;color:#946c13}}.layer{{border-left:3px solid #3d8e78;padding:8px 10px;margin:8px 0;background:#f8fbfa}}ul{{padding-left:20px;line-height:1.65}}.project-list{{max-height:560px;overflow:auto}}.project-list button{{width:100%;display:flex;justify-content:space-between;gap:8px;text-align:left;padding:9px;margin:0 0 5px;border:1px solid #dfe5e9;border-radius:4px;background:#fff;cursor:pointer}}.project-list button.active{{border-color:#b9ded2;background:#eef8f4}}@media(max-width:700px){{html,body{{min-height:780px}}#showcase-layout{{display:block}}#showcase-nav{{border-right:0;border-bottom:1px solid #dfe5e9;padding:10px;display:flex;gap:5px;overflow-x:auto;align-items:center}}#showcase-nav h1,#showcase-nav p{{display:none}}#showcase-nav button{{width:auto;min-width:72px;margin:0;white-space:nowrap}}#showcase-main{{padding:12px}}#showcase-main header{{display:block}}.status{{display:inline-block;margin-top:8px}}.grid{{grid-template-columns:1fr}}}}
</style></head><body><div id="showcase-layout"><nav id="showcase-nav"><h1>Research Portfolio</h1><p>Public-redacted showcase</p><button data-action="open_overview">项目总览</button><button data-action="open_detail">项目详情</button><button data-action="open_work">研究工作量</button><button data-action="open_evidence">证据状态</button><button data-action="open_limits">限制边界</button></nav><main id="showcase-main"><header><div><h2 id="showcase-title">项目总览</h2><p class="sub">七个研究项目 · {state["as_of_label"]}</p></div><span class="status">PUBLIC REDACTED · READY</span></header><div id="showcase-content"></div></main></div><script>window.__SHOWCASE_STATE__={serialized};</script><script>{runtime}</script></body></html>'''


def prepare_showcase_frontend(target: Path) -> Path:
    target = target.resolve()
    if target.is_relative_to(ROOT):
        raise ValueError("prototype frontend must be outside the repository")
    target.mkdir(parents=True, exist_ok=False)
    for name in ("index.html", "showcase.js"):
        shutil.copyfile(FRONTEND / name, target / name)
    return target
