import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { DailyCoverage } from '../../app/api'
import { Drawer } from '../run/Drawer'
import { Button } from '../../components/ui/Button'
import styles from './Data.module.css'
import { eligibleText, formatCoverage } from './coverage'

const endpoint = '/api/market/update'
const sources = { auto: '自动', tushare: 'Tushare', akshare: 'AkShare', baostock: 'BaoStock' }
const scopes = { tracking: '跟踪池（CSI300 300 + 自选）', all: '全市场', csi300: '沪深 300', watchlist: '自选', existing: '本地已有' }
const modes = { incremental: '增量', backfill: '全量', repair: '修复' }
const stateText: Record<string, string> = {
  queued: '等待中', running: '更新中', succeeded: '已完成', partial: '部分完成',
  failed: '更新失败', cancelled: '已取消', interrupted: '已中断',
}
type Job = {
  job_id: string; state: string; provider: keyof typeof sources | null
  done: number; total: number | null; current_symbol: string | null; current_date: string | null
  dates_done: number | null; dates_total: number | null; eta_seconds: number | null
  updated_symbols: number; finished_at: string | null; error_count: number; skipped: number; failed: number
  errors: {item: string; message: string}[]
}
type Status = {
  latest: Job | null; last_success: Job | null; daily_coverage: DailyCoverage; busy: boolean
  schema_excluded?: { adjustment: string; symbol: string; reason: string }[]
  schedule?: { registered: boolean; at: string; state: string; task_name: string; last_exit_code?: number | null; last_scope?: string } | null
  providers: Record<keyof typeof sources, { available: boolean; reason: string | null }>
}
const active = (job: Job | null | undefined) => job?.state === 'running' || job?.state === 'queued'

async function request<T>(path: string, post?: object): Promise<T> {
  const response = await fetch(endpoint + path, post === undefined ? undefined : {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(post),
  })
  const body = await response.json()
  if (!response.ok) throw new Error(body.error?.message ?? '行情更新请求失败')
  return body as T
}

export function MarketUpdate({ onOpen }: { onOpen: () => void }) {
  const [open, setOpen] = useState(false)
  const [tracked, setTracked] = useState<Job | null>(null)
  const [source, setSource] = useState<keyof typeof sources>('auto')
  const [scope, setScope] = useState('tracking')
  const [workers, setWorkers] = useState(1)
  const [mode, setMode] = useState('incremental')
  const [start, setStart] = useState('')
  const [end, setEnd] = useState('')
  const [symbol, setSymbol] = useState('')
  const cache = useQueryClient()
  const status = useQuery({
    queryKey: ['market-update-status'], enabled: open, retry: false,
    queryFn: () => request<Status>('/status'),
    refetchInterval: query => open && query.state.data?.busy ? 1200 : false,
  })
  const job = tracked ?? status.data?.latest ?? status.data?.last_success
  const detail = useQuery({
    queryKey: ['market-update-job', job?.job_id], enabled: open && Boolean(job?.job_id) && active(job),
    queryFn: () => request<Job>(`/${job?.job_id}`),
    refetchInterval: query => query.state.data && !active(query.state.data) ? false : 1000,
  })
  const current = active(job) ? detail.data ?? job : job
  const key = open && current && !active(current) ? `${current.job_id}/${current.finished_at}` : null
  useEffect(() => {
    if (!key) return
    void cache.invalidateQueries({ queryKey: ['datasets'] })
    void cache.invalidateQueries({ queryKey: ['dataset-detail'] })
    void cache.invalidateQueries({ queryKey: ['local-symbols'] })
    void cache.invalidateQueries({ queryKey: ['market-update-status'] })
  }, [cache, key])
  const launch = useMutation({
    mutationFn: () => request<Job>('', { source, universe: scope, mode, workers, start: start || null,
      end: end || null, symbol: mode === 'repair' ? symbol.trim() || null : null }),
    onSuccess: item => {
      cache.setQueryData(['market-update-job', item.job_id], item)
      setTracked(item)
      cache.setQueryData<Status>(['market-update-status'], previous => previous &&
        ({ ...previous, latest: item, busy: true }))
      void cache.invalidateQueries({ queryKey: ['market-update-status'] })
    },
  })
  const cancel = useMutation({
    mutationFn: () => request(`/${current?.job_id}/cancel`, {}),
  })
  const busy = status.data?.busy || active(current) || launch.isPending
  const progress = current?.total ?? 0
  const coverage = status.data?.daily_coverage
  const recent = status.data?.last_success
  return <>
    <Button variant="primary" onClick={() => { onOpen(); setOpen(true) }}>更新行情</Button>
    <Drawer title={open ? '更新行情' : null} description="刷新本地 A 股日线，已完成项会保留。"
      onClose={() => { setOpen(false); setTracked(null) }}>
      {status.isPending && <p role="status">正在读取更新状态…</p>}
      {status.error && <p role="alert">{status.error.message}</p>}
      {status.data && <>
        <dl className={styles.updateFacts}>
          <div><dt>本地覆盖</dt><dd>{coverage?.total_symbols.toLocaleString('zh-CN') ?? '—'} 标的</dd></div>
          <div><dt>最新</dt><dd>{coverage?.latest_date ?? '暂无'}</dd></div>
          <div><dt title="达到覆盖目标的本地标的">当前</dt>
            <dd>{coverage ? formatCoverage(coverage.current_count ?? coverage.latest_count, coverage.total_symbols,
              coverage.total_symbols ? (coverage.current_count ?? coverage.latest_count) / coverage.total_symbols : 0) : '—'}</dd>
          </div>
          {(coverage?.status ?? coverage?.freshness) === 'partial' && coverage && <div><dt>覆盖状态</dt>
            <dd><span className={styles.tag} data-freshness="partial">局部更新</span>
              {coverage.majority_date && coverage.majority_date !== coverage.latest_date &&
                ` · ${coverage.majority_count * 2 > coverage.total_symbols ? '多数' : '最多'} ${coverage.majority_date}`}
            </dd>
          </div>}
          <div><dt>最近成功</dt><dd>{recent?.provider
            ? `${sources[recent.provider]}（${recent.done}/${recent.total ?? '—'} 标的）` : '暂无'}
            {recent?.finished_at && <small className={styles.updateTime}>
              {new Date(recent.finished_at).toLocaleString('zh-CN')}
            </small>}
          </dd></div>
        </dl>
        {coverage && <p className={styles.updateTime}>{coverage.target && coverage.target !== coverage.latest_date && `覆盖目标 ${coverage.target} · `}{eligibleText(coverage)}</p>}
        <section className={styles.updateProgress} aria-label="每日调度">
          <h3>每日调度</h3>
          {status.data.schedule?.registered ? <p>已注册 · 每日 {status.data.schedule.at} · {status.data.schedule.task_name}</p> :
            <p>未注册 · 可在 Windows 任务计划程序配置每日 18:00。</p>}
          <p>增量窗口 14 天 · 日志保留 30 天</p>
          {status.data.schedule?.last_exit_code != null && <p>最近执行退出码 {status.data.schedule.last_exit_code}{status.data.schedule.last_scope && ` · ${status.data.schedule.last_scope === 'all' ? '全市场' : status.data.schedule.last_scope}`}</p>}
        </section>
        {Boolean(status.data.schema_excluded?.length) && <details>
          <summary>Schema 迁移未完成 · {status.data.schema_excluded?.length} 份文件</summary>
          <ul>{status.data.schema_excluded?.map(item => <li key={`${item.adjustment}/${item.symbol}`}>
            {item.symbol} · {item.adjustment} · {item.reason}
          </li>)}</ul>
        </details>}
        {current && <section className={styles.updateProgress} aria-label="行情更新进度">
          <h3>{stateText[current.state] ?? current.state}{current.provider && ` · ${sources[current.provider]}`}</h3>
          <progress aria-label="标的更新进度" max={progress || 1} value={progress ? current.done : undefined} />
          <p>已完成 {current.done.toLocaleString('zh-CN')} / {current.total?.toLocaleString('zh-CN') ?? '—'} 标的
            {progress > 0 && `（${Math.floor(current.done / progress * 100)}%）`}
            {` · 跳过 ${(current.skipped ?? 0).toLocaleString('zh-CN')}（无 raw） · 失败 ${current.failed ?? 0} · 错误 ${current.error_count}`}</p>
          {current.current_symbol && <p>当前标的 {current.current_symbol}</p>}
          {current.current_date && <p>当前交易日 {current.current_date} · {current.dates_done ?? 0} / {current.dates_total ?? '—'}</p>}
          {current.eta_seconds != null && current.eta_seconds > 0 && <p>预计剩余约 {Math.ceil(current.eta_seconds / 60)} 分钟</p>}
          {current.errors.length > 0 && <ul>{current.errors.map((item, index) =>
            <li key={index}>{item.item} · {item.message}</li>)}</ul>}
        </section>}
        <form onSubmit={event => { event.preventDefault(); cancel.reset(); launch.mutate() }}>
          <fieldset className={styles.updateForm} disabled={busy}>
            <label>数据源<select value={source} onChange={event => setSource(event.target.value as typeof source)}>
              {Object.entries(sources).map(([value, label]) => {
                const entry = status.data.providers[value as keyof typeof sources]
                return <option key={value} value={value} disabled={!entry.available}>{label}{entry.reason && ` · ${entry.reason}`}</option>
              })}
            </select></label>
            <label className={styles.updateScope}>范围<select value={scope} onChange={event => setScope(event.target.value)}>
              {Object.entries(scopes).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select></label>
            <label>模式<select value={mode} onChange={event => setMode(event.target.value)}>
              {Object.entries(modes).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select></label>
            <label>开始日期<input type="date" value={start} required={mode === 'repair'} onChange={event => setStart(event.target.value)} /></label>
            <label>结束日期<input type="date" value={end} min={start || undefined} required={mode === 'repair'} onChange={event => setEnd(event.target.value)} /></label>
            {mode === 'repair' && <label>修复标的（可选）<input value={symbol} placeholder="000001.SZ" onChange={event => setSymbol(event.target.value)} /></label>}
            <details className={styles.updateAdvanced}>
              <summary>高级选项</summary>
              <label>发布并发数<select value={workers} onChange={event => setWorkers(Number(event.target.value))}>
                {[1, 2, 4, 8].map(value => <option key={value} value={value}>{value}</option>)}
              </select></label>
              <small>本机全市场基准推荐 1 worker。并发仅用于 Tushare 批量发布，可能因 GIL 或 I/O 争用变慢。</small>
            </details>
          </fieldset>
          {scope === 'all' && <p>全市场更新在后台运行，可先使用已有数据。逐标的来源的全市场首轮预计耗时为小时–天级。日更建议 Tushare，中断可用相同参数续跑。</p>}
          <Button variant="primary" type="submit" disabled={busy || !status.data.providers[source].available}>开始更新</Button>
          {active(current) && <Button variant="danger" disabled={cancel.isPending || cancel.isSuccess}
            onClick={() => cancel.mutate()}>取消更新</Button>}
          {cancel.isSuccess && active(current) && <p role="status">已请求取消，等待当前操作完成。</p>}
        </form>
      </>}
      {(launch.error || cancel.error || detail.error) && <p role="alert">{(launch.error ?? cancel.error ?? detail.error)?.message}</p>}
    </Drawer>
  </>
}
