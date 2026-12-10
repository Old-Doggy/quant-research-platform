import { useState } from 'react'
import { ArrowRight, ChartCandlestick, Database, FlaskConical, FolderOpen, Layers3, ListTodo, Play, Waypoints } from 'lucide-react'
import { Link } from 'react-router-dom'
import type { ThreadNode, ThreadSummary } from '../../app/api'
import { useDatasets, useRecentRuns, useThreads } from '../../app/api'
import { Button } from '../../components/ui/Button'
import { Panel } from '../../components/ui/Panel'
import { EmptyState, ErrorState, Skeleton } from '../../components/ui/States'
import { formatDate, formatMetric } from '../../design/format'
import { stage, runStatus } from '../../design/labels'
import { NodeDrawer } from '../threads/ThreadComponents'
import { displayDate, runUrl, stageLabels, statusLabels, threadUrl } from '../threads/threadDisplay'
import styles from './Overview.module.css'

const quickLinks = [
  ['/data', '数据', Database], ['/factors', '因子', FlaskConical], ['/strategy', '策略', Play],
  ['/portfolio', '组合', Layers3], ['/experiments', '实验', Waypoints], ['/showcase', '作品', FolderOpen],
] as const
const filters = [
  ['all', '全部'], ['pending', '待继续'], ['complete', '已完成'], ['stale', '过期'],
] as const
type Filter = typeof filters[number][0]
const recentLimit = 6
const threadLimit = 6
const dateLabel = new Intl.DateTimeFormat('zh-CN', { dateStyle: 'medium', timeZone: 'Asia/Shanghai' })

function threadState(thread: ThreadSummary): Filter {
  if (thread.nodes.some(node => node.status === 'stale')) return 'stale'
  return thread.next_action ? 'pending' : 'complete'
}

function ThreadRow({ thread, onSelect }: { thread: ThreadSummary; onSelect: (node: ThreadNode) => void }) {
  const { dataset, next_action: next } = thread
  const href = threadUrl(thread.thread_id)
  return <article className={styles.thread}>
    <div className={styles.threadInfo}>
      <h3><Link className={styles.threadLink} to={href}>{thread.title}</Link></h3>
      <p className={styles.note}>{dataset.dataset_id ?? '数据集未记录'} · 版本 {dataset.version ?? '—'} · 截至 {formatDate(dataset.as_of)}</p>
      <p className={styles.update} title={next?.reason}>
        <time dateTime={thread.updated_at}>更新于 {displayDate(thread.updated_at)}</time>
        {next && <span>下一步 {next.label}</span>}
      </p>
    </div>
    <ol className={styles.steps} aria-label="六阶段研究线">
      {thread.nodes.map(node => {
        const label = stageLabels[node.stage]
        const name = `${label} ${statusLabels[node.status] ?? '状态未记录'}`
        return <li key={node.stage}>
          <button type="button" aria-label={name} title={name} data-status={node.status}
            onClick={() => onSelect(node)}>{label}</button>
        </li>
      })}
    </ol>
    <Link className={styles.continue} to={href}>继续<ArrowRight size={14} aria-hidden="true" /></Link>
  </article>
}

export function Overview() {
  const threads = useThreads()
  const datasets = useDatasets()
  const runs = useRecentRuns(recentLimit)
  const [today] = useState(() => dateLabel.format(new Date()))
  const [filter, setFilter] = useState<Filter>('all')
  const [expanded, setExpanded] = useState(false)
  const [selected, setSelected] = useState<{ node: ThreadNode; thread: ThreadSummary } | null>(null)
  const items = threads.data?.items ?? []
  const visible = filter === 'all' ? items : items.filter(thread => threadState(thread) === filter)
  const catalog = datasets.data?.items ?? []
  const local = catalog.find(item => item.scope === 'catalog')
  const registered = catalog.filter(item => item.source === 'registry').length
  const cutoffs = [...catalog.map(item => item.as_of), ...items.map(thread => thread.dataset.as_of)]
  const latestCutoff = cutoffs.map(value => formatDate(value)).filter(value => value !== '—').sort().at(-1)
  const recent = runs.data?.items ?? []
  const current = recent[0]
  const pending = items.filter(thread => threadState(thread) !== 'complete').length
  const dataStatus = datasets.isError ? '数据目录读取失败' : datasets.isLoading ? '加载中…'
    : local?.symbols != null ? `${formatMetric(local.symbols, 'int')} 个本地标的`
      : registered ? `${registered} 个已登记版本` : current ? '演示数据 · 未登记' : '暂无数据'

  return <div className={styles.workspace}>
    <header className={styles.header}>
      <div>
        <h1 aria-label="总控台">研究总览</h1>
        <p className={styles.note}>今日 {today}{latestCutoff && ` · 归档数据截至 ${latestCutoff}`}</p>
      </div>
      <Link className={styles.watch} to="/watch"><ChartCandlestick size={16} aria-hidden="true" />查看看盘</Link>
    </header>
    <section aria-label="概览状态" className={styles.summaries}>
      <Panel className={styles.summary}>
        <h2><Database size={15} aria-hidden="true" />数据就绪</h2>
        <p className={styles.value}>{dataStatus}</p>
        {local && registered > 0 && <p className={styles.note}>{registered} 个已登记版本</p>}
      </Panel>
      <Panel className={styles.summary}>
        <h2><Play size={15} aria-hidden="true" />最近运行</h2>
        <p className={styles.value}>{current
          ? <Link to={runUrl(current.run_id)}>{stage[current.kind as keyof typeof stage] ?? '研究'} · {runStatus[current.status as keyof typeof runStatus] ?? '状态未记录'}</Link>
          : runs.isError ? '运行读取失败' : runs.isLoading ? '加载中…' : '暂无运行'}</p>
        {current && <p className={styles.note}>{displayDate(current.created_at)}{current.duration_ms != null && ` · ${formatMetric(current.duration_ms, 'int')} ms`}</p>}
      </Panel>
      <Panel className={styles.summary}>
        <h2><ListTodo size={15} aria-hidden="true" />待办</h2>
        <p className={styles.value}>{threads.data ? `${pending} 条研究线` : '—'}</p>
        <p className={styles.note}>待继续和已过期</p>
      </Panel>
    </section>
    <div className={styles.layout}>
      <Panel aria-label="研究线" className={styles.research}>
        <div className={styles.researchHeader}>
          <h2>研究线</h2>
          <div className={styles.filters} role="group" aria-label="筛选研究线">
            {filters.map(([id, label]) => <Button key={id} variant="ghost" aria-pressed={filter === id} onClick={() => {
              setFilter(id)
              setExpanded(false)
            }}>{label}</Button>)}
          </div>
        </div>
        {threads.isLoading ? <div className={styles.state}><Skeleton label="正在加载研究线" /></div>
          : threads.isError ? <ErrorState title="研究线加载失败" onRetry={() => void threads.refetch()} />
            : !visible.length ? <EmptyState title={items.length ? '该状态下没有研究线' : '还没有研究线'}
              description={items.length ? undefined : '查看行情与数据集，了解可用的研究数据。'}
              actions={items.length ? undefined : <Link className={styles.continue} to="/data">查看数据</Link>} />
              : <div className={styles.threadList} data-expanded={expanded}>
                {(expanded ? visible : visible.slice(0, threadLimit)).map(thread =>
                  <ThreadRow key={thread.thread_id} thread={thread} onSelect={node => setSelected({ node, thread })} />)}
              </div>}
        {visible.length > 3 && <div className={styles.more} data-mobile-only={visible.length <= threadLimit}>
          <Button variant="ghost" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>
            {expanded ? '收起' : `查看全部 ${visible.length} 条`}
          </Button>
        </div>}
      </Panel>
      <aside className={styles.rail}>
        <Panel aria-label="最近运行列表">
          <h2>最近运行</h2>
          {runs.isLoading ? <Skeleton label="正在加载最近运行" />
            : runs.isError ? <ErrorState title="最近运行加载失败" onRetry={() => void runs.refetch()} />
              : !recent.length ? <p className={styles.note}>暂无归档运行</p>
                : <ul className={styles.recent}>{recent.map(run => <li key={run.run_id}>
                  <Link to={runUrl(run.run_id)}>
                    <strong>{run.title}</strong>
                    <span>{stage[run.kind as keyof typeof stage] ?? '研究'} · {runStatus[run.status as keyof typeof runStatus] ?? '状态未记录'} · {displayDate(run.created_at)}</span>
                  </Link>
                </li>)}</ul>}
        </Panel>
        <Panel>
          <h2>快捷入口</h2>
          <div className={styles.quick}>
            {quickLinks.map(([href, label, Icon]) => <Link key={href} to={href}><Icon size={15} aria-hidden="true" />{label}</Link>)}
          </div>
        </Panel>
      </aside>
    </div>
    <NodeDrawer selected={selected} onClose={() => setSelected(null)} />
  </div>
}
