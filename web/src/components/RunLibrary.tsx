import { useState } from 'react'
import { ArrowRight } from 'lucide-react'
import type { ColumnDef } from '@tanstack/react-table'
import { Link } from 'react-router-dom'
import type { Run } from '../app/api'
import { formatDate, formatMetric } from '../design/format'
import { runStatus } from '../design/labels'
import { Button } from './ui/Button'
import { DataTable } from './ui/DataTable'
import { Kpi } from './ui/Kpi'
import { PageHeader } from './ui/PageHeader'
import { Panel } from './ui/Panel'
import { SearchInput } from './ui/SearchInput'
import { EmptyState, ErrorState, Skeleton } from './ui/States'
import { StatusBadge } from './ui/StatusBadge'
import type { StatusTone } from './ui/StatusBadge'
import styles from './RunLibrary.module.css'

type Kind = 'strategy' | 'factor' | 'portfolio'
type Props = {
  kind: Kind
  runs: Run[] | undefined
  includeMetrics?: boolean
  title: string
  description: string
  loading: boolean
  failed: boolean
  onRetry: () => void
}

const statusTones: Record<string, StatusTone> = {
  succeeded: 'ok', failed: 'error', running: 'info', queued: 'info', stale: 'warn',
}
const metricColumns = [
  { key: 'total_return', label: '收益', format: 'percent' },
  { key: 'max_drawdown', label: '回撤', format: 'percent' },
  { key: 'sharpe', label: '夏普', format: 'ratio' },
] as const
const day = 24 * 60 * 60 * 1000
const textField = (value: unknown) => typeof value === 'string' && value ? value : null
const datasetId = (run: Run) => textField(run.context.dataset_id)
const statusLabel = (status: string) => runStatus[status as keyof typeof runStatus] ?? '状态未记录'
const hrefFor = (run: Run) => `/runs/${encodeURIComponent(run.run_id)}`
const metric = (run: Run, key: string) => {
  const value = run.comparison_metrics?.[key]
  return typeof value === 'number' && Number.isFinite(value) ? value : undefined
}

function median(runs: Run[], key: string) {
  const values = runs.flatMap(run => metric(run, key) ?? []).sort((a, b) => a - b)
  const middle = Math.floor(values.length / 2)
  if (!values.length) return null
  return values.length % 2 ? values[middle] : (values[middle - 1] + values[middle]) / 2
}

export function RunLibrary({ kind, runs, includeMetrics = false, title, description, loading, failed, onRetry }: Props) {
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState('')
  const [dataset, setDataset] = useState('')
  const [range, setRange] = useState<{ period: string; since: number | null }>({ period: '', since: null })
  const [selection, setSelection] = useState<string[]>([])
  const ordered = [...(runs ?? [])].sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at))
  const counts = new Map<string, number>()
  for (const run of ordered) counts.set(run.status, (counts.get(run.status) ?? 0) + 1)
  const datasets = [...new Set(ordered.map(datasetId).filter(id => id !== null))].sort()
  const query = search.trim().toLocaleLowerCase()
  const { period, since } = range
  const filtered = ordered.filter(run =>
    (!query || run.title.toLocaleLowerCase().includes(query) || run.run_id.toLocaleLowerCase().includes(query)) &&
    (!status || run.status === status) &&
    (!dataset || datasetId(run) === dataset) &&
    (since === null || Date.parse(run.created_at) >= since),
  )
  const selected = selection.filter(id => ordered.some(run => run.run_id === id))
  const compareHref = `/experiments?runs=${selected.map(encodeURIComponent).join(',')}&kind=${kind}`
  const columns: ColumnDef<Run>[] = [
    {
      id: 'compare', header: '对比', cell: ({ row: { original } }) => {
        const isSelected = selected.includes(original.run_id)
        return <label className={styles.check}>
          <input type="checkbox" aria-label={`对比 ${original.run_id}`} checked={isSelected}
            disabled={!isSelected && selected.length >= 4} onChange={() => setSelection(isSelected
              ? selected.filter(id => id !== original.run_id) : [...selected, original.run_id])} />
        </label>
      },
    },
    {
      accessorKey: 'title', header: '运行', cell: ({ row: { original } }) =>
        <Link className={styles.run} to={hrefFor(original)}>
          <strong>{original.title}</strong>
          <span className={styles.id}>{original.run_id}</span>
          <span className="sr-only">截至 {formatDate(textField(original.context.as_of))}</span>
        </Link>,
    },
    {
      id: 'dataset', accessorFn: run => datasetId(run) ?? '', header: '数据集', cell: ({ row: { original } }) =>
        <div className={styles.dataset}>
          <strong>{datasetId(original) ?? '—'}</strong>
          <span>版本 {textField(original.context.version) ?? '—'} · 截至 {formatDate(textField(original.context.as_of))}</span>
        </div>,
    },
    {
      id: 'created', accessorFn: run => Date.parse(run.created_at), header: '运行日期',
      cell: ({ row: { original } }) => <time dateTime={original.created_at}>{formatDate(original.created_at)}</time>,
    },
    ...(includeMetrics ? metricColumns.map(({ key, label, format }): ColumnDef<Run> => ({
      id: key, header: label, accessorFn: run => metric(run, key), sortUndefined: 'last',
      cell: ({ getValue }) => formatMetric(getValue<number | undefined>(), format),
    })) : []),
    {
      id: 'status', header: '状态', cell: ({ row: { original } }) =>
        <StatusBadge tone={statusTones[original.status]}>{statusLabel(original.status)}</StatusBadge>,
    },
    {
      id: 'open', header: '结果', cell: ({ row: { original } }) =>
        <Link className={styles.open} to={hrefFor(original)} aria-describedby={`run-id-${original.run_id}`}>
          进入<ArrowRight size={14} aria-hidden="true" />
          <span className="sr-only" id={`run-id-${original.run_id}`}>{original.title}</span>
        </Link>,
    },
  ]

  return <div className={styles.library}>
    <PageHeader title={title} description={description} />
    {loading ? <Panel><Skeleton label={`正在加载${title}运行`} /></Panel>
      : failed ? <Panel><ErrorState title={`${title}运行加载失败`} onRetry={onRetry} /></Panel>
        : <>
          <Panel aria-label="运行摘要" className={styles.summary}>
            <Kpi label="运行数" value={formatMetric(ordered.length, 'int')} level="secondary" />
            <Kpi label="最近运行" value={formatDate(ordered[0]?.created_at)} level="secondary" />
            <dl className={styles.distribution}>
              <dt>状态分布</dt>
              <dd>{counts.size ? [...counts].map(([key, count]) =>
                <StatusBadge key={key} tone={statusTones[key]}>{statusLabel(key)} {count}</StatusBadge>) : '—'}</dd>
            </dl>
            {includeMetrics && metricColumns.map(({ key, label, format }) => {
              const value = median(ordered, key)
              return <Kpi key={key} label={`${label}中位数`} value={formatMetric(value, format)}
                scope={value === null ? '归档未提供' : undefined} level="secondary" />
            })}
          </Panel>
          <Panel aria-label={`${title}运行库`} className={styles.panel}>
            {ordered.length === 0 ? <EmptyState title={`暂无${title}运行`}
              description="已归档的研究结果会出现在这里。"
              actions={<Link className={styles.open} to="/overview">返回研究总览<ArrowRight size={14} aria-hidden="true" /></Link>} />
              : <>
                <div className={styles.filters} role="group" aria-label="筛选运行">
                  <div className={styles.search}><SearchInput value={search} onChange={setSearch}
                    label="搜索标题或运行编号" placeholder="搜索标题或运行编号" /></div>
                  <select aria-label="状态" value={status} onChange={event => setStatus(event.target.value)}>
                    <option value="">全部状态</option>
                    {[...counts.keys()].map(key => <option key={key} value={key}>{statusLabel(key)}</option>)}
                  </select>
                  <select aria-label="数据集" value={dataset} onChange={event => setDataset(event.target.value)}>
                    <option value="">全部数据集</option>
                    {datasets.map(id => <option key={id} value={id}>{id}</option>)}
                  </select>
                  <select aria-label="时间范围" value={period} onChange={event => {
                    const next = event.target.value
                    setRange({ period: next, since: next ? Date.now() - Number(next) * day : null })
                  }}>
                    <option value="">全部时间</option>
                    <option value="7">最近 7 天</option>
                    <option value="30">最近 30 天</option>
                    <option value="90">最近 90 天</option>
                  </select>
                </div>
                <div className={styles.selection}>
                  <span aria-live="polite">{filtered.length} 条运行 · 已选 {selected.length} / 4</span>
                  <div className={styles.actions}>
                    {selected.length > 0 && <Button variant="ghost" onClick={() => setSelection([])}>清除选择</Button>}
                    {selected.length >= 2 ? <Link className={styles.compare} to={compareHref}>加入对比</Link>
                      : <Button variant="primary" disabled title="选择 2–4 条运行后可对比">加入对比</Button>}
                  </div>
                </div>
                {!filtered.length ? <EmptyState title="没有符合条件的运行" description="可调整搜索词或筛选条件。" />
                  : <div className={styles.table}>
                    <DataTable rows={filtered} columns={columns} label={`${title}运行列表`}
                      numericColumns={includeMetrics ? metricColumns.map(({ key }) => key) : []} />
                  </div>}
              </>}
          </Panel>
        </>}
  </div>
}
