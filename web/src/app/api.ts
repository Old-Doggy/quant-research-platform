import { useQuery } from '@tanstack/react-query'

export class ApiError extends Error {
  readonly detail?: string

  constructor(status: number, detail?: string) {
    super(`请求失败 (${status})`)
    this.detail = detail
  }
}

export async function get<T>(path: string): Promise<T> {
  const response = await fetch(`/api${path}`)
  if (!response.ok) {
    const body: { error?: { message?: unknown } } | null = await response.json().catch(() => null)
    const detail = body?.error?.message
    throw new ApiError(response.status, typeof detail === 'string' ? detail : undefined)
  }
  return response.json() as Promise<T>
}
export function useRuns(kind: 'strategy' | 'factor' | 'portfolio' = 'strategy', includeMetrics = false) {
  return useQuery({queryKey: ['runs', kind, includeMetrics], queryFn: () =>
    get<{items: Run[]}>(`/runs?kind=${kind}${includeMetrics ? '&include_metrics=true' : ''}`)})
}
export function useRunView(id: string) { return useQuery({queryKey:['view', id], enabled: Boolean(id), staleTime: Infinity, queryFn:()=>get<View>(`/runs/${encodeURIComponent(id)}/view`)}) }
export function useSeries(id: string, name: string) { return useQuery({queryKey:['series',id,name], queryFn:()=>get<{points: unknown[], downsample: boolean}>(`/runs/${encodeURIComponent(id)}/series/${name}`)}) }
export function useTable(id: string, name: string, cursor?: string, index?: number) {
  const params = cursor ? `?cursor=${encodeURIComponent(cursor)}` : index == null ? '' : `?index=${index}`
  return useQuery({queryKey:['table',id,name,cursor,index], queryFn:()=>get<Table>(`/runs/${encodeURIComponent(id)}/tables/${name}${params}`)})
}
export function useICSection(id: string, date: string | null) {
  return useQuery({queryKey:['ic-section', id, date], enabled: Boolean(date),
    queryFn: () => get<Table>(`/runs/${encodeURIComponent(id)}/tables/ic?date=${encodeURIComponent(date ?? '')}&limit=50`)})
}
export type Run = {run_id:string;kind:string;title:string;status:string;created_at:string;duration_ms:number|null;context:Record<string,unknown>;comparison_metrics?:Record<string,number|null>}
export type Table = {columns:{key:string;label:string}[];rows:Record<string,unknown>[];next_cursor?:string|null;page_size?:number;offset?:number}
export type Metric = {key:string;label:string;value:number|null;format:string;scope:string;n:number;guard:{reason:string}|null;compare:{label:string;value:number|null;format:string;guard:{reason:string}|null}|null}
export type Figure = {data: unknown[];layout: Record<string,unknown>}
export type Headline = {key:string;label:string;value:number|null;format:string}
export type ThreadNode = {stage:string;status:string;run_id:string|null;updated_at:string|null;headline:Headline[];blockers:{code:string;text:string}[]}
export type ThreadSummary = {
  thread_id:string;title:string;updated_at:string;nodes:ThreadNode[]
  dataset:{dataset_id:string|null;version:string|null;as_of:string|null;quality:string|null}
  scope:{symbols:string[];bar_period:string|null}
  next_action:{stage:string;label:string;reason:string;href:string}|null
}
export type ThreadDetail = ThreadSummary & {
  edges:{from:string;to:string;kind:string}[]
  runs:(Pick<Run,'run_id'|'kind'|'status'|'title'|'created_at'> & {headline:Headline[]})[]
}
export type CountRange = { min: number; max: number }
export type DailyCoverage = {
  latest_date: string | null
  latest_count: number
  total_symbols: number
  stale_date: string | null
  stale_count: number
  older_count: number
  majority_date: string | null
  majority_count: number
  unknown_count: number
  coverage_ratio: number
  freshness: 'full' | 'partial' | 'unknown' | 'empty'
  current_count?: number
  target?: string | null
  stale?: number
  no_raw_count?: number | null
  excluded_count?: number | null
  local_excluded_count?: number | null
  eligible_count?: number | null
  eligible_current_count?: number | null
  reasons?: Record<string, number>
  classification_target?: string | null
  universe_count?: number
  unclassified_count?: number
  status?: 'full' | 'partial' | 'unknown' | 'empty'
}
export type Dataset = {scope?:'mixed'|'archive'|'registry'|'catalog'|'manifest_only';data_available?:boolean;display_name?:string;active?:boolean;rows_range?:CountRange;symbols_range?:CountRange;id:string;version:string|null;as_of:string|null;quality:string;rows:number|null;symbols:number|null;source:'registry'|'derived_from_runs'|'local_data';run_count:number}
export function useThreads() {
  return useQuery({queryKey:['threads'],queryFn:()=>get<{items:ThreadSummary[]}>('/threads')})
}
export function useThread(id:string) {
  return useQuery({queryKey:['thread',id],enabled:Boolean(id),queryFn:()=>get<ThreadDetail>(`/threads/${encodeURIComponent(id)}`)})
}
export function useDatasets() {
  return useQuery({queryKey:['datasets'],queryFn:()=>get<{items:Dataset[]}>('/datasets')})
}
export function useLocalSymbols(endpoint: '/watch/symbols' | '/datasets/local-daily/symbols', query: string) {
  const q = query.trim()
  return useQuery({
    queryKey: ['local-symbols', endpoint, q],
    enabled: q.length >= 2,
    staleTime: 30_000,
    queryFn: () => get<{items: string[]}>(`${endpoint}?${new URLSearchParams({q, limit: '20'})}`),
  })
}
export function useRecentRuns(limit:number) {
  return useQuery({queryKey:['recent-runs',limit],queryFn:()=>get<{items:Run[]}>(`/runs?limit=${limit}`)})
}
type Comparison = {
  runs:Pick<Run,'run_id'|'title'|'kind'|'created_at'>[]
  comparability:{ranking_allowed:boolean;differences:{field:string;reason:string}[]}
  metrics:{key:string;label:string;format:string;values:(number|null)[]}[]
  params_diff:{key:string;values:unknown[]}[]
  curves:{run_id:string;downsample:boolean}[]
  figure:Figure
}
export function useComparison(ids:string[], kind: 'strategy' | 'factor' | 'portfolio' = 'strategy') {
  return useQuery({queryKey:['comparison',kind,ids],enabled:ids.length >= 2 && ids.length <= 4,
    queryFn:()=>get<Comparison>(`/experiments/compare?${new URLSearchParams({ runs: ids.join(','), kind })}`)})
}
export type Reconciliation = {initial_cash:number|null;cash:number|null;market_value:number|null;nav:number|null;delta:number|null;status:string;attribution_delta:number|null;attribution_status:string}
export type Drawdown = {start:string;trough:string;end:string;depth:number;days:number;recovered:boolean;recovery:number|null}
export type View = {side?:{drawdowns:Drawdown[]}|null;run:Run;title:string;context:Record<string,unknown>;verdict:Metric[];judgement:string;badges:{kind:string;level:string;text:string;run_id?:string}[];primary_chart:{figure:Figure};evidence:{id:string;title:string;conclusion:string;scope?:string;status?:string;report?:boolean;figure:Figure}[];reconciliation?:Reconciliation;tables:Record<string,Table>;limitations:string[];provenance:Record<string,unknown>}
