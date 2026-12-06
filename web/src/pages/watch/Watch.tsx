import { useCallback, useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useLocalSymbols } from '../../app/api'
import { Drawer } from '../run/Drawer'
import { CandleChart } from './CandleChart'
import { eventSide, formatNumber, formatPrice, periodLabels, periods, priceDigits, ranges, useWatch, useWatchlist } from './market'
import type { WatchPeriod } from './market'
import type { MarketEvent } from './market'
import styles from './Watch.module.css'

type Data = NonNullable<ReturnType<typeof useWatch>['data']>
type Panel = 'settings' | 'overlay' | 'inspector' | 'event' | null

function SymbolPicker({ onSelect }: { onSelect: (symbol: string) => void }) {
  const [value, setValue] = useState('')
  const [open, setOpen] = useState(false)
  const matches = useLocalSymbols('/watch/symbols', value)
  return <div className={styles.symbolPicker} onBlur={event => {
    if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false)
  }} onKeyDown={event => {
    if (event.key === 'Escape') setOpen(false)
  }}>
    <input type="search" aria-label="搜索本地标的" placeholder="搜索代码…" value={value}
      onFocus={() => setOpen(true)} onChange={event => {
        setValue(event.target.value)
        setOpen(true)
      }} />
    {open && value.trim().length >= 2 && <div className={styles.symbolMatches}>
      {matches.isPending ? <p role="status">搜索中…</p> : matches.isError ? <p role="status">无法读取本地目录</p> :
        matches.data?.items.length ? <ul aria-label="匹配标的">
          {matches.data.items.map(symbol => <li key={symbol}><button type="button" onClick={() => {
            setOpen(false)
            setValue('')
            onSelect(symbol)
          }}>{symbol}</button></li>)}
        </ul> : <p role="status">没有匹配标的</p>}
    </div>}
  </div>
}

function Watchlist({ active, onSelect }: { active: string | null; onSelect: (symbol: string) => void }) {
  const query = useWatchlist()

  return <section className={styles.watchlist} aria-label="自选日线">
    <h2>自选日线</h2>
    {query.isPending ? <p role="status">正在读取自选…</p> :
      query.isError ? <p>自选日线读取失败。</p> :
      !query.data.items.length ? <p>暂无自选标的</p> :
      <ul className={styles.watchlistStrip} tabIndex={0} aria-label="自选标的列表">
        {query.data.items.map(({ symbol, close, change_pct, as_of }) => {
          const direction = change_pct == null || change_pct === 0 ? '' : change_pct > 0 ? styles.up : styles.down
          const change = change_pct == null ? '—' : `${change_pct > 0 ? '+' : ''}${(change_pct * 100).toFixed(2)}%`
          return <li key={symbol}><button type="button" aria-label={`查看 ${symbol}`}
            aria-pressed={active === symbol} disabled={close == null} onClick={() => onSelect(symbol)}>
            <strong>{symbol}</strong>
            <span>最新 {close == null ? '—' : formatPrice(close, priceDigits(close))}</span>
            <span className={direction}>涨跌 {change}</span>
            {as_of ? <time dateTime={as_of}>截至 {as_of}</time> : <small>无可用日线</small>}
          </button></li>
        })}
      </ul>}
  </section>
}

const sourceUnit = '源文件原始单位'

function QuoteHeader({ data, digits, picker }: { data: Data; digits: number; picker: ReactNode }) {
  const { quote, context } = data
  const fields = [['开', 'open'], ['高', 'high'], ['低', 'low'], ['收', 'close']] as const
  const sign = quote.change === null || quote.change === 0 ? '' : quote.change > 0 ? '+' : '−'
  const direction = sign === '+' ? styles.up : sign ? styles.down : ''
  return <header className={styles.quote} aria-label="报价">
    <div className={styles.security}>
      {data.name !== data.symbol && <strong>{data.name}</strong>}
      <small>{data.symbol}</small>
      <span className={styles.source}>{context.source === 'local' ? '本地行情' : '演示'}</span>
    </div>
    <div className={styles.latest}>
      <strong aria-label="最新价">{formatPrice(quote.close, digits)}</strong>
      <div className={`${styles.change} ${direction}`} aria-label="涨跌">
        <span>{sign}{formatPrice(quote.change === null ? null : Math.abs(quote.change), digits)}</span>{' '}
        <span>{quote.change_pct === null ? '—' : `${sign}${(Math.abs(quote.change_pct) * 100).toFixed(2)}%`}</span>
      </div>
    </div>
    <dl className={styles.quoteFields}>
      {fields.map(([label, field]) => <div key={field}><dt>{label}</dt><dd>{formatPrice(quote[field], digits)} <small>元</small></dd></div>)}
      <div title={sourceUnit}><dt>量（原始）</dt><dd aria-label="成交量">{formatNumber(quote.volume)}</dd></div>
      <div title={sourceUnit}><dt>额（原始）</dt><dd aria-label="成交额">{formatNumber(quote.amount)}</dd>
        {quote.amount === null && <small>成交额缺失</small>}
      </div>
    </dl>
    <p className={styles.asOf}>数据截至<time dateTime={context.as_of}>{context.as_of}</time></p>
    {picker}
  </header>
}

function EventList({ events, selected, onSelect, scroll }: {
  events: MarketEvent[]; selected: string | null; onSelect: (event: MarketEvent) => void; scroll?: boolean
}) {
  return events.length ? <ul className={`${styles.events} ${scroll ? styles.inspectorEvents : ''}`}>
    {events.map(event => <li key={event.event_id}>
      <button type="button" className={styles.eventButton} aria-pressed={selected === event.event_id}
        onClick={() => onSelect(event)}>
        <time dateTime={event.date}>{event.date}</time>
        <span className={event.side === 'BUY' ? styles.up : styles.down}>{eventSide(event)}成交</span>
      </button>
    </li>)}
  </ul> : <p className={styles.notice}>当前范围暂无归档成交</p>
}

function Inspector({ data, events, selected, onSelect }: {
  data: Data; events: MarketEvent[]; selected: string | null; onSelect: (event: MarketEvent) => void
}) {
  const { context, quality } = data
  return <>
    <section className={styles.inspectorSection} aria-label="归档事件">
      <h3>事件 <small>· {events.length} 条成交</small></h3>
      <EventList events={events} selected={selected} onSelect={onSelect} scroll />
    </section>
    <section className={styles.inspectorSection} aria-label="数据质量">
      <h3>数据质量 · {quality.status}</h3>
      <p>{quality.rows} 根日线 · {quality.symbols} 只标的</p>
      <p>{quality.start} 至 {quality.end}</p>
      <dl className={styles.details}>
        <dt>必需值缺失</dt><dd>{quality.missing_required_value_rows} 行</dd>
        <dt>异常 OHLC</dt><dd>{quality.invalid_ohlc_rows} 行</dd>
        <dt>重复记录</dt><dd>{quality.duplicate_key_rows} 行</dd>
      </dl>
      {data.quote.amount === null && <p>成交额缺失 · 源文件未提供</p>}
    </section>
    <section className={styles.inspectorSection} aria-label="来源与口径">
      <h3>来源与口径</h3>
      <dl className={styles.details}>
        <dt>数据集</dt><dd>{context.dataset_id} · {context.version}</dd>
        <dt>行情</dt><dd>{context.source === 'local' ? '本地前复权' : '合成演示'} · {periodLabels[context.bar_period as WatchPeriod]}</dd>
        <dt>截至</dt><dd>{context.as_of}</dd>
        <dt>最新交易日</dt><dd>{data.quote.date}</dd>
        <dt>量额单位</dt><dd>{sourceUnit}</dd>
        <dt>事件</dt><dd>{events.length ? context.event_run_id : '暂无归档成交'}</dd>
      </dl>
    </section>
  </>
}

function Terminal({ data, period, setPeriod, setAsOf, picker, watchlist }: {
  data: Data; period: WatchPeriod; setPeriod: (period: WatchPeriod) => void; setAsOf: (date: string) => void
  picker: ReactNode; watchlist: ReactNode
}) {
  const [panel, setPanel] = useState<Panel>(null)
  const [selected, setSelected] = useState<MarketEvent | null>(null)
  const [indicator, setIndicator] = useState<'MACD' | 'RSI'>('MACD')
  const [overlay, setOverlay] = useState<'MA' | 'BOLL' | 'none'>('MA')
  const [showEvents, setShowEvents] = useState(true)
  const [range, setRange] = useState(() => ({
    count: period === '1d' && window.matchMedia('(width < 768px)').matches
      ? Math.min(data.payload.zoom.initial_visible_bars, 63) : data.payload.zoom.initial_visible_bars,
  }))
  const terminal = useRef<HTMLDivElement>(null)
  const [fullscreen, setFullscreen] = useState(false)
  const [fullscreenError, setFullscreenError] = useState(false)
  useEffect(() => {
    const sync = () => setFullscreen(document.fullscreenElement === terminal.current)
    document.addEventListener('fullscreenchange', sync)
    return () => document.removeEventListener('fullscreenchange', sync)
  }, [])
  async function toggleFullscreen() {
    setFullscreenError(false)
    try {
      if (document.fullscreenElement) await document.exitFullscreen()
      else await terminal.current?.requestFullscreen()
    } catch {
      setFullscreenError(true)
    }
  }
  const digits = priceDigits(data.quote.close)
  const events = [...data.events].reverse()

  const open = useCallback(async (next: Panel) => {
    if (document.fullscreenElement) await document.exitFullscreen()
    setPanel(next)
  }, [])
  function selectEvent(event: MarketEvent) {
    setShowEvents(true)
    setSelected(event)
    void open('event')
  }
  const markerSelected = useCallback((ids: string[]) => {
    const event = data.events.find(item => ids.includes(item.event_id))
    if (event) {
      setSelected(event)
      void open('event')
    }
  }, [data.events, open])

  const inspector = <Inspector data={data} events={events} selected={selected?.event_id ?? null} onSelect={selectEvent} />
  const titles = { settings: '图表设置', overlay: '价格叠加', inspector: '行情检查器', event: '成交事件' }
  const title = panel ? titles[panel] : null
  const description = panel === 'settings' ? '指标与行情日期' : panel === 'overlay' ? '选择主图叠加线' :
    panel === 'event' ? selected?.event_id ?? '' : '归档事件、数据质量与来源'

  return <>
    <div className={styles.terminal} ref={terminal}>
      <QuoteHeader data={data} digits={digits} picker={picker} />
      <div className={styles.body}>
        {watchlist}
        <div className={styles.market}>
          <div className={styles.toolbar} role="group" aria-label="图表工具">
            <div className={styles.periods} role="group" aria-label="行情周期">
              {periods.map(([value, label]) => <button key={value} type="button" aria-pressed={period === value}
                onClick={() => setPeriod(value)}>{label}</button>)}
            </div>
            <div className={styles.ranges} role="group" aria-label="行情区间">
              {ranges[period].map(([label, count]) => <button key={label} type="button" aria-pressed={range.count === count}
                onClick={() => setRange({ count })}>{label}</button>)}
            </div>
            <small>约 {Math.min(range.count, data.payload.bars.length)} 根</small>
            <div className={styles.tools}>
              <button type="button" aria-haspopup="dialog" onClick={() => void open('settings')}>指标 · {indicator}</button>
              <button type="button" aria-haspopup="dialog" onClick={() => void open('overlay')}>
                叠加 · {overlay === 'MA' ? 'MA20' : overlay === 'none' ? '关闭' : overlay}
              </button>
              <button type="button" aria-pressed={showEvents} onClick={() => setShowEvents(!showEvents)}>事件层</button>
              <button type="button" aria-pressed={fullscreen} onClick={() => void toggleFullscreen()}>全屏</button>
              <button type="button" className={styles.inspectorButton} aria-haspopup="dialog" onClick={() => void open('inspector')}>检查器</button>
            </div>
          </div>
          {fullscreenError && <p role="status" className={styles.notice}>当前环境无法开启全屏。</p>}
          <CandleChart payload={data.payload} digits={digits} volumeUnit={data.context.source === 'local' ? '手' : '股'} range={range} overlay={overlay} indicator={indicator}
            showEvents={showEvents} selected={selected?.event_id ?? null} onMarker={markerSelected} />
          <footer className={styles.attribution}>
            图表由 <a href="https://www.tradingview.com/" target="_blank" rel="noreferrer">TradingView</a> 提供
          </footer>
        </div>
        <aside className={styles.inspector} aria-label="行情检查器">
          <h2>检查器</h2>{inspector}
        </aside>
      </div>
      <section className={styles.eventStrip} aria-label="最近 20 条事件">
        <h2>最近成交</h2>
        <EventList events={events.slice(0, 20)} selected={selected?.event_id ?? null} onSelect={selectEvent} />
      </section>
    </div>
    <Drawer title={title} description={description} onClose={() => setPanel(null)}>
      {panel === 'inspector' && inspector}
      {panel === 'event' && selected && <>
        <dl className={styles.details}>
          <dt>交易日</dt><dd>{selected.date}</dd>
          <dt>方向</dt><dd>{eventSide(selected)}</dd>
          <dt>成交价</dt><dd>{formatPrice(selected.price, digits)}</dd>
          <dt>成交数量</dt><dd>{formatNumber(selected.quantity)}</dd>
        </dl>
        {selected.reason_text_public && <p className={styles.notice}>{selected.reason_text_public}</p>}
      </>}
      {panel === 'overlay' && <div className={styles.settings}>
        <fieldset><legend>主图叠加</legend>
          {([['MA', 'MA20'], ['BOLL', 'BOLL'], ['none', '关闭叠加']] as const).map(([key, label]) =>
            <button key={key} type="button" aria-pressed={overlay === key} onClick={() => setOverlay(key)}>{label}</button>)}
        </fieldset>
      </div>}
      {panel === 'settings' && <div className={styles.settings}>
        <fieldset><legend>副图</legend>
          {(['MACD', 'RSI'] as const).map(key => <button key={key} type="button" aria-pressed={indicator === key}
            onClick={() => setIndicator(key)}>{key}</button>)}
        </fieldset>
        <form onSubmit={event => {
          event.preventDefault()
          setAsOf(String(new FormData(event.currentTarget).get('as_of')))
          setPanel(null)
        }}>
          <label>行情截至日期<input type="date" name="as_of" required defaultValue={data.context.as_of} /></label>
          <button className={styles.apply} type="submit">应用日期</button>
        </form>
      </div>}
    </Drawer>
  </>
}

export function Watch() {
  const [params, setParams] = useSearchParams()
  const symbol = params.get('symbol') || 'SYNTH_SINGLE'
  const dataset = params.get('dataset_id')
  const source = params.get('source') ?? 'auto'
  const asOf = params.get('as_of') ?? (source === 'local' || dataset === 'local-daily' ? '' : '2024-02-26')
  const period = periods.find(([value]) => value === params.get('bar_period'))?.[0] ?? '1d'
  const query = useWatch(symbol, dataset, asOf, source, period)
  function selectLocal(selected: string) {
    const next = new URLSearchParams({ symbol: selected, source: 'local' })
    if (params.has('as_of')) next.set('as_of', asOf)
    if (period !== '1d') next.set('bar_period', period)
    setParams(next)
  }
  const picker = <SymbolPicker onSelect={selectLocal} />
  const watchlist = <Watchlist active={source === 'local' || query.data?.context.source === 'local' ? symbol.toUpperCase() : null}
    onSelect={selectLocal} />
  return <div className={styles.watch}>
    <h1 className={styles.title}>看盘</h1>
    {!query.data && watchlist}
    {query.isPending && <p className={styles.status} role="status">正在读取{periodLabels[period]}行情…</p>}
    {query.isError && <p className={styles.status} role="alert">
      无法读取 {symbol} 的行情。<button type="button" onClick={() => setParams({})}>查看演示标的</button>
    </p>}
    {query.isError && picker}
    {query.data && <Terminal key={`${query.data.symbol}:${query.data.context.source}:${query.data.context.as_of}:${period}`}
      data={query.data} period={period} watchlist={watchlist} setPeriod={nextPeriod => {
        const next = new URLSearchParams(params)
        next.set('bar_period', nextPeriod)
        setParams(next)
      }} picker={picker} setAsOf={date => {
      const next = new URLSearchParams(params)
      next.set('as_of', date)
      setParams(next)
    }} />}
  </div>
}
