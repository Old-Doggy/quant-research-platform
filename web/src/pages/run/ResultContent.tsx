import {useEffect, useLayoutEffect, useMemo, useRef, useState} from 'react'
import {useLocation} from 'react-router-dom'
import {useReactTable, getCoreRowModel, flexRender} from '@tanstack/react-table'
import type {ColumnDef} from '@tanstack/react-table'
import Plot from 'react-plotly.js'
import type {Data, Layout, PlotMouseEvent, Shape} from 'plotly.js'
import {relayout} from 'plotly.js-dist-min'
import type {Figure, Table} from '../../app/api'
import {Skeleton} from '../../components/ui/States'
import tableStyles from '../../components/ui/ui.module.css'
import {orderStatus, quality, runStatus, side} from '../../design/labels'
import {useTheme} from '../../design/theme'
import {readColor} from '../../design/tokens'
import styles from './Result.module.css'

const darkPalette: Record<string, string> = {
  '#2463D4': '#5B8DEF', '#2864D7': '#5B8DEF', '#007F86': '#55C2C6',
  '#674BBC': '#AF9CFF', '#805900': '#D8AA58', '#526C93': '#9AA8BC', '#99506D': '#E993AD',
  '#D0454C': readColor('up', 'dark'), '#12876F': readColor('down', 'dark'),
  'rgba(153,80,109,.32)': 'rgba(233,147,173,.32)',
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
    legend: {...fields(layout.legend), bgcolor: surface, font: font(fields(layout.legend).font)},
    hoverlabel: {...fields(layout.hoverlabel), bgcolor: surface, bordercolor: axisLine,
      font: font(fields(layout.hoverlabel).font)},
    ...(layout.title ? { title: {...fields(layout.title), font: font(fields(layout.title).font)} } : {}),
    ...(Array.isArray(layout.annotations) ? { annotations: layout.annotations.map(annotation => ({
      ...fields(annotation), bordercolor: darkColors(fields(annotation).bordercolor),
      font: fields(fields(annotation).font).color === '#000000'
        ? fields(annotation).font : font(fields(annotation).font),
    })) } : {}),
  }
}

function chartData(figure: Figure, dark: boolean, compact: boolean) {
  const data = (dark ? darkColors(figure.data) : structuredClone(figure.data)) as Data[]
  if (compact) {
    for (const trace of data) {
      if (trace.name === '同标的买入持有') trace.name = '买入持有基准'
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

export function Chart({figure, height, scroll, fitContainer = false, onClick, highlight}: {
  figure: Figure
  height: number
  scroll?: {label: string; hint: string}
  fitContainer?: boolean
  onClick?: (event: Readonly<PlotMouseEvent>) => void
  highlight?: Partial<Shape> | null
}) {
  const container = useRef<HTMLDivElement>(null)
  const mountPoint = useRef<HTMLDivElement>(null)
  const [mounted, setMounted] = useState(false)
  const [width, setWidth] = useState<number>()
  const [graph, setGraph] = useState<HTMLElement>()
  const theme = useTheme()
  const {pathname} = useLocation()
  const dark = theme === 'dark' && !pathname.startsWith('/reports/')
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
    if ((!fitContainer && !scroll) || !container.current) return
    const observer = new ResizeObserver(([entry]) => {
      const size = Math.floor(entry.contentRect.width)
      if (size > 0) setWidth(size)
    })
    observer.observe(container.current)
    return () => observer.disconnect()
  }, [fitContainer, scroll])
  const chartHeight = Math.max(height, typeof figure.layout.height === 'number' ? figure.layout.height : 0)
  const compact = width != null && width < 480
  const data = useMemo(() => chartData(figure, dark, compact), [figure, dark, compact])
  const layout = useMemo(() => {
    const source = structuredClone(figure.layout)
    const themed = dark ? darkLayout(source) : source
    // 窄容器使用两列图例，给净值和回撤保留绘图区。
    const legend = fields(themed.legend)
    const xaxis = fields(themed.xaxis)
    const isNav = 'yaxis2' in themed && themed.hoversubplots === 'axis'
    const dates = compact && isNav ? fields(figure.data[0]).x : null
    const positions = Array.isArray(dates) && dates.length >= 3
      ? [.16, .5, .84].map(fraction => dates[Math.round((dates.length - 1) * fraction)])
      : undefined
    const attribution = themed.uirevision === 'portfolio-attribution'
    const displayWidth = scroll && width != null ? Math.max(width, attribution ? 580 : 520) : width
    return {
      ...themed,
      ...(compact
        ? {
            legend: {...legend, entrywidthmode: 'fraction', entrywidth: 0.5,
              font: {...fields(legend.font), size: 11}},
          }
        : {}),
      xaxis: {
        ...xaxis,
        ...(compact && isNav ? {nticks: 3, ...(positions ? {tickmode: 'array', tickvals: positions} : {})} : {}),
        ...(attribution ? {tickangle: -90} : {}),
        tickfont: {...fields(xaxis.tickfont), size: compact && isNav ? 11 : Math.max(11, Number(fields(xaxis.tickfont).size ?? 13))},
      },
      ...(attribution ? {margin: {...fields(themed.margin), b: 100}} : {}),
      autosize: displayWidth == null, width: displayWidth, height: chartHeight,
    } as Partial<Layout>
  }, [figure, width, chartHeight, dark, scroll, compact])
  const plot = mounted ? <Plot onClick={onClick} onInitialized={(_, element) => setGraph(element)} data={data}
    layout={layout} config={chartConfig}
    useResizeHandler={!fitContainer && !scroll} style={{width: '100%', height: chartHeight,
      ...(scroll && figure.layout.uirevision === 'portfolio-attribution' ? {minWidth: 580} : {})}} />
    : <div style={{height: chartHeight}}><Skeleton shape="chart" label="正在加载图表" /></div>

  if (scroll) {
    return <div className={styles.monthlyChart}>
      <p className={styles.scrollHint}>{scroll.hint}</p>
      <div className={styles.monthlyScroll} ref={node => { container.current = node; mountPoint.current = node }} tabIndex={0} role="region" aria-label={scroll.label}>
        {plot}
      </div>
    </div>
  }

  return <div className={styles.chart} ref={node => {
    container.current = node
    mountPoint.current = node
  }}>{plot}</div>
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
