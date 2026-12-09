import {useEffect, useLayoutEffect, useMemo, useRef, useState} from 'react'
import {useLocation} from 'react-router-dom'
import {useReactTable, getCoreRowModel, flexRender} from '@tanstack/react-table'
import type {ColumnDef} from '@tanstack/react-table'
import Plot from 'react-plotly.js'
import type {Data, Layout, PlotMouseEvent, Shape} from 'plotly.js'
import {relayout, restyle} from 'plotly.js-dist-min'
import type {Figure, Table} from '../../app/api'
import {Skeleton} from '../../components/ui/States'
import tableStyles from '../../components/ui/ui.module.css'
import {orderStatus, quality, runStatus, side} from '../../design/labels'
import {useTheme} from '../../design/theme'
import {readColor} from '../../design/tokens'
import styles from './Result.module.css'

const darkPalette: Record<string, string> = {
  '#2463D4': '#5B8DEF', '#2864D7': '#5B8DEF', '#007F86': '#55C2C6',
  '#674BBC': '#AF9CFF', '#805900': '#E1B769', '#526C93': '#9AA8BC', '#99506D': '#E993AD',
  '#D0454C': readColor('up', 'dark'), '#12876F': readColor('down', 'dark'),
  'rgba(153,80,109,.32)': 'rgba(233,147,173,.32)',
  'rgba(18,135,111,.16)': 'rgba(47,169,142,.18)',
  'rgba(82,108,147,.12)': 'rgba(154,168,188,.12)',
}

function darkColors<T>(value: T): T {
  if (typeof value === 'string') return (darkPalette[value] ?? value) as T
  if (Array.isArray(value)) return value.map(darkColors) as T
  if (value && typeof value === 'object' && Object.getPrototypeOf(value) === Object.prototype) {
    return Object.fromEntries(Object.entries(value).map(([key, item]) => [key, darkColors(item)])) as T
  }
  return value
}

export { formatMetric } from '../../design/formatMetric'
const chartConfig = {displaylogo: false, displayModeBar: false, scrollZoom: false, responsive: true}

type Fields = Record<string, unknown>
const fields = (value: unknown): Fields => value && typeof value === 'object' ? value as Fields : {}

function darkLayout(layout: Fields): Fields {
  const surface = readColor('surface', 'dark')
  const text = readColor('text', 'dark')
  const grid = readColor('border', 'dark')
  const axisLine = readColor('benchmark', 'dark')
  const font = (value: unknown) => ({...fields(value), color: text})
  const axes = Object.fromEntries(Object.entries(layout).filter(([key]) => /^[xy]axis\d*$/.test(key)).map(([key, value]) => {
    const axis = fields(value)
    return [key, {...axis, gridcolor: grid, zerolinecolor: axisLine, linecolor: axisLine,
      tickcolor: axisLine, spikecolor: axisLine, tickfont: font(axis.tickfont),
      ...(axis.title ? { title: {...fields(axis.title), font: font(fields(axis.title).font)} } : {})}]
  }))
  return {
    ...layout, ...axes, paper_bgcolor: surface, plot_bgcolor: surface, font: font(layout.font),
    colorway: darkColors(layout.colorway), shapes: darkColors(layout.shapes),
    ...(Array.isArray(layout.updatemenus) ? {updatemenus: layout.updatemenus.map(item => {
      const menu = fields(item)
      return {...menu, bgcolor: surface, bordercolor: axisLine, font: font(menu.font)}
    })} : {}),
    legend: {...fields(layout.legend), bgcolor: surface, font: font(fields(layout.legend).font)},
    hoverlabel: {...fields(layout.hoverlabel), bgcolor: surface, bordercolor: axisLine,
      font: font(fields(layout.hoverlabel).font)},
    ...(layout.title ? { title: {...fields(layout.title), font: font(fields(layout.title).font)} } : {}),
    ...(Array.isArray(layout.annotations) ? { annotations: layout.annotations.map(annotation => ({
      ...fields(annotation), bordercolor: darkColors(fields(annotation).bordercolor),
      ...(fields(annotation).bgcolor === '#FFFFFF' ? {bgcolor: surface, bordercolor: grid} : {}),
      font: fields(fields(annotation).font).color === '#000000'
        ? fields(annotation).font : font(fields(annotation).font),
    })) } : {}),
  }
}

function chartData(figure: Figure, dark: boolean, compact: boolean) {
  const data = (dark ? darkColors(figure.data) : structuredClone(figure.data)) as Data[]
  if (compact) {
    for (const trace of data) {
      if (trace.name === '同标的买入持有') trace.name = '持有基准'
    }
  }
  if (dark) {
    const surface = readColor('surface', 'dark')
    for (const trace of data) {
      if (trace.type !== 'heatmap' || !Array.isArray(trace.colorscale)) continue
      const scale = trace.colorscale
      if (!scale.every((stop): stop is [number, string] => Array.isArray(stop))) continue
      trace.colorscale = scale.map(([position, color]): [number, string] =>
        [position, position === 0.5 && /^#(?:fff|ffffff)$/i.test(color) ? surface : color])
    }
  }
  return data
}

const attributionMinWidth = 760

const attributionNumber = new Intl.NumberFormat('zh-CN', {
  signDisplay: 'exceptZero', minimumFractionDigits: 2, maximumFractionDigits: 2,
})

function AttributionDetails({figure}: {figure: Figure}) {
  const [open, setOpen] = useState(false)
  const {type, x, customdata} = fields(figure.data[0])
  if (type !== 'waterfall' || !Array.isArray(x) || !Array.isArray(customdata)) return null
  return <details className={styles.contributionDetails} onToggle={event => setOpen(event.currentTarget.open)}>
    <summary>查看各段贡献和累计收益</summary>
    {open && <table aria-label="收益归因明细">
      <thead><tr><th scope="col">归因项</th><th scope="col">本段（百分点）</th><th scope="col">累计（%）</th></tr></thead>
      <tbody>{x.map((label, index) => {
        const [change, cumulative] = customdata[index]
        const total = index === x.length - 1
        return <tr key={index} data-total={total || undefined}>
          <th scope="row">{label}</th>
          <td data-direction={!total && change !== 0 ? change > 0 ? 'up' : 'down' : undefined}>
            {total ? '—' : attributionNumber.format(change)}
          </td>
          <td>{attributionNumber.format(cumulative)}%</td>
        </tr>
      })}</tbody>
    </table>}
  </details>
}

const contributionWeight = new Intl.NumberFormat('zh-CN', {style: 'percent', maximumFractionDigits: 2})
const contributionAmount = new Intl.NumberFormat('zh-CN', {minimumFractionDigits: 2, maximumFractionDigits: 2})

function ContributionDetails({figure, selected, visible, onSelect}: {
  figure: Figure
  selected: number[]
  visible: number[]
  onSelect: (indices: number[]) => void
}) {
  const [expanded, setExpanded] = useState(false)
  const {x, y, text} = fields(figure.data[0])
  if (!Array.isArray(x) || !Array.isArray(y) || !Array.isArray(text)) return null
  const open = expanded || selected.length > 0
  const indices = selected.length > 1 ? selected : [...visible].sort((a, b) => y[b] - y[a])
  return <details className={styles.contributionDetails} open={open} onToggle={event => {
    setExpanded(event.currentTarget.open)
    if (!event.currentTarget.open) onSelect([])
  }}>
    <summary>查看 {visible.length} 只标的的期末权重与毛损益</summary>
    {open && selected.length > 1 && <p>选中位置有 {selected.length} 只标的。 <button type="button"
      onClick={() => {setExpanded(true); onSelect([])}}>返回当前分组</button></p>}
    {open && <table aria-label="标的贡献明细">
      <thead><tr><th scope="col">标的</th><th scope="col">期末权重</th><th scope="col">毛损益（元）</th></tr></thead>
      <tbody>{indices.map(index => <tr key={text[index]} data-highlighted={selected.includes(index)}>
        <th scope="row"><button type="button" aria-pressed={selected.includes(index)}
          onClick={() => onSelect([index])}>{text[index]}</button></th>
        <td>{contributionWeight.format(x[index])}</td>
        <td data-direction={y[index] > 0 ? 'up' : y[index] < 0 ? 'down' : undefined}>
          {y[index] > 0 ? '+' : ''}{contributionAmount.format(y[index])}
        </td>
      </tr>)}</tbody>
    </table>}
  </details>
}

const weightGroups = ['全部', '期末权重非零', '期末权重为零'] as const

const distributionViews: Record<string, readonly [string, string, string]> = {
  'factor-ic-distribution-qq': ['完整视图', 'IC 直方图', '仅 QQ'],
  'strategy-return-distribution': ['完整视图', '全分布', '只看左尾'],
}

function colorIcBins(figure: {readonly data: readonly unknown[]}, element: Readonly<HTMLElement>, dark: boolean) {
  const trace = fields(figure.data[0])
  if (trace.type !== 'histogram') return
  const bins = (element as HTMLElement & {calcdata?: {p: number}[][]}).calcdata?.[0]
  if (!bins?.length) return
  const theme = dark ? 'dark' : 'light'
  const neutral = dark ? '#9AA8BC' : '#526C93'
  const extent = Math.max(...bins.map(bin => Math.abs(bin.p)))
  const tones = bins.map(({p}) => {
    const end = readColor(p < 0 ? 'down' : 'up', theme)
    const weight = extent ? Math.min(1, Math.abs(p) / extent) : 0
    return '#' + [1, 3, 5].map(index =>
      Math.round(parseInt(neutral.slice(index, index + 2), 16) * (1 - weight)
        + parseInt(end.slice(index, index + 2), 16) * weight).toString(16).padStart(2, '0')
    ).join('')
  })
  const previous = fields(trace.marker).color
  if (!Array.isArray(previous) || tones.some((color, index) => color !== previous[index])) {
    void restyle(element, {'marker.color': [tones]}, [0])
  }
}

function distributionPanel(figure: Figure, panel: number): Figure {
  if (!panel) return figure
  const second = panel === 2
  const xref = second ? 'x2' : 'x'
  const yref = second ? 'y2' : 'y'
  const {xaxis, yaxis, xaxis2, yaxis2, annotations, shapes, ...layout} = figure.layout
  const includes = (value: unknown, axis: string) => value === axis || value === axis + ' domain'
  const inPanel = (item: unknown) => {
    const {xref: x, yref: y} = fields(item)
    return includes(x, xref) || includes(y, yref)
  }
  const adapt = (item: unknown) => {
    const record = fields(item)
    return {...record, xref: typeof record.xref === 'string' ? record.xref.replace(/^x2/, 'x') : record.xref,
      yref: typeof record.yref === 'string' ? record.yref.replace(/^y2/, 'y') : record.yref}
  }
  return {
    data: figure.data.filter(item => (fields(item).xaxis ?? 'x') === xref)
      .map(item => ({...fields(item), xaxis: 'x', yaxis: 'y'})),
    layout: {...layout, height: 286, uirevision: String(layout.uirevision) + '-' + panel,
      margin: {l: 49, r: 22, t: 28, b: 47},
      xaxis: {...fields(second ? xaxis2 : xaxis), domain: [0, 1], anchor: 'y'},
      yaxis: {...fields(second ? yaxis2 : yaxis), domain: [0, 1], anchor: 'x', side: 'left'},
      annotations: Array.isArray(annotations) ? annotations.filter(inPanel).map(adapt) : [],
      shapes: Array.isArray(shapes) ? shapes.filter(inPanel).map(adapt) : []},
  }
}

function Distribution({figure, revision}: {figure: Figure; revision: string}) {
  const [panel, setPanel] = useState(0)
  const meta = fields(figure.layout.meta)
  const shown = useMemo(() => distributionPanel(figure, panel), [figure, panel])
  return <>
    <div className={styles.distributionBar}>
      <div className={styles.chartReadout}>
        {typeof meta.var === 'number' && <span><strong>{(meta.var * 100).toFixed(2)}%</strong> VaR 5%</span>}
        {typeof meta.samples === 'number' && <span><strong>{meta.samples}</strong> 有效交易日</span>}
      </div>
      <div className={styles.chartSwitch} role="group" aria-label="分布视图">
        {distributionViews[revision].map((label, index) => <button type="button" key={label}
          aria-pressed={index === panel} onClick={() => setPanel(index)}>{label}</button>)}
      </div>
    </div>
    <div className={styles.distributionPlots}>
      {/* Keep the complete chart available for print even when viewing one panel. */}
      <div className={styles.distributionFull} hidden={panel !== 0}>
        <ChartPlot figure={figure} height={280} fitContainer />
      </div>
      {panel !== 0 && <div className={styles.distributionFocused}>
        <ChartPlot key={panel} figure={shown} height={280} fitContainer />
      </div>}
    </div>
  </>
}

function MonthlyMatrix({figure, plot}: {figure: Figure; plot: React.ReactNode}) {
  const [compact, setCompact] = useState(false)
  const {x, y, z} = fields(figure.data[0])
  if (!Array.isArray(x) || !Array.isArray(y) || !Array.isArray(z)) return plot
  const isReturn = x.includes('全年')
  const precision = isReturn ? 1 : 2
  const fmt = new Intl.NumberFormat('zh-CN', {
    style: isReturn ? 'percent' : 'decimal', minimumFractionDigits: precision,
    maximumFractionDigits: precision, signDisplay: 'exceptZero',
  })
  const groups = [x.slice(0, 6), x.slice(6, 12), x.slice(12)]
  const names = ['上半年', '下半年', '年度汇总']
  return <>
    <div className={styles.chartSwitch} role="group" aria-label="月度视图">
      <button type="button" aria-pressed={!compact} onClick={() => setCompact(false)}>全年图</button>
      <button type="button" aria-pressed={compact} onClick={() => setCompact(true)}>半年表</button>
    </div>
    {compact && <div className={styles.monthlyCompact}>
      {groups.map((months, group) => months.length > 0 && <table key={names[group]}>
        <caption>{names[group]}</caption>
        <thead><tr><th scope="col">年份</th>{months.map(month => <th scope="col" key={month}>
          {month === '全年' ? month : month + '月'}
        </th>)}</tr></thead>
        <tbody>{y.map((year, row) => <tr key={year}><th scope="row">{year}</th>
          {months.map((month, index) => {
            const value = z[row][6 * group + index]
            const display = value == null ? '—' : value === 0 ? '○'
              : Math.abs(value) < (isReturn ? .0005 : .005)
                ? (value > 0 ? '+' : '−') + (isReturn ? '<0.1%' : '<0.01') : fmt.format(value)
            return <td key={month} data-tone={value == null ? 'missing' : value > 0 ? 'up' : value < 0 ? 'down' : 'zero'}
              title={value == null ? '无观测' : isReturn ? (value * 100).toFixed(4) + '%' : value.toFixed(4)}>{display}</td>
          })}
        </tr>)}</tbody>
      </table>)}
    </div>}
    <div className={styles.monthlyOriginal} hidden={compact}>{plot}</div>
  </>
}

export function Chart(props: Parameters<typeof ChartPlot>[0]) {
  const revision = String(props.figure.layout.uirevision)
  const {pathname} = useLocation()
  if (!pathname.startsWith('/reports/') && Object.hasOwn(distributionViews, revision)) {
    return <Distribution figure={props.figure} revision={revision} />
  }
  if (!pathname.startsWith('/reports/') && fields(props.figure.data[0]).type === 'heatmap' && props.scroll) {
    return <MonthlyMatrix figure={props.figure} plot={<ChartPlot {...props} />} />
  }
  return <ChartPlot {...props} />
}

function ChartPlot({figure, height, scroll, fitContainer = false, onClick, highlight}: {
  figure: Figure
  height: number
  scroll?: {label: string; hint: string}
  fitContainer?: boolean
  onClick?: (event: Readonly<PlotMouseEvent>) => void
  highlight?: Partial<Shape> | null
}) {
  const attribution = figure.layout.uirevision === 'portfolio-attribution'
  const categories = fields(figure.data[0]).x
  const shortAttribution = attribution && Array.isArray(categories) && categories.length <= 8
  const scrollRegion = figure.layout.uirevision === 'portfolio-attribution-horizontal' || shortAttribution
    ? undefined : scroll
  const container = useRef<HTMLDivElement>(null)
  const mountPoint = useRef<HTMLDivElement>(null)
  const [mounted, setMounted] = useState(false)
  const [width, setWidth] = useState<number>()
  const [graph, setGraph] = useState<HTMLElement>()
  const [contributionSelection, setContributionSelection] = useState<number[]>([])
  const [weightGroup, setWeightGroup] = useState(0)
  const theme = useTheme()
  const {pathname} = useLocation()
  const dark = theme === 'dark' && !pathname.startsWith('/reports/')
  const icDistribution = String(figure.layout.uirevision).startsWith('factor-ic-distribution-qq')
  const shapes = figure.layout.shapes
  useLayoutEffect(() => {
    // Result evidence cards share this wrapper. Keep reports and primary charts synchronous.
    if (!mountPoint.current?.closest('.' + styles.evidence)) {
      setMounted(true)
      return
    }
    const mount = () => setMounted(true)
    if (typeof window.requestIdleCallback === 'function') {
      const idle = window.requestIdleCallback(mount, {timeout: 200})
      return () => window.cancelIdleCallback(idle)
    }
    const timer = window.setTimeout(mount, 200)
    return () => window.clearTimeout(timer)
  }, [])
  useEffect(() => {
    if (!graph || highlight === undefined) return
    const original = Array.isArray(shapes) ? shapes : []
    const next = highlight ? [...original, highlight] : original
    void relayout(graph, { shapes: dark ? darkColors(next) : structuredClone(next) })
  }, [graph, highlight, shapes, width, dark])
  useEffect(() => {
    if (!container.current) return
    const observer = new ResizeObserver(([entry]) => {
      const size = Math.floor(entry.contentRect.width)
      if (size > 0) setWidth(size)
    })
    observer.observe(container.current)
    return () => observer.disconnect()
  }, [])
  const figureHeight = typeof figure.layout.height === 'number' ? figure.layout.height : 0
  const compactCard = ['monthly-matrix', 'strategy-cost'].includes(String(figure.layout.uirevision))
  const stackedExposure = figure.layout.uirevision === 'portfolio-exposure' &&
    figure.data.some(trace => fields(trace).stackgroup)
  const wideExposure = stackedExposure && width != null && width >= 720
  const chartHeight = wideExposure ? Math.max(height, figureHeight - 56)
    : compactCard && figureHeight ? figureHeight : Math.max(height, figureHeight)
  const compact = width != null && width < 480
  const contribution = figure.layout.uirevision === 'portfolio-contribution'
  useEffect(() => {
    if (!graph || !attribution || !pathname.startsWith('/reports/')) return
    const print = () => {
      const measured = container.current?.clientWidth
      if (!measured || !Array.isArray(categories)) return
      const labels = categories.map(label => String(label).replace(/\.(SH|SZ|BJ)$/, '<br>.$1')
        .replace(/^其他 (.+)$/, '其他<br>$1').replace('现金收益', '现金<br>收益'))
      void relayout(graph, {width: measured, 'xaxis.ticktext': labels})
    }
    const restore = () => {
      if (Array.isArray(categories)) {
        const measured = container.current?.clientWidth ?? 0
        const labels = categories.map(label => measured >= 800 ? String(label)
          : String(label).replace(/\.(SH|SZ|BJ)$/, '<br>.$1').replace('现金收益', '现金<br>收益'))
        void relayout(graph, {width: scrollRegion ? Math.max(measured, attributionMinWidth) : measured,
          'xaxis.ticktext': labels})
      }
    }
    window.addEventListener('beforeprint', print)
    window.addEventListener('afterprint', restore)
    return () => {
      window.removeEventListener('beforeprint', print)
      window.removeEventListener('afterprint', restore)
    }
  }, [graph, attribution, categories, pathname, scrollRegion])
  const contributionGroups = useMemo(() => {
    const {x} = fields(figure.data[0])
    if (!contribution || !Array.isArray(x)) return [[], [], []]
    const all = x.map((_, index) => index)
    return [all, all.filter(index => x[index] !== 0), all.filter(index => x[index] === 0)]
  }, [contribution, figure])
  const visibleContribution = contributionGroups[weightGroup]
  const data = useMemo(() => {
    const traces = chartData(figure, dark, compact)
    if (contribution && weightGroup && traces[0]?.type === 'scatter' && Array.isArray(traces[0].x)) {
      const visible = new Set(visibleContribution)
      traces[0].x = traces[0].x.map((x, index) => visible.has(index) && typeof x === 'number' ? x : null)
    }
    if (contribution && contributionSelection.length && traces[0]?.type === 'scatter') {
      const trace = traces[0]
      const index = contributionSelection[0]
      const x = Array.isArray(trace.x) ? trace.x[index] : undefined
      const y = Array.isArray(trace.y) ? trace.y[index] : undefined
      if (typeof x === 'number' && typeof y === 'number') {
        traces.push({type: 'scatter', mode: 'markers', x: [x], y: [y], hoverinfo: 'skip', showlegend: false,
          marker: {symbol: 'circle-open', size: 18, color: readColor('primary', dark ? 'dark' : 'light'), line: {width: 2}}})
      }
    }
    return traces
  }, [figure, dark, compact, contribution, contributionSelection, weightGroup, visibleContribution])
  const layout = useMemo(() => {
    const source = structuredClone(figure.layout)
    const themed = dark ? darkLayout(source) : source
    // 窄容器使用两列图例，给净值和回撤保留绘图区。
    const legend = fields(themed.legend)
    const xaxis = fields(themed.xaxis)
    const narrow = width != null && width < 300
    const horizontalDates = (axis: Fields) => ({
      ...axis, tickangle: 0, nticks: narrow ? 2 : Math.min(4, Number(axis.nticks ?? 4)),
      tickfont: {...fields(axis.tickfont), size: 11}, ticklabelstandoff: 4,
    })
    const compactDates = compact ? Object.fromEntries(Object.entries(themed)
      .filter(([key, axis]) => /^xaxis\d*$/.test(key) && fields(axis).tickformat === '%Y-%m')
      .map(([key, axis]) => [key, horizontalDates(fields(axis))])) : {}
    const isNav = 'yaxis2' in themed && themed.hoversubplots === 'axis'
    const dates = compact && isNav ? fields(figure.data[0]).x : null
    const positions = Array.isArray(dates) && dates.length >= 3
      ? [.16, .5, .84].map(fraction => dates[Math.round((dates.length - 1) * fraction)])
      : undefined
    const categoryLabels = attribution && Array.isArray(xaxis.tickvals) ? xaxis.tickvals.map(label => {
      const name = String(label)
      return width != null && width >= 800 ? name
        : name.replace(/\.(SH|SZ|BJ)$/, '<br>.$1').replace('现金收益', '现金<br>收益')
    }) : undefined
    const zeroWeight = contribution && weightGroup === 2 && Array.isArray(categories)
    const maxWeight = zeroWeight ? Math.max(0, ...(categories as number[])) : 0
    const legendStyle = {
      ...(isNav ? {bgcolor: 'rgba(0,0,0,0)', entrywidth: .46} : {}),
      ...(narrow && !stackedExposure ? {entrywidthmode: 'pixels', entrywidth: 0} : {}),
    }
    const displayWidth = scrollRegion && width != null ? Math.max(width, attribution ? attributionMinWidth : 520) : width
    return {
      ...themed, ...compactDates,
      ...(contribution ? {showlegend: false} : {}),
      ...(stackedExposure && !compact ? {legend: {...legend, entrywidthmode: 'pixels', entrywidth: 0}} : {}),
      ...(compact
        ? {
            legend: {...legend, entrywidthmode: 'fraction', entrywidth: 0.5, ...legendStyle,
              font: {...fields(legend.font), size: 11}},
          }
        : {}),
      ...(wideExposure ? {margin: {...fields(themed.margin), t: 60}} : {}),
      xaxis: {
        ...xaxis, ...fields(compactDates.xaxis),
        ...(compact && isNav ? {nticks: 3, ...(positions ? {tickmode: 'array', tickvals: positions} : {})} : {}),
        ...(categoryLabels ? {tickangle: 0, ticktext: categoryLabels} : {}),
        ...(zeroWeight ? {range: [-maxWeight * .08, maxWeight * 1.08], tickmode: 'array', tickvals: [0],
          uirevision: 'zero-ending-weight'} : {}),
        tickfont: {...fields(xaxis.tickfont), size: compact && (isNav || compactDates.xaxis) ? 11 : Math.max(11, Number(fields(xaxis.tickfont).size ?? 13))},
      },
      autosize: displayWidth == null, width: displayWidth, height: chartHeight,
    } as Partial<Layout>
  }, [figure, width, chartHeight, dark, scrollRegion, compact, stackedExposure, wideExposure, attribution, contribution, weightGroup, categories])
  const selectContribution = (event: Readonly<PlotMouseEvent>) => {
    const point = event.points.find(item => item.curveNumber === 0)
    const {x, y} = fields(figure.data[0])
    if (point && Array.isArray(x) && Array.isArray(y)) {
      setContributionSelection(visibleContribution.filter(index => x[index] === point.x && y[index] === point.y))
    }
  }
  const plot = mounted ? <Plot className={styles.plot} onClick={contribution ? selectContribution : onClick}
    onInitialized={(initial, element) => {
      setGraph(element)
      if (icDistribution) colorIcBins(initial, element, dark)
    }}
    onUpdate={icDistribution ? (updated, element) => colorIcBins(updated, element, dark) : undefined} data={data}
    layout={layout} config={chartConfig}
    useResizeHandler={!fitContainer && !scrollRegion} style={{width: '100%', height: chartHeight,
      ...(scrollRegion && figure.layout.uirevision === 'portfolio-attribution' ? {minWidth: attributionMinWidth} : {})}} />
    : <div style={{height: chartHeight}}><Skeleton shape="chart" label="正在加载图表" /></div>

  if (scrollRegion) {
    return <div className={styles.monthlyChart}>
      {(attribution ? width != null && width < attributionMinWidth : true) &&
        <p className={attribution ? styles.attributionHint : styles.scrollHint}>{scrollRegion.hint}</p>}
      <div className={styles.monthlyScroll} ref={node => { container.current = node; mountPoint.current = node }} tabIndex={0} role="region" aria-label={scrollRegion.label}>
        {plot}
      </div>
      {figure.layout.uirevision === 'portfolio-attribution' && <AttributionDetails figure={figure} />}
    </div>
  }

  return <div className={styles.chart} ref={node => {
    container.current = node
    mountPoint.current = node
  }}>
    {contribution && contributionGroups[1].length > 0 && contributionGroups[2].length > 0 &&
      !pathname.startsWith('/reports/') && <div className={styles.contributionControls}>
      <div className={styles.chartSwitch} role="group" aria-label="按期末权重筛选标的">
        {weightGroups.map((label, index) => <button key={label} type="button" aria-pressed={weightGroup === index}
          onClick={() => {setWeightGroup(index); setContributionSelection([])}}>
          {label} <span>{contributionGroups[index].length}</span>
        </button>)}
      </div>
    </div>}
    {plot}{figure.layout.uirevision === 'portfolio-attribution' && !pathname.startsWith('/reports/') &&
    <AttributionDetails figure={figure} />}{contribution && <ContributionDetails figure={figure} selected={contributionSelection}
    visible={visibleContribution} onSelect={setContributionSelection} />}</div>
}
const detailStatus: Record<string, string> = { ...runStatus, ...orderStatus, ...quality }

function recordValue(key: string, value: unknown): unknown {
  if (typeof value !== 'string') return value
  if (key === 'side') return side[value.toUpperCase() as keyof typeof side] ??
    (value.toLowerCase() === 'unknown' ? quality.unknown : value)
  if (key === 'status' || key === 'quality') return detailStatus[value] ?? quality[value.toLowerCase() as keyof typeof quality] ?? value
  return value
}

export function displayRecord(row: Record<string, unknown>) {
  return Object.fromEntries(Object.entries(row).map(([key, value]) => [key, recordValue(key, value)]))
}

export function DataTable({table, label, onSelect, formatCell, highlightedIndex}: {
  table: Table
  label?: string
  onSelect?: (row: Record<string, unknown>, index: number) => void
  formatCell?: (key: string, value: unknown) => string
  highlightedIndex?: number
}) {
  const columns: ColumnDef<Record<string, unknown>>[] = table.columns.map(column => ({
    accessorKey: column.key, header: column.label, cell: info => {
      const value = recordValue(column.key, info.getValue())
      return formatCell ? formatCell(column.key, value) : String(value ?? '—')
    },
  }))
  const instance = useReactTable({data: table.rows, columns, getCoreRowModel: getCoreRowModel()})
  return <>
    {label && table.rows.length > 0 && <p className={tableStyles.detailTableHint}>左右滑动查看完整表格</p>}
    <div className={label ? [styles.tableWrap, tableStyles.detailTableScroll].join(' ') : styles.tableWrap}
      role={label ? 'region' : undefined} aria-label={label} tabIndex={label && table.rows.length ? 0 : undefined}>
      <table aria-label={label}>
        <thead>{instance.getHeaderGroups().map(group => <tr key={group.id}>{group.headers.map(header =>
          <th key={header.id} scope="col">{flexRender(header.column.columnDef.header, header.getContext())}</th>)}</tr>)}</thead>
        <tbody>{instance.getRowModel().rows.map(row => <tr key={row.id} data-row-index={row.index}
          data-highlighted={row.index === highlightedIndex || undefined}
          onClick={onSelect ? () => onSelect(row.original, row.index) : undefined} tabIndex={onSelect ? 0 : undefined}
          onKeyDown={onSelect ? event => {
            if (event.key === 'Enter') {
              event.preventDefault()
              onSelect(row.original, row.index)
            }
          } : undefined}>
          {row.getVisibleCells().map(cell => <td key={cell.id}>{flexRender(cell.column.columnDef.cell, cell.getContext())}</td>)}
        </tr>)}</tbody>
      </table>
      {!table.rows.length && <p className={styles.muted}>暂无数据</p>}
    </div>
  </>
}
