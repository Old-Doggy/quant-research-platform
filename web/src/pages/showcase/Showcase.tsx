import { lazy, Suspense, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, useParams } from 'react-router-dom'
import { get } from '../../app/api'
import type { Figure } from '../../app/api'
import { Button } from '../../components/ui/Button'
import { PageHeader } from '../../components/ui/PageHeader'
import { Panel } from '../../components/ui/Panel'
import { EmptyState, ErrorState, Skeleton } from '../../components/ui/States'
import { StatusBadge } from '../../components/ui/StatusBadge'
import { formatMetric } from '../../design/formatMetric'
import styles from './Showcase.module.css'

type Summary = {
  project_id: string
  title: string
  question: string
  status: string
  status_label: string
  evidence_count: number
  summary_available: boolean
  evidence_series: boolean
  disclosure: 'public_redacted'
}
type Evidence = {
  id: string
  label: string
  status: string
  status_label: string
  period: string
  cost_assumption: string
  metrics: { key: string; label: string; display: string }[]
  limitations: string[]
}
type Detail = Summary & {
  claims: { text: string; evidence_ids: string[] }[]
  evidence: Evidence[]
  method: { data: string; steps: string[]; engine: string | null }
  limitations: string[]
  charts: { id: string; title: string; note: string; figure: Figure }[]
  artifacts: { label: string; available: boolean; filename: string; size: number; download_url: string }[]
}
const Chart = lazy(() => import('../run/ResultContent').then(module => ({default: module.Chart})))
const projectUrl = (id: string) => `/showcase/${encodeURIComponent(id)}`

const statusTone = (status: string) => status === 'validated' ? 'ok' :
  status === 'review_required' || status === 'validated_with_limitations' ? 'warn' : 'muted'

function publicText(text: string) {
  return text.replace(/\blatest\s*本地回测/gi, '最新本地回测')
    .replace(/(年化\s*)(-?\d+\.\d{4,})(?![\d.%])/g, (_, label: string, ratio: string) =>
      label + formatMetric(Number(ratio), 'percent'))
}

function ProjectDetail({ project }: { project: Detail }) {
  const [share, setShare] = useState<'idle' | 'copied' | 'manual'>('idle')
  const path = projectUrl(project.project_id)
  const href = window.location.origin + path

  async function copyLink() {
    try {
      await navigator.clipboard.writeText(href)
      setShare('copied')
    } catch {
      setShare('manual')
    }
  }
  return <article className={styles.detail} aria-label="作品详情">
    <Panel className={styles.intro}>
      <header className={styles.sectionHeading}>
        <h2>{project.title}</h2>
        <StatusBadge tone="info">公开摘要</StatusBadge>
      </header>
      <p className={styles.question}>{project.question}</p>
      <section aria-label="研究结论" className={styles.claim}>
        <h3>结论</h3>
        {project.claims.map(claim => <p key={claim.text}>{publicText(claim.text)}</p>)}
      </section>
      <div className={styles.share}>
        <Link to={path}>只读链接</Link>
        <Button onClick={copyLink}>复制链接</Button>
        {share === 'copied' && <span role="status">链接已复制</span>}
        {share === 'manual' && <input aria-label="作品链接" readOnly value={href}
          onFocus={event => event.currentTarget.select()} />}
      </div>
    </Panel>
    <Panel aria-label="公开证据">
      <h2>证据</h2>
      {project.evidence.length ? <div className={styles.evidence}>
        {project.evidence.map(item => <article className={styles.evidenceCard} key={item.id} aria-label={item.label}>
          <div className={styles.sectionHeading}><h3>{publicText(item.label)}</h3>
            <StatusBadge tone={statusTone(item.status)}>{item.status_label}</StatusBadge>
          </div>
          <dl className={styles.facts}>
            <div><dt>期间</dt><dd>{item.period || '未披露'}</dd></div>
            <div><dt>成本</dt><dd>{item.cost_assumption ? publicText(item.cost_assumption) : '未披露'}</dd></div>
          </dl>
          {item.metrics.length > 0 && <dl className={styles.metrics} aria-label="公开指标">
            {item.metrics.map(metric => <div key={metric.key}><dt>{metric.label}</dt><dd>{metric.display}</dd></div>)}
          </dl>}
          {item.limitations.map(limit => <p className={styles.note} key={limit}>{publicText(limit)}</p>)}
        </article>)}
      </div> : <p className={styles.note}>此副本没有经过审查的公开证据。</p>}
      <section className={styles.figures} aria-label="证据图">
        <h3>证据图</h3>
        {project.charts.length ? project.charts.map(item => <div key={item.id} className={styles.chart}>
          <h4>{item.title}</h4><p className={styles.note}>{item.note}</p>
          <Suspense fallback={<div style={{minHeight: 250}}><Skeleton shape="chart" label="正在加载证据图" /></div>}>
            <Chart figure={item.figure} height={230} fitContainer />
          </Suspense>
        </div>) : <p className={styles.note}>公开摘要未提供图形。</p>}
      </section>
    </Panel>
    <Panel aria-label="研究方法">
      <h2>方法</h2>
      <p className={styles.question}>{publicText(project.method.data)}</p>
      <ol className={styles.items}>{project.method.steps.map(step => <li key={step}>{publicText(step)}</li>)}</ol>
      <p className={styles.note}>引擎 {project.method.engine ?? '未披露'}</p>
    </Panel>
    <Panel className={styles.limits} aria-label="研究限制">
      <h2>限制</h2>
      <ul className={styles.items}>{project.limitations.map(limit => <li key={limit}>{publicText(limit)}</li>)}</ul>
    </Panel>
    <Panel aria-label="公开产物">
      <h2>产物</h2>
      {project.artifacts.length ? <ul className={styles.items}>{project.artifacts.map(item =>
        <li key={item.filename}>
          <a className={styles.download} href={item.download_url} download={item.filename}>下载 {item.label}</a>
          <span className={styles.note}>CSV · {item.size.toLocaleString('zh-CN')} 字节</span>
        </li>)}
      </ul> : <p className={styles.note}>暂无可展示的公开产物。</p>}
    </Panel>
  </article>
}

export function Showcase() {
  const { projectId } = useParams()
  const catalog = useQuery({ queryKey: ['showcase'], queryFn: () => get<{ items: Summary[] }>('/showcase') })
  const items = catalog.data?.items ?? []
  const selected = projectId ?? items[0]?.project_id
  const detail = useQuery({
    queryKey: ['showcase', selected], enabled: Boolean(selected),
    queryFn: () => get<Detail>(`/showcase/${encodeURIComponent(selected ?? '')}`),
  })
  return <div className={styles.workspace}>
    <PageHeader title="作品" />
    {catalog.isPending && <Panel><Skeleton label="正在读取项目目录" /></Panel>}
    {catalog.isError && <Panel><ErrorState title="作品目录读取失败" onRetry={() => void catalog.refetch()} /></Panel>}
    {catalog.data && <div className={styles.layout}>
      <Panel className={styles.directory} aria-label="项目目录">
        <div className={styles.sectionHeading}><h2>项目目录</h2><span className={styles.note}>{items.length} 个项目</span></div>
        <ul className={styles.projects}>{items.map(item => <li key={item.project_id}>
          <Link to={projectUrl(item.project_id)} aria-current={item.project_id === selected ? 'page' : undefined}>
            <strong>{item.title}</strong>
            <span className={styles.listMeta}><span className={styles.projectStatus} data-status={item.status}>{item.status_label}</span>
              <span>{item.evidence_count} 条证据</span></span>
            <span className={styles.listQuestion}>{item.question}</span>
          </Link>
        </li>)}</ul>
      </Panel>
      {!selected && <Panel><EmptyState title="暂无公开作品" /></Panel>}
      {selected && detail.isPending && <Panel><Skeleton shape="block" label="正在读取所选项目" /></Panel>}
      {detail.isError && <Panel><ErrorState title="无法读取所选作品" onRetry={() => void detail.refetch()} />
        <Link className={styles.download} to="/showcase">返回目录</Link>
      </Panel>}
      {detail.data && <ProjectDetail key={detail.data.project_id} project={detail.data} />}
    </div>}
  </div>
}
