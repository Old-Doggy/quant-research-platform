import { Link, useParams } from 'react-router-dom'
import { useRunView } from '../../app/api'
import { Button } from '../../components/ui/Button'
import { Kpi } from '../../components/ui/Kpi'
import { Panel } from '../../components/ui/Panel'
import { ErrorState, Skeleton } from '../../components/ui/States'
import { Chart, DataTable } from '../run/ResultContent'
import { formatMetric } from '../../design/formatMetric'
import { ReportProvenance } from './ReportProvenance'
import { displayDate, runUrl } from '../threads/threadDisplay'
import { ReportShare } from './ReportShare'
import styles from './Report.module.css'

const tableNames: Record<string, string> = {
  trades: '买卖事件', ic: 'IC 明细', orders: '订单与拒单', positions: '期末持仓',
}
const chartNames: Record<string, string> = {
  strategy: '净值与回撤', factor: 'IC 时序', portfolio: '组合净值与回撤',
}

export function Report() {
  const { runId = '' } = useParams()
  const { data: view, isLoading, error, refetch } = useRunView(runId)
  if (isLoading) return <Panel><Skeleton label="报告加载中" /></Panel>
  if (error || !view) return <Panel>
    <ErrorState title="报告不存在或加载失败" onRetry={() => void refetch()} />
  </Panel>

  return <article className={styles.report} aria-label="研究报告" data-report-surface>
    <header>
      <p className={styles.eyebrow}>研究报告</p>
      <h1>{view.title}</h1>
      <p className={styles.meta}>{runId} · {String(view.context.dataset_id ?? '数据集未记录')}
        {' · '}版本 {String(view.context.version ?? '—')} · 截至 {String(view.context.as_of ?? '—')}</p>
      <p className={styles.meta}>运行生成于 {displayDate(view.run.created_at)}（北京时间）</p>
      <div className={styles.actions} aria-label="报告操作">
        <div className={styles.actionGroup}>
          <Button variant="primary" onClick={() => window.print()}>打印</Button>
          <a className={styles.download} href={`/api/runs/${encodeURIComponent(runId)}/report.html`}
            download={`${view.run.kind}-${runId}-${view.run.created_at.slice(0, 10)}.html`}>下载 HTML</a>
        </div>
        <div className={styles.actionGroup}>
          <ReportShare key={runId} runId={runId} />
          <Link className={styles.textLink} to={runUrl(runId)}>查看运行</Link>
        </div>
      </div>
    </header>
    <section aria-label="报告结论">
      <h2>结论</h2>
      <p className={styles.judgement}>{view.judgement}</p>
      <div className={styles.metrics}>{view.verdict.map(metric => <div key={metric.key} className={styles.metric}>
        <Kpi label={metric.label} value={<strong>{formatMetric(metric.value, metric.format)}</strong>}
          secondary={view.run.kind === 'portfolio' && metric.key === 'annual_volatility'
            && metric.compare?.value != null
            ? `夏普 ${formatMetric(metric.compare.value, metric.compare.format)}` : undefined}
          guard={metric.guard?.reason} level="secondary" />
      </div>)}</div>
    </section>
    <section className={styles.chartCard} aria-label="报告主图">
      <h2>{chartNames[view.run.kind] ?? '主图'}</h2>
      <Chart figure={view.primary_chart.figure} height={380} fitContainer />
    </section>
    <section aria-label="报告证据">
      <h2>证据</h2>
      <div className={styles.evidence}>{view.evidence.filter(item => item.report !== false).map(item => <section key={item.id} className={styles.chartCard}>
        <h3>{item.title}</h3>
        <p>{item.conclusion}</p>
        <Chart figure={item.figure} height={260} fitContainer
          scroll={['monthly', 'monthly_ic', 'waterfall'].includes(item.id)
            ? {label: item.title + '图', hint: '左右滑动查看完整图表 →'}
            : undefined} />
      </section>)}</div>
    </section>
    <section aria-label="报告明细">
      <h2>明细</h2>
      {Object.entries(view.tables).map(([name, table]) => <div className={styles.tableSection} key={name}>
        <div className={styles.tableHeader}>
          <h3>{tableNames[name] ?? name}</h3>
          {table.rows.length > 10 && <p className={styles.tableInfo}>
            显示前 10 行 <Link className={styles.textLink} to={runUrl(runId)}>查看完整明细</Link>
          </p>}
        </div>
        {table.rows.length > 0 && <p className={styles.tableHint}>表格可左右滑动</p>}
        <DataTable table={{ ...table, rows: table.rows.slice(0, 10) }} formatCell={(key, value) =>
          name === 'ic' && key === 'ic' && typeof value === 'number' ? value.toFixed(4) : String(value ?? '—')} />
      </div>)}
    </section>
    <section aria-label="报告限制">
      <h2>限制</h2><ul>{view.limitations.map((line, i) => <li key={i}>{line}</li>)}</ul>
    </section>
    <section aria-label="报告溯源">
      <h2>溯源</h2><ReportProvenance data={view.provenance} />
    </section>
    <footer className={styles.meta}>量化研究工作台 · {runId}</footer>
  </article>
}
