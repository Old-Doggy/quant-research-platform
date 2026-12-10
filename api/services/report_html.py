"""Render the disclosed run view as a standalone, offline HTML document."""
from functools import lru_cache
from html import escape
import json
from pathlib import Path
import re
from zoneinfo import ZoneInfo
from datetime import datetime

from plotly.utils import PlotlyJSONEncoder


PLOTLY_JS = Path(__file__).resolve().parents[2] / 'web/node_modules/plotly.js-dist-min/plotly.min.js'
CHART_NAMES = {'strategy': '净值与回撤', 'factor': 'IC 时序', 'portfolio': '组合净值与回撤'}
TABLE_NAMES = {'trades': '买卖事件', 'ic': 'IC 明细', 'orders': '订单与拒单', 'positions': '期末持仓'}
FIGURE_CONFIG = {'displayModeBar': False, 'responsive': True, 'typesetMath': False, 'topojsonURL': 'data:,'}
CSS = """
*{box-sizing:border-box}body{margin:0;background:#F7F8FA;color:#1B2A3D;font:14px/1.55 system-ui,sans-serif}
main{max-width:1220px;padding:clamp(12px,3vw,30px);margin:auto;display:grid;gap:14px;overflow-wrap:anywhere}
header,section,.figure{padding:14px;background:#fff;border:1px solid #DCE3EC;border-radius:8px;min-width:0}
h1,h2,h3,p,dl{margin:0 0 8px}h1{font-size:26px}h2{font-size:17px}h3{font-size:14px}
.meta,small,dt,footer{color:#5A6B80}.cards,.evidence{display:grid;gap:8px}
.cards{grid-template-columns:repeat(6,minmax(0,1fr));margin:10px 0}.evidence{grid-template-columns:repeat(2,minmax(0,1fr))}
.metric{border:1px solid #DCE3EC;padding:8px;border-radius:5px}.metric strong{display:block;font-size:18px}
.badge{display:inline-block;border:1px solid #DCE3EC;border-radius:20px;padding:2px 8px;margin:2px}
.figure{overflow:hidden}.plot{height:260px;width:100%;min-width:0}.primary{height:380px}
.table{overflow:auto;margin-bottom:8px}table{border-collapse:collapse;width:100%;font-size:12px}
th,td{text-align:left;padding:6px;border-bottom:1px solid #DCE3EC}details{padding:5px 0;border-top:1px solid #DCE3EC}
summary{cursor:pointer}dd{margin:0 0 4px}
@media(max-width:767px){.cards{grid-template-columns:repeat(2,minmax(0,1fr))}.evidence{grid-template-columns:minmax(0,1fr)}}
@page{size:A4;margin:14mm}
@media print{.figure, tr{break-inside:avoid}body{background:white}main{display:block;width:182mm;padding:0}
header,section{margin-bottom:8px}.evidence{display:block}.evidence>.figure{margin-bottom:8px}
.figure .plot{min-width:0!important}}
.plot-scroll{overflow-x:auto}
.figure-details{font-variant-numeric:tabular-nums}
@media print{.plot-scroll{overflow:visible}}
"""
RENDER = r"""
function attributionAxis(axis, width) {
  // Match the workbench: stagger full ticker labels according to the available width.
  const lanes = Math.min(6, Math.max(1, Math.ceil(axis.tickvals.length * 62 / Math.max(1, width - 80))));
  return {...axis, tickangle: 0, ticks: 'outside', ticklen: 3,
          ticktext: axis.tickvals.map((name, index) => '<br>'.repeat(index % lanes) + name),
          tickfont: {...axis.tickfont, size: 11}};
}
for (const node of document.querySelectorAll('script[data-figure]')) {
  const spec = JSON.parse(node.textContent);
  const target = document.getElementById(node.dataset.figure);
  const attribution = spec.layout.uirevision === 'portfolio-attribution';
  const monthly = spec.data.some(trace => trace.type === 'heatmap');
  if (monthly) {
    const scroller = document.createElement('div');
    scroller.className = 'plot-scroll';
    scroller.tabIndex = 0;
    scroller.setAttribute('role', 'region');
    scroller.setAttribute('aria-label', '月度矩阵');
    target.before(scroller);
    scroller.append(target);
    target.style.minWidth = '520px';
  }
  const chartHeight = Math.max(target.clientHeight, spec.layout.height || 0);
  const heightFor = width => chartHeight + (attribution && width < 250 ? 28 : 0);
  target.style.height = heightFor(target.clientWidth) + 'px';
  const layout = {...spec.layout, autosize: true, height: target.clientHeight};
  delete layout.width;
  if (attribution) layout.xaxis = attributionAxis(layout.xaxis, target.clientWidth);
  Plotly.newPlot(target, spec.data, layout, FIGURE_CONFIG).then(plot => {
    if (attribution && typeof ResizeObserver === 'function') {
      let previous = target.clientWidth;
      const observer = new ResizeObserver(() => {
        const width = target.clientWidth;
        if (width && width !== previous) {
          previous = width;
          const height = heightFor(width);
          target.style.height = height + 'px';
          Plotly.relayout(plot, {width, height, 'xaxis.ticktext': attributionAxis(layout.xaxis, width).ticktext});
        }
      });
      observer.observe(target);
    }
    if (layout.uirevision !== 'factor-ic-distribution-qq') return;
    const bins = plot.calcdata[0] || [];
    const base = '#526C93';
    const extent = Math.max(0, ...bins.map(bin => Math.abs(bin.p)));
    const colors = bins.map(({p}) => {
      const end = p < 0 ? '#12876F' : '#D0454C';
      const weight = extent ? Math.min(1, Math.abs(p) / extent) : 0;
      return '#' + [1, 3, 5].map(i => Math.round(parseInt(base.slice(i, i + 2), 16) * (1 - weight)
        + parseInt(end.slice(i, i + 2), 16) * weight).toString(16).padStart(2, '0')).join('');
    });
    if (colors.length && spec.data[0]?.type === 'histogram') Plotly.restyle(plot, {'marker.color': [colors]}, [0]);
  });
}
function sizeReportPlots() {
  for (const plot of document.querySelectorAll('.js-plotly-plot')) {
    const width = plot.getBoundingClientRect().width;
    if (width <= 0) continue;
    const layout = plot.layout;
    const updates = {width, autosize: false};
    if (layout.uirevision === 'portfolio-attribution') {
      updates['xaxis.ticktext'] = attributionAxis(layout.xaxis, width).ticktext;
    }
    Plotly.relayout(plot, updates);
  }
}
window.addEventListener('beforeprint', sizeReportPlots);
window.addEventListener('afterprint', () => {
  for (const plot of document.querySelectorAll('.js-plotly-plot')) {
    Plotly.relayout(plot, {width: null, autosize: true});
  }
});
"""


@lru_cache(maxsize=1)
def plotly_source():
    return PLOTLY_JS.read_text(encoding='utf-8')


def _text(value):
    if value is None:
        return '—'
    if isinstance(value, (tuple, list)):
        return '、'.join(_text(item) for item in value)
    return escape(str(value))


def _metric_value(value, fmt):
    if value is None:
        return '—'
    if fmt == 'percent':
        return f'{value:.2%}'
    if fmt == 'ratio':
        return f'{value:.2f}'
    if fmt == 'int':
        return f'{value:,}'
    return f'{value:,.2f}'.rstrip('0').rstrip('.')


def _metric(item, *, show_sharpe=False):
    display = _metric_value(item['value'], item['format'])
    guard = item.get('guard') or {}
    compare = item.get('compare') or {}
    secondary = ''
    if show_sharpe and item['key'] == 'annual_volatility' and compare.get('value') is not None:
        secondary = f'<div><small>夏普 {_metric_value(compare["value"], compare["format"])}</small></div>'
    return (f'<div class="metric"><span>{_text(item["label"])}</span>'
            f'<strong>{display}</strong>{secondary}<small>{_text(guard.get("reason") or item["scope"])}</small></div>')


def _figure(figure, index):
    # A separate inert script keeps archived figure text outside executable JavaScript.
    payload = json.dumps(figure, cls=PlotlyJSONEncoder, ensure_ascii=False).replace('<', r'\u003c')
    name = f'plot-{index}'
    css = 'plot primary' if index == 0 else 'plot'
    return f'<div class="{css}" id="{name}"></div><script type="application/json" data-figure="{name}">{payload}</script>'


def _attribution_details(figure):
    if figure['layout'].get('uirevision') != 'portfolio-attribution' or not figure['data']:
        return ''
    trace = figure['data'][0]
    if trace['type'] != 'waterfall' or not trace.get('customdata'):
        return ''
    rows = list(zip(trace['x'], trace['customdata'], strict=True))
    steps = ''.join(
        f'<li>{_text(name)} · 本段 {change:+.2f} 个百分点 · 累计 {total:+.2f}%</li>'
        for name, (change, total) in rows[:-1]
    )
    name, (_, total) = rows[-1]
    return ('<details class="figure-details"><summary>查看各段贡献和累计收益</summary>'
            f'<ul aria-label="收益归因明细">{steps}<li><strong>{_text(name)} {total:+.2f}%'
            '</strong></li></ul></details>')


def _contribution_details(figure):
    if figure['layout'].get('uirevision') != 'portfolio-contribution' or not figure['data']:
        return ''
    trace = figure['data'][0]
    rows = ''.join(
        f'<li>{_text(symbol)} · 期末权重 {weight:.2%} · 毛损益 {amount:,.2f} 元</li>'
        for symbol, weight, amount in zip(trace['text'], trace['x'], trace['y'], strict=True)
    )
    return (f'<details><summary>查看 {len(trace["text"])} 只标的的期末权重与毛损益</summary>'
            f'<ul aria-label="标的贡献明细">{rows}</ul></details>')


def _table_cell(name, key, value):
    if name == 'ic' and key == 'ic' and isinstance(value, (int, float)):
        return f'{value:.4f}'
    return _text(value)


def _table(name, table):
    columns = table['columns']
    head = ''.join(f'<th scope="col">{_text(col["label"])}</th>' for col in columns)
    body = ''.join('<tr>' + ''.join(f'<td>{_table_cell(name, col["key"], row.get(col["key"]))}</td>'
                                   for col in columns) + '</tr>'
                   for row in table['rows'][:10])
    return (f'<h3>{_text(TABLE_NAMES.get(name, name))}</h3>'
            f'<div class="table"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>')


def _fields(values):
    return '<dl>' + ''.join(f'<dt>{_text(label)}</dt><dd>{_text(value)}</dd>'
                           for label, value in values.items() if value is not None) + '</dl>'


def _provenance(view):
    data = view['provenance']
    context = view['context']
    manifest = data.get('manifest') or {}
    dataset = _fields({'数据集': context.get('dataset_id'), '版本': context.get('version'),
                       '截至': context.get('as_of'), '标的': context.get('symbols')})
    hashes = _fields({'参数哈希': data.get('params_hash'), '数据哈希': data.get('data_hash'),
                      '引擎哈希': data.get('engine_hash')}) if any(
                          data.get(key) for key in ('params_hash', 'data_hash', 'engine_hash')) else '未披露'
    artifacts = ''.join('<li>' + _fields({'名称': item.get('id'), '字节数': item.get('bytes'),
                                         '摘要指纹': item.get('sha256')}) + '</li>'
                        for item in data.get('artifacts', []))
    checksum = _fields({'清单校验和': data.get('manifest_checksum'), '披露级别': manifest.get('disclosure'),
                        '复现说明': manifest.get('reproducibility')})
    return ''.join(f'<details><summary>{title}</summary>{body}</details>' for title, body in (
        ('数据', dataset), ('哈希', hashes), ('产物', f'<ul>{artifacts}</ul>' if artifacts else '未提供'),
        ('校验', checksum)))


def render_report(view, source):
    run, context = view['run'], view['context']
    title = _text(view['title'])
    created = datetime.fromisoformat(run['created_at']).astimezone(ZoneInfo('Asia/Shanghai'))
    verdict = ''.join(_metric(item, show_sharpe=run['kind'] == 'portfolio') for item in view['verdict'])
    badges = ''.join(f'<span class="badge">{_text(item["text"])}</span>' for item in view['badges'])
    figures = ''.join(f'<article class="figure"><h3>{_text(item["title"])}</h3>'
                      f'<p>{_text(item["conclusion"])}</p>{_figure(item["figure"], index)}'
                      f'{_attribution_details(item["figure"])}{_contribution_details(item["figure"])}</article>'
                      for index, item in enumerate((item for item in view['evidence']
                                                    if item.get('report', True)), start=1))
    tables = ''.join(_table(name, table) for name, table in view['tables'].items())
    limitations = ''.join(f'<li>{_text(item)}</li>' for item in view['limitations'])
    # Escape a literal closing tag should a future trusted local bundle contain one.
    source = re.sub(r'</script', lambda match: r'<\/' + match.group()[2:], source, flags=re.I)
    return f"""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; worker-src blob:; base-uri 'none'; form-action 'none'">
<title>{title}</title><style>{CSS}</style>
<body><main aria-label="离线研究报告">
<header><p class="meta">研究报告</p><h1>{title}</h1>
<p class="meta">{_text(run['run_id'])} · {_text(context.get('dataset_id'))} · 版本 {_text(context.get('version'))} · 截至 {_text(context.get('as_of'))}</p>
<p class="meta">运行生成于 {created:%Y-%m-%d %H:%M}（北京时间）</p></header>
<section aria-label="报告结论"><h2>结论</h2><p>{_text(view['judgement'])}</p><div class="cards">{verdict}</div>{badges}</section>
<section class="figure" aria-label="报告主图"><h2>{CHART_NAMES[run['kind']]}</h2>{_figure(view['primary_chart']['figure'], 0)}</section>
<section aria-label="报告证据"><h2>证据</h2><div class="evidence">{figures}</div></section>
<section aria-label="报告明细"><h2>明细</h2>{tables}</section>
<section aria-label="报告限制"><h2>限制</h2><ul>{limitations}</ul></section>
<section aria-label="报告溯源"><h2>溯源</h2>{_provenance(view)}</section>
<footer>量化研究工作台 · 离线研究结果。历史模拟仅供研究参考。</footer>
</main><script>{source}</script><script>const FIGURE_CONFIG = {json.dumps(FIGURE_CONFIG)};{RENDER}</script></body></html>"""
