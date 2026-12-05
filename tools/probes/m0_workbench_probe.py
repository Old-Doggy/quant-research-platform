"""Stage 21.08 isolated M0 information-architecture prototype."""
from __future__ import annotations

from pathlib import Path
import hashlib
import json
import shutil


ROOT = Path(__file__).resolve().parents[2]
FRONTEND = Path(__file__).resolve().parent / "m0_workbench"

M0_PAGES = (
    {"id": "watch", "label": "看盘", "label_en": "Watch", "summary": "个股行情、K线、指标和数据质量"},
    {"id": "research", "label": "因子研究", "label_en": "Research", "summary": "因子目录、样本、IC和分层诊断"},
    {"id": "strategy", "label": "策略与组合", "label_en": "Strategy & Portfolio", "summary": "买卖规则、离线回测、组合资金和风险"},
    {"id": "showcase", "label": "作品", "label_en": "Showcase", "summary": "七个研究项目的公开脱敏成果"},
)

BOUNDARY = "离线研究模拟；不支持QMT、xtquant、券商账户（broker account）连接或实盘下单。"


def _context_id(page: str) -> str:
    return "m0-21-08-" + hashlib.sha256(page.encode("utf-8")).hexdigest()[:16]


def _page(page: str) -> dict[str, object]:
    for item in M0_PAGES:
        if item["id"] == page:
            return dict(item)
    raise ValueError(f"unknown M0 page: {page}")


def _content(page: str) -> dict[str, object]:
    return {
        "watch": {
            "eyebrow": "历史行情 / Historical market data",
            "title": "看盘",
            "headline": "先看清楚数据，再开始研究",
            "items": ["DEMO · 日线 · seeded demo", "K线与成交量", "指标面板：默认一副图", "数据质量：READY / DATA_BLOCKED"],
            "status": "READY",
        },
        "research": {
            "eyebrow": "因子诊断 / Factor research",
            "title": "因子研究",
            "headline": "从样本和可用时点开始",
            "items": ["因子目录与输入字段", "预检：样本量、缺失和PIT", "Rank IC、分层收益、换手", "结果：因子诊断，不等同成交回测"],
            "status": "SEEDED DEMO",
        },
        "strategy": {
            "eyebrow": "离线回测 / Offline simulation",
            "title": "策略与组合",
            "headline": "买卖规则和资金账本分开看",
            "items": ["公开模板 / 因子草案 / 历史证据", "买入、退出、仓位和成本", "模拟订单、成交、现金和持仓", "失败、拒单和限制保留"],
            "status": "OFFLINE ONLY",
        },
        "showcase": {
            "eyebrow": "公开作品 / Public-redacted work",
            "title": "作品",
            "headline": "用研究问题和工作量讲清楚成果",
            "items": ["七个项目统一详情结构", "工作量、方法、验证和限制", "model2/model6复核状态保留", "model7三层证据分开显示"],
            "status": "PUBLIC REDACTED",
        },
    }[page]


def build_m0_state(active_page: str = "watch") -> dict[str, object]:
    page = _page(active_page)
    return {
        "active_page": active_page,
        "active_page_meta": page,
        "pages": [dict(item) for item in M0_PAGES],
        "content": _content(active_page),
        "context_id": _context_id(active_page),
        "data_mode": "seeded_demo",
        "as_of": "2026-02-27",
        "run_state": "draft",
        "execution_mode": "offline_research_simulation",
        "live_trading": False,
        "boundary": BOUNDARY,
    }


def switch_m0_page(state: dict[str, object], active_page: str) -> dict[str, object]:
    return build_m0_state(active_page)


def m0_html(state: dict[str, object]) -> str:
    serialized = json.dumps(state, ensure_ascii=False, separators=(",", ":"))
    if "</script" in serialized.lower():
        raise ValueError("M0 state contains unsafe script terminator")
    runtime = (FRONTEND / "m0_runtime.js").read_text(encoding="utf-8")
    return f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>
*{{box-sizing:border-box}}html,body{{margin:0;min-height:760px;background:#f7f8fa;color:#263238;font:13px Arial,"Microsoft YaHei",sans-serif}}button,select{{font:inherit}}button{{cursor:pointer}}#m0-shell{{min-height:760px}}#m0-topbar{{height:56px;display:flex;align-items:center;justify-content:space-between;gap:16px;padding:0 20px;background:#fff;border-bottom:1px solid #d8dee4}}#m0-brand{{display:flex;align-items:center;gap:10px}}#m0-mark{{width:28px;height:28px;display:grid;place-items:center;border-radius:6px;background:#176b5b;color:#fff;font-weight:bold}}#m0-brand strong{{font-size:15px}}#m0-brand small{{display:block;color:#59666f;font-size:10px}}#m0-status{{display:flex;gap:8px;align-items:center;flex-wrap:wrap;justify-content:flex-end}}.chip{{border:1px solid #d8dee4;border-radius:12px;padding:5px 8px;background:#fff;color:#59666f;font-size:11px}}.chip.primary{{border-color:#b8d8d1;background:#eef8f4;color:#176b5b}}#m0-layout{{display:grid;grid-template-columns:168px minmax(0,1fr);min-height:704px}}#m0-nav{{background:#fff;border-right:1px solid #d8dee4;padding:16px 10px}}#m0-nav h1{{font-size:13px;margin:0 8px 12px;color:#59666f}}#m0-nav button{{display:grid;grid-template-columns:24px 1fr;grid-template-rows:18px 14px;width:100%;padding:8px;border:0;border-radius:4px;background:#fff;text-align:left}}#m0-nav button.active,#m0-nav button:hover{{background:#eaf3f1;color:#176b5b}}#m0-nav button span{{grid-row:1 / span 2;font-size:17px}}#m0-nav button strong{{font-size:13px}}#m0-nav button small{{color:#59666f;font-size:10px}}#m0-main{{min-width:0;padding:20px 24px}}#m0-main header{{display:flex;justify-content:space-between;gap:16px;align-items:flex-start;margin-bottom:16px}}#m0-main h2{{margin:4px 0;font-size:20px}}.eyebrow{{color:#59666f;font-size:11px}}#m0-boundary{{padding:10px 12px;border:1px solid #e5cf92;border-radius:5px;background:#fff9e9;color:#775710;line-height:1.5}}#m0-content{{display:grid;grid-template-columns:minmax(0,1.4fr) minmax(250px,.8fr);gap:12px}}.panel{{background:#fff;border:1px solid #d8dee4;border-radius:6px;padding:16px}}.panel h3{{margin:0 0 8px;font-size:15px}}.hint{{color:#59666f;line-height:1.6}}.list{{margin:16px 0 0;padding:0;list-style:none}}.list li{{padding:11px 0;border-top:1px solid #edf0f2;line-height:1.5}}.label{{display:inline-block;margin-bottom:10px;padding:4px 7px;border-radius:12px;background:#eaf3f1;color:#176b5b;font-size:11px}}.metric-grid{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}}.metric{{padding:12px;background:#f7f8fa;border:1px solid #edf0f2;border-radius:5px}}.metric strong{{display:block;font-size:17px;font-family:Consolas,monospace}}.metric small{{color:#59666f}}.next{{margin-top:12px;padding:10px;border-left:3px solid #3f6cb5;background:#f1f5fc;color:#364f7e;line-height:1.5}}#m0-mobile-nav{{display:none}}@media(max-width:900px){{#m0-content{{grid-template-columns:1fr}}#m0-main{{padding:18px}}}}@media(max-width:767px){{html,body{{min-height:800px}}#m0-topbar{{height:54px;padding:0 12px}}#m0-brand small,#m0-status .chip:nth-child(n+2){{display:none}}#m0-mobile-nav{{display:flex;gap:8px;align-items:center;padding:10px 12px;background:#fff;border-bottom:1px solid #d8dee4}}#m0-mobile-nav label{{color:#59666f;font-size:11px}}#m0-mobile-nav select{{min-width:0;flex:1;height:32px;border:1px solid #d8dee4;border-radius:4px;background:#fff}}#m0-layout{{display:block}}#m0-nav{{display:none}}#m0-main{{padding:14px 12px}}#m0-main header{{display:block}}#m0-boundary{{margin-top:10px}}#m0-content{{display:block}}.panel{{margin-bottom:10px}}.metric-grid{{grid-template-columns:1fr 1fr}}}}
</style></head><body><div id="m0-shell"><header id="m0-topbar"><div id="m0-brand"><span id="m0-mark">Q</span><div><strong>Quant Research Workbench</strong><small>离线研究工作台 / Offline research workspace</small></div></div><div id="m0-status"><span class="chip primary">SEED / DEMO</span><span class="chip">AS OF 2026-02-27</span><span class="chip">DRAFT</span></div></header><div id="m0-mobile-nav"><label for="m0-mobile-select">工作区</label><select id="m0-mobile-select" aria-label="选择M0工作区">{''.join(f'<option value="{item["id"]}">{item["label"]} / {item["label_en"]}</option>' for item in M0_PAGES)}</select></div><div id="m0-layout"><nav id="m0-nav" aria-label="页面导航"><h1>WORKSPACES</h1>{''.join(f'<button type="button" data-page="{item["id"]}"><span aria-hidden="true">{("◫" if item["id"] == "watch" else "⌁" if item["id"] == "research" else "▱" if item["id"] == "strategy" else "▣")}</span><strong>{item["label"]}</strong><small>{item["label_en"]}</small></button>' for item in M0_PAGES)}</nav><main id="m0-main"><header><div><span class="eyebrow" id="m0-eyebrow"></span><h2 id="m0-title"></h2><p class="hint" id="m0-summary"></p></div><div id="m0-boundary">{BOUNDARY}</div></header><div id="m0-content"><section class="panel"><span class="label" id="m0-status-label"></span><h3 id="m0-headline"></h3><ul class="list" id="m0-list"></ul></section><aside class="panel"><h3>当前上下文 / Context</h3><div class="metric-grid"><div class="metric"><small>数据模式</small><strong>SEED</strong></div><div class="metric"><small>研究状态</small><strong>DRAFT</strong></div><div class="metric"><small>运行方式</small><strong>OFFLINE</strong></div><div class="metric"><small>实盘能力</small><strong>NO</strong></div></div><p class="next">本入口只用于 M0 结构审阅。正式看盘、因子计算、离线回测和作品页面按后续阶段逐步接入。</p></aside></div></main></div></div><script>window.__M0_STATE__={serialized};</script><script>{runtime}</script></body></html>'''


def prepare_m0_frontend(target: Path) -> Path:
    target = target.resolve()
    if target.is_relative_to(ROOT):
        raise ValueError("M0 frontend must be outside the repository")
    target.mkdir(parents=True, exist_ok=False)
    for name in ("index.html", "m0.css", "m0.js"):
        shutil.copyfile(FRONTEND / name, target / name)
    return target
