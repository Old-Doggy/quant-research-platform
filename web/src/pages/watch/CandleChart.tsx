import { useEffect, useRef, useState } from 'react'
import type { RefObject } from 'react'
import { readColor } from '../../design/tokens'
import type { Theme } from '../../design/theme'
import { getTheme, useTheme } from '../../design/theme'
import { formatNumber, formatPrice } from './market'
import type { ChartPayload, IndicatorSeries, Marker } from './market'
import styles from './Watch.module.css'

type Point = { time: string; value?: number; color?: string }
type Range = { from: number; to: number }
type ChartPointer = { time?: string; hoveredObjectId?: string | number }
type Series = {
  setData: (data: Point[]) => void
  priceToCoordinate: (price: number) => number | null
  applyOptions: (options: { visible?: boolean; color?: string }) => void
  createPriceLine: (options: { price: number; color: string; lineStyle: number; lineWidth: number;
    axisLabelVisible: boolean; title: string }) => { applyOptions: (options: { color: string }) => void }
}
type TimeScale = {
  setVisibleLogicalRange: (range: Range) => void
  getVisibleLogicalRange: () => Range | null
  subscribeVisibleLogicalRangeChange: (callback: (range: Range | null) => void) => void
  timeToCoordinate: (time: string) => number | null
}
type Chart = {
  addCandlestickSeries: (options: object) => {
    setData: (bars: ChartPayload['bars']) => void
    setMarkers: (markers: Marker[]) => void
    applyOptions: (options: object) => void
  }
  addHistogramSeries: (options: object) => Series
  addLineSeries: (options: object) => Series
  removeSeries: (series: Series) => void
  timeScale: () => TimeScale
  priceScale: (id: string) => { width: () => number }
  applyOptions: (options: object) => void
  resize: (width: number, height: number) => void
  subscribeClick: (callback: (event: ChartPointer) => void) => void
  subscribeCrosshairMove: (callback: (event: ChartPointer) => void) => void
  remove: () => void
}
type Engine = { createChart: (element: HTMLElement, options: object) => Chart }
type ChartWindow = Window & { LightweightCharts?: Engine }
let loading: Promise<Engine> | undefined

function loadEngine() {
  const engine = (window as ChartWindow).LightweightCharts
  if (engine) return Promise.resolve(engine)
  loading ??= new Promise<Engine>((resolve, reject) => {
    const script = document.createElement('script')
    script.src = `${import.meta.env.BASE_URL}vendor/lightweight-charts.standalone.production.js`
    const fail = () => {
      script.remove()
      reject(new Error('图表引擎加载失败'))
    }
    script.onload = () => {
      const loaded = (window as ChartWindow).LightweightCharts
      if (loaded) resolve(loaded)
      else fail()
    }
    script.onerror = fail
    document.head.append(script)
  }).catch(error => {
    loading = undefined
    throw error
  })
  return loading
}

type Settings = {
  overlay: 'MA' | 'BOLL' | 'none'
  indicator: 'MACD' | 'RSI'
  showEvents: boolean
}
type Controls = {
  theme: (theme: Theme) => void
  settings: (settings: Settings) => void
  showRecent: (count: number) => void
  focusEvent: (id: string | null) => void
}
type Props = Settings & {
  payload: ChartPayload
  digits: number
  volumeUnit: '手' | '股'
  range: { count: number }
  selected: string | null
  onMarker: (ids: string[]) => void
}
const axisWidth = 64
const noPriceLabel = { priceLineVisible: false, lastValueVisible: false }

function chartColors(theme: Theme) {
  const color = (key: Parameters<typeof readColor>[0]) => readColor(key, theme)
  return {
    layout: { background: { color: color('surface') }, textColor: color('textSecondary'), fontSize: 11,
      fontFamily: 'Arial, "Liberation Sans", sans-serif', attributionLogo: false },
    grid: { vertLines: { visible: false }, horzLines: { color: color('border') } },
    crosshair: { mode: 0, vertLine: { color: color('benchmark'), labelVisible: false },
      horzLine: { color: color('benchmark'), labelVisible: true } },
    border: color('border'),
    up: color('up'),
    down: color('down'),
  }
}

function indicatorColor(item: IndicatorSeries, theme: Theme) {
  const token = item.column === 'macd_hist' || item.style === 'dashed' ? 'textSecondary'
    : item.column === 'macd_signal' || item.column === 'boll_mid20' ? 'warning' : 'primary'
  return readColor(token, theme)
}

function mountChart(engine: Engine, panes: HTMLElement[], payload: ChartPayload, digits: number, volumeUnit: Props['volumeUnit'],
  markerLine: HTMLElement, volumeMid: HTMLElement, studyTicks: HTMLElement, dateTicks: HTMLElement,
  onMarker: Props['onMarker'], onHover: (time: string | undefined) => void) {
  let colors = chartColors(getTheme())
  const charts = panes.map((pane, index) => engine.createChart(pane, {
    width: pane.clientWidth,
    height: pane.clientHeight,
    layout: colors.layout,
    grid: colors.grid,
    rightPriceScale: { minimumWidth: axisWidth, borderColor: colors.border, entireTextOnly: index === 2,
      scaleMargins: { top: index === 0 ? .15 : .26, bottom: .12 } },
    timeScale: { visible: index === 2, borderColor: colors.border, fixLeftEdge: true, fixRightEdge: true,
      minBarSpacing: payload.density.min_bar_spacing, minimumHeight: 29, tickMarkFormatter: () => '' },
    crosshair: colors.crosshair,
    handleScale: { axisPressedMouseMove: { time: true, price: false }, mouseWheel: true, pinch: true },
  }))
  const [priceChart, volumeChart, indicatorChart] = charts
  const scales = charts.map(chart => chart.timeScale())
  const times = payload.bars.map(bar => bar.time)
  const last = times.length - 1
  const indices = new Map(times.map((time, index) => [time, index]))
  const months = times.filter((time, index) => index === 0 || time.slice(0, 7) !== times[index - 1].slice(0, 7))
  const priceFormat = { type: 'price', precision: digits, minMove: 10 ** -digits }
  const candleColors = () => ({ upColor: colors.up, wickUpColor: colors.up, downColor: colors.down, wickDownColor: colors.down })
  const candles = priceChart.addCandlestickSeries({ priceFormat, borderVisible: false,
    priceLineVisible: false, lastValueVisible: true, ...candleColors() })
  candles.setData(payload.bars)
  const volumes = new Map(payload.volume.map(point => [point.time, point.value]))
  const recentVolumeMax = Math.max(0, ...times.slice(-63).map(time => volumes.get(time) ?? 0))
  const volumeFormat = (value: number) => {
    const size = Math.abs(value)
    const [scale, magnitude] = size >= 1e8 ? [1e8, '亿'] : size >= 1e4 ? [1e4, '万'] : [1, '']
    const compact = value / scale
    return `${Number(compact.toFixed(Math.abs(compact) >= 100 ? 0 : 1))}${magnitude}${volumeUnit}`
  }
  const volume = volumeChart.addHistogramSeries({ ...noPriceLabel,
    autoscaleInfoProvider: (defaultScale: () => {priceRange: {minValue: number; maxValue: number}} | null) => {
      const scale = defaultScale()
      const range = scales[1].getVisibleLogicalRange()
      if (scale && range && range.to >= last - 1 && range.from >= last - 63) {
        return {...scale, priceRange: {...scale.priceRange, maxValue: Math.max(scale.priceRange.maxValue, recentVolumeMax)}}
      }
      return scale
    },
    priceFormat: {type: 'custom', minMove: 1, formatter: volumeFormat},
  })
  function paintVolume() {
    volume.setData(payload.bars.map(({ time, open, close }) => {
      const value = volumes.get(time)
      return value === undefined ? { time } : { time, value, color: (close >= open ? colors.up : colors.down) + 'E6' }
    }))
  }
  paintVolume()
  function addSeries(target: Chart, item: IndicatorSeries, isOverlay: boolean) {
    const histogram = item.column === 'macd_hist'
    const seriesFormat = isOverlay ? priceFormat : item.column.startsWith('macd')
      ? { type: 'custom', minMove: .01, formatter: (value: number) => `${value.toFixed(2)}元` }
      : undefined
    const rsi = item.column.startsWith('rsi')
    const options = { ...noPriceLabel, visible: !isOverlay, color: indicatorColor(item, getTheme()),
      ...(rsi ? {autoscaleInfoProvider: () => ({priceRange: {minValue: 0, maxValue: 100}}),
        priceFormat: {type: 'custom', minMove: 1, formatter: () => ''}} : {}),
      ...(seriesFormat ? { priceFormat: seriesFormat } : {}) }
    const series = histogram
      ? target.addHistogramSeries(options)
      : target.addLineSeries({ ...options, lineWidth: item.style === 'dashed' ? 1 : 2,
          lineStyle: item.style === 'dashed' || item.column === 'macd_signal' ? 2 : 0 })
    const data = new Map(item.data.map(point => [point.time, point.value]))
    // Whitespace preserves shared logical indices through indicator warm-up.
    const points = times.map(time => data.has(time) ? {time, value: data.get(time)} : {time})
    const paint = () => series.setData(histogram ? points.map(point => point.value === undefined ? point
      : {...point, color: (point.value >= 0 ? colors.up : colors.down) + 'D9'}) : points)
    paint()
    return { series, item, paint }
  }
  const overlays = payload.indicators.filter(item => item.key === 'MA' || item.key === 'BOLL')
    .map(item => ({ key: item.key, lines: item.series.map(series => addSeries(priceChart, series, true)) }))
  let study: Settings['indicator'] | undefined
  let studies: ReturnType<typeof addSeries>[] = []
  let references: ReturnType<Series['createPriceLine']>[] = []
  const markerGroups = new Map<string, Marker>()
  for (const { time: date, id, event_ids, position, shape } of payload.markers) {
    const time = times.findLast(barTime => barTime <= date)
    if (!time) continue
    const key = `${time}:${position}`
    const existing = markerGroups.get(key)
    if (existing) existing.event_ids.push(...event_ids)
    else markerGroups.set(key, {
      time, id, event_ids: [...event_ids], position, shape, color: position === 'belowBar' ? colors.up : colors.down,
    })
  }
  const markers = [...markerGroups.values()]
  const markerById = new Map(markers.map(marker => [marker.id, marker]))
  let eventsVisible = true
  let focused: Marker | undefined
  let current: Range | null = null
  let syncing = false
  let frame = 0
  let rangeFrame = 0
  let recentCount: number | undefined
  let studyMotion: Animation | undefined
  let axis = axisWidth
  let previousDateTicks = ''
  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)')

  function stopRangeMotion() {
    cancelAnimationFrame(rangeFrame)
  }

  for (const pane of panes) {
    pane.addEventListener('pointerdown', stopRangeMotion, {capture: true, passive: true})
    pane.addEventListener('wheel', stopRangeMotion, {capture: true, passive: true})
  }

  function paintFocus() {
    const x = focused && eventsVisible ? scales[0].timeToCoordinate(focused.time) : null
    markerLine.hidden = x == null || x < 0 || x >= panes[0].clientWidth - axis
    markerLine.style.left = `${x ?? 0}px`
    markerLine.dataset.barDate = focused?.time ?? ''
  }
  function scheduleLayout() {
    cancelAnimationFrame(frame)
    frame = requestAnimationFrame(() => {
      const width = Math.max(axisWidth, ...charts.map(chart => chart.priceScale('right').width()))
      if (width !== axis) {
        axis = width
        charts.forEach(chart => chart.applyOptions({ rightPriceScale: { minimumWidth: axis } }))
      }
      paintFocus()
      const limit = panes[2].clientWidth - axis
      const visible = months.flatMap(time => {
        const x = scales[2].timeToCoordinate(time)
        if (x == null || x < 25 || x > limit - 25) return []
        return [{x: Math.round(x), label: time.slice(0, 7)}]
      })
      const labels: typeof visible = []
      for (const tick of visible) {
        if (!labels.length || tick.x - labels[labels.length - 1].x >= 62) labels.push(tick)
      }
      const dateKey = JSON.stringify(labels)
      if (previousDateTicks !== dateKey) {
        previousDateTicks = dateKey
        dateTicks.replaceChildren(...labels.map(({x, label}) => {
          const tick = document.createElement('span')
          tick.textContent = label
          tick.style.left = `${x}px`
          return tick
        }))
      }
      const range = scales[1].getVisibleLogicalRange()
      const showVolumeMid = panes[1].clientHeight < 55 && range && range.to >= last - 1 && range.from >= last - 63
      const level = recentVolumeMax / 2
      const y = showVolumeMid && level > 0 ? volume.priceToCoordinate(level) : null
      volumeMid.hidden = y == null || y < 8 || y > panes[1].clientHeight - 13
      if (!volumeMid.hidden) {
        volumeMid.style.top = `${y}px`
        volumeMid.style.width = `${axis}px`
        volumeMid.textContent = volumeFormat(level)
      }
      const rsi = study === 'RSI' ? studies[0]?.series : undefined
      studyTicks.hidden = !rsi
      if (rsi) {
        studyTicks.style.width = `${axis}px`
        const plotHeight = panes[2].querySelector('tr:first-child td:nth-child(2)')?.clientHeight ?? 0
        for (const label of studyTicks.querySelectorAll<HTMLElement>('[data-scale-value]')) {
          const value = Number(label.dataset.scaleValue)
          const position = rsi.priceToCoordinate(value)
          // Short panes may only have space for the two reference levels.
          label.hidden = position == null || (value === 0 || value === 100) && plotHeight < 76
          if (position != null) label.style.top = `${position}px`
        }
      }
    })
  }
  function setRange(range: Range) {
    if (syncing) return
    const drawable = Math.max(1, panes[0].clientWidth - axis)
    const minimum = Math.min(times.length, payload.zoom.min_visible_bars)
    // Enforce a pixel-density cap while preserving a usable window on wide screens.
    const maximumSpacing = Math.max(payload.density.max_bar_spacing, drawable / minimum)
    const minSpan = Math.max(minimum - 1, drawable / maximumSpacing - 1)
    const maxSpan = Math.min(last, payload.zoom.max_visible_bars - 1)
    const span = Math.min(maxSpan, Math.max(minSpan, range.to - range.from))
    const to = Math.min(last, Math.max(span, range.to))
    current = { from: to - span, to }
    syncing = true
    for (const scale of scales) {
      const existing = scale.getVisibleLogicalRange()
      if (!existing || Math.abs(existing.from - current.from) > .01 || Math.abs(existing.to - current.to) > .01) {
        scale.setVisibleLogicalRange(current)
      }
    }
    syncing = false
    scheduleLayout()
  }

  const resize = () => {
    syncing = true
    charts.forEach((chart, index) => {
      const pane = panes[index]
      chart.resize(pane.clientWidth, pane.clientHeight)
      chart.applyOptions({ timeScale: {
        minBarSpacing: Math.min(payload.density.min_bar_spacing, Math.max(1, pane.clientWidth - axis) / times.length),
      } })
    })
    syncing = false
    if (current) setRange(current)
    else scheduleLayout()
  }
  const observer = new ResizeObserver(resize)
  panes.forEach(pane => observer.observe(pane))
  scales.forEach(scale => scale.subscribeVisibleLogicalRangeChange(range => { if (range) setRange(range) }))
  charts.forEach(chart => chart.subscribeCrosshairMove(event => onHover(event.time)))
  priceChart.subscribeClick(event => {
    if (!eventsVisible) return
    const marker = markerById.get(String(event.hoveredObjectId))
    if (marker) onMarker(marker.event_ids)
  })
  resize()

  return {
    theme(theme: Theme) {
      colors = chartColors(theme)
      charts.forEach(chart => chart.applyOptions({
        layout: colors.layout, grid: colors.grid, crosshair: colors.crosshair,
        timeScale: { borderColor: colors.border }, rightPriceScale: { borderColor: colors.border },
      }))
      candles.applyOptions(candleColors())
      for (const { series, item, paint } of [...overlays.flatMap(group => group.lines), ...studies]) {
        series.applyOptions({ color: indicatorColor(item, theme) })
        if (item.column === 'macd_hist') paint()
      }
      indicatorChart.applyOptions({crosshair: {horzLine: {labelVisible: study !== 'RSI'}}})
      references.forEach(line => line.applyOptions({ color: readColor('benchmark', theme) }))
      markers.forEach(marker => { marker.color = marker.position === 'belowBar' ? colors.up : colors.down })
      candles.setMarkers(eventsVisible ? markers : [])
      paintVolume()
      scheduleLayout()
    },
    settings({ overlay, indicator, showEvents }: Settings) {
      overlays.forEach(group => group.lines.forEach(({ series }) =>
        series.applyOptions({ visible: group.key === overlay })))
      if (study !== indicator) {
        // The first series on the price scale owns its formatter, even when hidden.
        syncing = true
        studies.forEach(({ series }) => indicatorChart.removeSeries(series))
        studies = payload.indicators.find(item => item.key === indicator)?.series
          .map(series => addSeries(indicatorChart, series, false)) ?? []
        const first = studies[0]?.series
        references = first ? (indicator === 'RSI' ? [30, 70] : [0]).map(price => first.createPriceLine({
          price, color: readColor('benchmark', getTheme()), lineStyle: 2, lineWidth: 1,
          axisLabelVisible: false, title: '',
        })) : []
        syncing = false
        study = indicator
        indicatorChart.applyOptions({crosshair: {horzLine: {labelVisible: indicator !== 'RSI'}}})
        if (current) {
          syncing = true
          scales[2].setVisibleLogicalRange(current)
          syncing = false
        }
        studyMotion?.cancel()
        studyMotion = reduceMotion.matches ? undefined : panes[2].animate(
          [{opacity: .62}, {opacity: 1}], {duration: 160, easing: 'ease-out'},
        )
      }
      eventsVisible = showEvents
      candles.setMarkers(showEvents ? markers : [])
      scheduleLayout()
    },
    showRecent(count: number) {
      stopRangeMotion()
      const previous = current
      const target = { from: Math.max(0, times.length - count), to: last }
      const immediate = recentCount === undefined || !previous || reduceMotion.matches
      recentCount = count
      if (immediate || !previous) {
        setRange(target)
        return
      }
      const start = performance.now()
      const draw = (now: number) => {
        const progress = reduceMotion.matches ? 1 : Math.min(1, (now - start) / 260)
        const eased = 1 - (1 - progress) ** 3
        setRange({from: previous.from + (target.from - previous.from) * eased,
          to: previous.to + (target.to - previous.to) * eased})
        if (progress < 1) rangeFrame = requestAnimationFrame(draw)
      }
      rangeFrame = requestAnimationFrame(draw)
    },
    focusEvent(id: string | null) {
      focused = id ? markers.find(marker => marker.event_ids.includes(id)) : undefined
      const index = focused && indices.get(focused.time)
      if (index !== undefined && current && (index < current.from + 1 || index > current.to - 1)) {
        stopRangeMotion()
        const half = (current.to - current.from) / 2
        setRange({ from: index - half, to: index + half })
      }
      scheduleLayout()
    },
    destroy() {
      observer.disconnect()
      cancelAnimationFrame(frame)
      stopRangeMotion()
      studyMotion?.cancel()
      for (const pane of panes) {
        pane.removeEventListener('pointerdown', stopRangeMotion, true)
        pane.removeEventListener('wheel', stopRangeMotion, true)
      }
      charts.forEach(chart => chart.remove())
    },
  }
}

export function CandleChart({ payload, digits, volumeUnit, range, overlay, indicator, showEvents, selected, onMarker }: Props) {
  const theme = useTheme()
  const price = useRef<HTMLDivElement>(null)
  const volume = useRef<HTMLDivElement>(null)
  const study = useRef<HTMLDivElement>(null)
  const marker = useRef<HTMLDivElement>(null)
  const volumeMid = useRef<HTMLSpanElement>(null)
  const studyTicks = useRef<HTMLDivElement>(null)
  const dateTicks = useRef<HTMLDivElement>(null)
  const [controls, setControls] = useState<Controls | null>(null)
  const [hover, setHover] = useState<string>()
  const [error, setError] = useState(false)

  useEffect(() => {
    let disposed = false
    let destroy: (() => void) | undefined
    if (payload.bars.length === 0) return
    loadEngine().then(engine => {
      if (disposed || !price.current || !volume.current || !study.current || !marker.current || !volumeMid.current || !studyTicks.current || !dateTicks.current) return
      const chart = mountChart(engine, [price.current, volume.current, study.current], payload, digits, volumeUnit,
        marker.current, volumeMid.current, studyTicks.current, dateTicks.current, onMarker, setHover)
      destroy = chart.destroy
      setControls(chart)
    }).catch(() => { if (!disposed) setError(true) })
    return () => { disposed = true; destroy?.() }
  }, [payload, digits, volumeUnit, onMarker])

  useEffect(() => controls?.theme(theme), [controls, theme])
  useEffect(() => controls?.settings({ overlay, indicator, showEvents }), [controls, overlay, indicator, showEvents])
  useEffect(() => controls?.showRecent(range.count), [controls, range])
  useEffect(() => controls?.focusEvent(selected), [controls, selected])

  const bar = payload.bars.find(item => item.time === hover) ?? payload.bars.at(-1)
  const text = (value: number | undefined) => formatPrice(value ?? null, digits)
  const volumeAtBar = payload.volume.find(item => item.time === bar?.time)
  const readout = (key: string, precision: number) => payload.indicators.find(item => item.key === key)?.series.map(line => {
    const names: Record<string, string> = {macd_signal: '信号线', macd_hist: '柱',
      boll_upper20: '上轨', boll_mid20: '中轨', boll_lower20: '下轨'}
    const label = names[line.column] ?? line.label
    const value = formatPrice(line.data.find(p => p.time === bar?.time)?.value ?? null, precision)
    return <span key={line.column} style={{ color: indicatorColor(line, theme) }}>
      {label} {value}{key === 'MACD' && value !== '—' ? '元' : ''}
    </span>
  })

  function pane(label: string, ref: RefObject<HTMLDivElement | null>, values: React.ReactNode, main = false) {
    return <section aria-label={label} className={styles.pane}>
      <div className={styles.canvas} ref={ref} />
      {ref === volume && <span ref={volumeMid} hidden className={styles.volumeMid} />}
      {ref === study && <div ref={studyTicks} hidden className={styles.studyTicks} aria-hidden="true">
        {[100, 70, 30, 0].map(value => <span key={value} data-scale-value={value}>{value}</span>)}
      </div>}
      {ref === study && <div ref={dateTicks} className={styles.dateTicks} />}
      <div className={styles.readout}><strong>{label}</strong>{values}</div>
      {main && <div ref={marker} hidden className={styles.eventLine} data-testid="event-highlight" aria-hidden="true" />}
    </section>
  }
  return <div aria-label="行情图表" className={styles.chart}>
    {error && <p className={styles.chartError} role="alert">图表引擎加载失败</p>}
    {pane('价格', price, <>
      <span>{bar?.time}</span><span>开 {text(bar?.open)}</span><span>高 {text(bar?.high)}</span>
      <span>低 {text(bar?.low)}</span><strong>收 {text(bar?.close)} 元</strong>{readout(overlay, digits)}
    </>, true)}
    {pane('成交量', volume, <span>{formatNumber(volumeAtBar?.value ?? null)} {volumeUnit}</span>)}
    {pane(indicator, study, <>{readout(indicator, 2)}{indicator === 'RSI' && <span>0–100 · 30 / 70 参考</span>}</>)}
  </div>
}
