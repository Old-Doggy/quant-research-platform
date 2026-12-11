import { useQuery } from '@tanstack/react-query'
import { get } from '../../app/api'

type TimePoint = { time: string }
export type Quote = {
  date: string
  open: number
  high: number
  low: number
  close: number
  pre_close: number | null
  change: number | null
  change_pct: number | null
  volume: number | null
  amount: number | null
}
export type MarketEvent = {
  event_id: string
  date: string
  type: string
  side: string
  price: number | null
  quantity: number | null
  reason_text_public?: string
}
type Bar = TimePoint & Pick<Quote, 'open' | 'high' | 'low' | 'close'>
type ValuePoint = TimePoint & { value: number; color?: string }
export type IndicatorSeries = {
  label: string
  column: string
  color: string
  style?: string
  data: ValuePoint[]
}
export type Marker = TimePoint & {
  id: string
  event_ids: string[]
  position: 'aboveBar' | 'belowBar'
  shape: 'arrowUp' | 'arrowDown'
  color: string
}
export type ChartPayload = {
  bars: Bar[]
  volume: ValuePoint[]
  markers: Marker[]
  indicators: { key: string; series: IndicatorSeries[] }[]
  zoom: { min_visible_bars: number; max_visible_bars: number; initial_visible_bars: number }
  density: { min_bar_spacing: number; max_bar_spacing: number }
}
type WatchlistQuote = Pick<Quote, 'change' | 'change_pct' | 'volume'> & {
  symbol: string; close: number | null; as_of: string | null
}

export function useWatchlist() {
  return useQuery({
    queryKey: ['watchlist'],
    queryFn: () => get<{ items: WatchlistQuote[] }>('/watch/watchlist'),
  })
}

export type WatchPeriod = '1d' | '1w' | '1m'
export type WatchResponse = {
  symbol: string
  name: string
  context: {
    dataset_id: string; version: string; as_of: string; bar_period: string; price_mode: string
    source: 'demo' | 'local'; event_run_id: string | null
  }
  quote: Quote
  payload: ChartPayload
  events: MarketEvent[]
  quality: {
    status: string; rows: number; symbols: number; start: string; end: string
    missing_required_value_rows: number; invalid_ohlc_rows: number; duplicate_key_rows: number
  }
}
export function watchRequest(params: URLSearchParams) {
  const symbol = params.get('symbol') || 'SYNTH_SINGLE'
  const dataset = params.get('dataset_id')
  const asOf = params.get('as_of')
  const period = periods.find(([value]) => value === params.get('bar_period'))?.[0] ?? '1d'
  const source = params.get('source') ?? 'auto'
  const query = new URLSearchParams({ source, bar_period: period })
  if (dataset) query.set('dataset_id', dataset)
  if (asOf) query.set('as_of', asOf)
  return {
    symbol, dataset, asOf, source, period,
    queryOptions: {
      queryKey: ['watch', symbol, query.toString()],
      queryFn: () => get<WatchResponse>(`/watch/${encodeURIComponent(symbol)}?${query}`),
    },
  }
}
export function priceDigits(price: number) {
  const size = Math.abs(price)
  return size >= 1 ? 2 : size >= 0.1 ? 3 : 4
}
export function formatPrice(value: number | null, digits: number) {
  return value == null ? '—' : value.toFixed(digits)
}
export function formatNumber(value: number | null) {
  return value == null ? '—' : value.toLocaleString('zh-CN', { maximumFractionDigits: 2 })
}
export function eventSide(event: MarketEvent) {
  return event.side === 'BUY' ? '买入' : event.side === 'SELL' ? '卖出' : event.side
}
export const ranges = {
  '1d': [['近1月', 21], ['近3月', 63], ['近6月', 126], ['近1年', 252], ['全部', Infinity]],
  '1w': [['近1月', 4], ['近3月', 13], ['近6月', 26], ['近1年', 52], ['全部', Infinity]],
  '1m': [['近1月', 1], ['近3月', 3], ['近6月', 6], ['近1年', 12], ['全部', Infinity]],
} as const
export const periods = [['1d', '日'], ['1w', '周'], ['1m', '月']] as const
export const periodLabels = { '1d': '日线', '1w': '周线', '1m': '月线' } as const
