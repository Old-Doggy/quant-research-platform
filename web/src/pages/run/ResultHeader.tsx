import { FileDown } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import type { View } from '../../app/api'
import { Button } from '../../components/ui/Button'
import { Provenance } from '../../components/ui/Provenance'
import { StatusBadge } from '../../components/ui/StatusBadge'
import { formatDate, formatMetric } from '../../design/format'
import { runStatus, stage } from '../../design/labels'
import { ReportShare } from '../reports/ReportShare'
import styles from './ResultV2.module.css'

export function ResultHeader({ view, onProvenance, children }: {
  view: View; onProvenance: () => void; children: ReactNode
}) {
  const { run, context } = view
  const id = encodeURIComponent(run.run_id)
  const kind = stage[run.kind as keyof typeof stage] ?? '研究'
  const status = runStatus[run.status as keyof typeof runStatus] ?? '状态未记录'
  const asOf = typeof context.as_of === 'string' ? formatDate(context.as_of) : '—'
  return <div className={styles.intro}>
    <div className={styles.title}>
      <p>{kind}研究 / 运行结果</p>
      <h1>{view.title}</h1>
    </div>
    <div className={styles.meta} aria-label="运行状态">
      <Link to={`/runs/${id}`} className={styles.runId}>{run.run_id}</Link>
      <StatusBadge tone={run.status === 'succeeded' ? 'ok' : run.status === 'failed' ? 'error' : 'info'}>{status}</StatusBadge>
      <span>{kind}</span>
      <span>数据集 {String(context.dataset_id ?? '—')}</span>
      <span>版本 {String(context.version ?? '—')}</span>
      <span>截至 {asOf}</span>
      <span>耗时 {run.duration_ms == null ? '—' : `${formatMetric(run.duration_ms, 'int')} ms`}</span>
    </div>
    <div className={styles.verdict}>{children}</div>
    <div className={styles.headerActions}>
      <Button onClick={onProvenance}>查看溯源</Button>
      <Link className={styles.action} to={`/experiments?runs=${id}&kind=${encodeURIComponent(run.kind)}`}>加入对比</Link>
      <Link className={`${styles.action} ${styles.primary}`} to={`/reports/${id}`}><FileDown size={16} aria-hidden="true" />导出报告</Link>
    </div>
  </div>
}

function fields(value: unknown): Record<string, unknown> | undefined {
  return value && typeof value === 'object' && !Array.isArray(value) ? value as Record<string, unknown> : undefined
}

export function RunProvenance({ view }: { view: View }) {
  const { dataset, artifacts, params_hash, engine_hash, data_hash, manifest_checksum, ...other } = view.provenance
  const publishedArtifacts = Array.isArray(artifacts)
    ? artifacts.map(fields).filter(item => item !== undefined)
    : fields(artifacts)
  const artifactChecksums: string[] = []
  const artifactMetadata = Array.isArray(publishedArtifacts) ? publishedArtifacts.map(item => {
    const { sha256, ...metadata } = item
    if (typeof sha256 !== 'string' || typeof item.path !== 'string') return item
    artifactChecksums.push(`${sha256}  ${item.path}`)
    return metadata
  }) : publishedArtifacts
  return <div className={styles.provenance}><Provenance sections={{
    run: { ...other, 运行编号: view.run.run_id, 标题: view.title },
    dataset: fields(dataset),
    parameters: params_hash == null ? undefined : { 参数哈希: params_hash },
    engine: { 引擎哈希: engine_hash, 数据哈希: data_hash, 清单校验: manifest_checksum },
    artifacts: artifactMetadata,
  }} />
    {artifactChecksums.length > 0 && <details className={styles.checksums}>
      <summary>产物 SHA-256 校验清单</summary>
      <pre>{['# artifacts · SHA-256', ...artifactChecksums].join('\n')}</pre>
    </details>}
  </div>
}

export function RecordDetails({ row }: { row: Record<string, unknown> }) {
  return <dl className={styles.record}>{Object.entries(row).map(([key, value]) => <div key={key}>
    <dt>{key}</dt><dd>{value == null ? '—' : typeof value === 'object' ? JSON.stringify(value) : String(value)}</dd>
  </div>)}</dl>
}

export function ResultFooter({ runId }: { runId: string }) {
  return <footer className={styles.footer}>
    <span>口径与来源见运行溯源</span>
    <a className={styles.action} href={`/api/runs/${encodeURIComponent(runId)}/report.html`} download>下载 HTML</a>
    <ReportShare runId={runId} />
  </footer>
}
