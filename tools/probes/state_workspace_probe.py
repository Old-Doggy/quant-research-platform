"""Stage 21.07 isolated recovery-state workspace prototype."""
from __future__ import annotations

from pathlib import Path
import hashlib
import json
import shutil


ROOT = Path(__file__).resolve().parents[2]
FRONTEND = Path(__file__).resolve().parent / "state_workspace"
ACTIONS = {"open_detail", "close_detail", "back_overview"}

STATE_CATALOG = (
    {
        "key": "empty_data",
        "title": "没有可用数据",
        "status_label": "EMPTY",
        "message": "当前数据集没有覆盖所选标的和时间范围。",
        "impact": "无法生成行情图、因子结果或回测净值；页面不会用零值填充空数据。",
        "next_action": "选择一个已有覆盖的标的，或缩短时间范围后重新检查。",
        "next_action_label": "检查数据范围",
        "tone": "neutral",
    },
    {
        "key": "failed_run",
        "title": "研究运行失败",
        "status_label": "FAILED",
        "message": "这次研究任务没有产出可用结果，原有成功结果仍然保留。",
        "impact": "当前结果不能用于比较、下单或作品展示；失败原因需要先定位。",
        "next_action": "查看错误详情，修正配置或数据条件后重新提交研究。",
        "next_action_label": "查看失败详情",
        "tone": "danger",
    },
    {
        "key": "low_sample",
        "title": "有效样本不足",
        "status_label": "LOW SAMPLE",
        "message": "清洗和可用时点过滤后，剩余样本不足以支持当前分析。",
        "impact": "结果只能作为待补充的研究草稿，不能据此判断因子有效性或策略表现。",
        "next_action": "扩大时间范围、减少过滤条件，或补充合规的数据覆盖。",
        "next_action_label": "调整样本条件",
        "tone": "warning",
    },
    {
        "key": "missing_fields",
        "title": "数据字段不完整",
        "status_label": "MISSING FIELDS",
        "message": "当前数据缺少该分析所需的价格、成交量或可用时点字段。",
        "impact": "相关指标和回测入口保持禁用，缺失字段不会被静默当作 0。",
        "next_action": "查看字段清单，导入包含必需字段的数据版本后再运行。",
        "next_action_label": "查看字段清单",
        "tone": "warning",
    },
)


def _context_id(selected_state: str, view: str) -> str:
    raw = json.dumps({"selected_state": selected_state, "view": view}, sort_keys=True)
    return "state21-07-" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _item(state_key: str) -> dict[str, object]:
    for item in STATE_CATALOG:
        if item["key"] == state_key:
            return dict(item)
    raise ValueError(f"unknown state: {state_key}")


def _build_state(selected_state: str = "empty_data", view: str = "overview") -> dict[str, object]:
    if view not in {"overview", "detail"}:
        raise ValueError(f"unknown state view: {view}")
    item = _item(selected_state)
    return {
        "catalog": [dict(item) for item in STATE_CATALOG],
        "selected_state": selected_state,
        "selected_item": item,
        "view": view,
        "context_id": _context_id(selected_state, view),
        "data_mode": "seeded_demo_states",
        "status": "ready",
    }


def build_state_workspace_state() -> dict[str, object]:
    return _build_state()


def decode_state_action(value: object, state: dict[str, object]) -> dict[str, object] | None:
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) != {"schema", "context_id", "action", "state_key"}:
        raise ValueError("invalid state action envelope")
    if value["schema"] != 1 or value["context_id"] != state["context_id"]:
        raise ValueError("action is not in the current state context")
    action = value["action"]
    if action not in ACTIONS:
        raise ValueError(f"unknown state action: {action}")
    if action == "open_detail":
        _item(str(value["state_key"]))
    elif value["state_key"] != state["selected_state"]:
        raise ValueError("state does not match current state context")
    return apply_state_action(value, state)


def apply_state_action(value: dict[str, object], state: dict[str, object]) -> dict[str, object]:
    action = value["action"]
    state_key = str(value["state_key"])
    if action == "open_detail":
        return _build_state(state_key, "detail")
    if action in {"close_detail", "back_overview"}:
        return _build_state(state_key, "overview")
    raise ValueError(f"unknown state action: {action}")


def state_workspace_html(state: dict[str, object]) -> str:
    serialized = json.dumps(state, ensure_ascii=False, separators=(",", ":"))
    if "</script" in serialized.lower():
        raise ValueError("state contains unsafe script terminator")
    runtime = (FRONTEND / "state_runtime.js").read_text(encoding="utf-8")
    return f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>
*{{box-sizing:border-box}}html,body{{margin:0;min-height:680px;background:#f5f7fa;color:#24343c;font:13px Arial,"Microsoft YaHei",sans-serif}}#state-layout{{display:grid;grid-template-columns:210px minmax(0,1fr);min-height:680px}}#state-nav{{background:#fff;border-right:1px solid #dfe5e9;padding:16px}}#state-nav h1{{font-size:16px;margin:0 0 4px}}#state-nav p{{color:#657781;font-size:11px;margin:0 0 18px}}#state-nav button{{display:block;width:100%;padding:10px 8px;margin:0 0 6px;border:1px solid #dfe5e9;background:#fff;border-radius:5px;text-align:left;color:#52636c;cursor:pointer}}#state-nav button:hover,#state-nav button.selected{{background:#eaf4f1;color:#176b55;border-color:#b9ded2}}#state-main{{padding:18px;min-width:0}}#state-main header{{display:flex;justify-content:space-between;gap:12px;align-items:flex-start;margin-bottom:16px}}#state-main h2{{font-size:20px;margin:0 0 5px}}#state-main .sub{{color:#657781;margin:0}}.status{{border:1px solid #b9ded2;background:#eef8f4;color:#176b55;border-radius:14px;padding:5px 9px;white-space:nowrap;font-size:11px}}.grid{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}}.card{{background:#fff;border:1px solid #dfe5e9;border-radius:6px;padding:14px;margin-bottom:10px}}.card h3{{font-size:14px;margin:0 0 8px;color:#334952}}.card p{{line-height:1.65;margin:7px 0}}.hint{{color:#657781;line-height:1.6}}.state-card{{border-left:4px solid #6e9eb0;cursor:pointer}}.state-card.danger{{border-left-color:#c96e6e}}.state-card.warning{{border-left-color:#d0a34a}}.state-card h3{{display:flex;justify-content:space-between;gap:10px}}.state-card small,.badge{{color:#657781;font-size:11px;font-weight:normal}}.state-card button,.primary{{border:1px solid #287f68;background:#eef8f4;color:#176b55;border-radius:5px;padding:7px 10px;cursor:pointer}}.actions{{display:flex;gap:8px;flex-wrap:wrap;margin-top:14px}}.primary{{font-weight:600}}.secondary{{border:1px solid #b8c4c9;background:#fff;color:#52636c;border-radius:5px;padding:7px 10px;cursor:pointer}}#state-dialog{{position:fixed;inset:0;background:rgba(24,42,50,.38);display:flex;align-items:center;justify-content:center;padding:20px;z-index:3}}#state-dialog[hidden]{{display:none}}#state-dialog-panel{{background:#fff;max-width:560px;width:100%;border-radius:8px;padding:18px;box-shadow:0 12px 36px rgba(24,42,50,.2)}}#state-dialog-panel:focus{{outline:3px solid #b9ded2;outline-offset:2px}}#state-dialog-close{{float:right;border:0;background:transparent;font-size:22px;color:#52636c;cursor:pointer}}.key{{font-family:Consolas,monospace;color:#52636c;background:#f2f5f6;border-radius:3px;padding:2px 5px}}@media(max-width:700px){{html,body{{min-height:720px}}#state-layout{{display:block}}#state-nav{{border-right:0;border-bottom:1px solid #dfe5e9;padding:10px;display:flex;gap:5px;overflow-x:auto;align-items:center}}#state-nav h1,#state-nav p{{display:none}}#state-nav button{{width:auto;min-width:88px;margin:0;white-space:nowrap}}#state-main{{padding:12px}}#state-main header{{display:block}}.status{{display:inline-block;margin-top:8px}}.grid{{grid-template-columns:1fr}}#state-dialog{{align-items:flex-end;padding:10px}}#state-dialog-panel{{max-height:80vh;overflow:auto}}}}
</style></head><body><div id="state-layout"><nav id="state-nav"><h1>Research States</h1><p>Recovery-state prototype</p><button data-action="overview">状态总览</button><button data-action="back_overview">返回总览</button></nav><main id="state-main"><header><div><h2 id="state-title">状态总览</h2><p class="sub">空数据 · 失败 · 低样本 · 缺字段</p></div><span class="status">READY · next action visible</span></header><div id="state-content"></div></main></div><div id="state-dialog" role="dialog" aria-modal="true" aria-labelledby="state-dialog-title" hidden><section id="state-dialog-panel" tabindex="-1"><button id="state-dialog-close" aria-label="关闭详情">×</button><h2 id="state-dialog-title">状态详情</h2><div id="state-dialog-content"></div><div class="actions"><button class="primary" data-action="back_overview">返回状态总览</button></div></section></div><script>window.__STATE_WORKSPACE_STATE__={serialized};</script><script>{runtime}</script></body></html>'''


def prepare_state_frontend(target: Path) -> Path:
    target = target.resolve()
    if target.is_relative_to(ROOT):
        raise ValueError("prototype frontend must be outside the repository")
    target.mkdir(parents=True, exist_ok=False)
    for name in ("index.html", "state.js"):
        shutil.copyfile(FRONTEND / name, target / name)
    return target
