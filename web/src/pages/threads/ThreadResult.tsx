import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import type { ThreadNode } from '../../app/api'
import { useThread } from '../../app/api'
import { Panel } from '../../components/ui/Panel'
import { EmptyState, ErrorState, Skeleton } from '../../components/ui/States'
import { DatasetDetails, NodeDrawer, Stepper } from './ThreadComponents'
import { displayDate, headlineValue, runUrl, stageLabels, statusLabels } from './threadDisplay'
import styles from './Threads.module.css'

const symbolPreviewCount = 8

function Symbols({ symbols }: { symbols: string[] }) {
  return <div className={styles.scopeSymbols}>
    <h3>标的 {symbols.length || '—'}</h3>
    {symbols.length > 0 && <ul aria-label="标的">
      {symbols.slice(0, symbolPreviewCount).map(symbol => <li key={symbol}>{symbol}</li>)}
    </ul>}
    {symbols.length > symbolPreviewCount && <details>
      <summary>展开其余 {symbols.length - symbolPreviewCount} 只标的</summary>
      <ul aria-label="其余标的">{symbols.slice(symbolPreviewCount).map(symbol => <li key={symbol}>{symbol}</li>)}</ul>
    </details>}
  </div>
}

export function ThreadResult() {
  const { threadId = '' } = useParams()
  const { data, isLoading, error, refetch } = useThread(threadId)
  const [node, setNode] = useState<ThreadNode | null>(null)
  if (isLoading) return <Panel><Skeleton label="研究线加载中" /></Panel>
  if (error || !data) return <Panel>
    <ErrorState title="研究线不存在或加载失败" onRetry={() => void refetch()} />
  </Panel>

  const runs = new Map(data.runs.map(run => [run.run_id, run]))
  function renderEndpoint(endpoint: string) {
    const separator = endpoint.indexOf(':')
    const stage = endpoint.slice(0, separator)
    const run = runs.get(endpoint.slice(separator + 1))
    const label = stageLabels[stage] ? stageLabels[stage] + '运行' : '运行'
    return run ? <Link to={runUrl(run.run_id)}>{label} · {run.title}</Link> : <span>{label} · 标题未记录</span>
  }

  return <div className={styles.workspace}>
    <header className={styles.heading}>
      <div><Link className={styles.eyebrow} to="/overview">研究总览</Link><h1>{data.title}</h1></div>
      {data.next_action && <Link className={styles.primary} to={data.next_action.href}>{data.next_action.label}</Link>}
    </header>
    <Panel className={styles.scope} aria-label="研究线范围">
      <h2>数据集</h2>
      <DatasetDetails dataset={data.dataset} />
      <Symbols key={threadId} symbols={data.scope.symbols} />
      {data.next_action && <p className={styles.note}>{data.next_action.reason}</p>}
    </Panel>
    <Panel className={styles.stages} aria-label="研究阶段">
      <h2>研究阶段</h2>
      <Stepper nodes={data.nodes} onSelect={setNode} />
    </Panel>
    <Panel className={styles.runRecords} aria-label="运行记录">
      <h2>运行记录</h2>
      {data.runs.length ? <>
        <p className={styles.tableHint}>表格可左右滑动</p>
        <div className={styles.tableScroll} role="region" aria-label="运行记录表" tabIndex={0}>
          <table>
            <thead><tr><th scope="col">运行</th><th scope="col">类型</th><th scope="col">状态</th>
              <th scope="col">生成时间</th><th scope="col">关键指标</th></tr></thead>
            <tbody>{data.runs.map(run => <tr key={run.run_id}>
              <th scope="row"><Link to={runUrl(run.run_id)}>{run.title}</Link><small>{run.run_id}</small></th>
              <td>{stageLabels[run.kind] ?? '—'}</td>
              <td><span className={styles.runStatus} data-status={run.status}>{statusLabels[run.status] ?? run.status}</span></td>
              <td>{displayDate(run.created_at)}</td>
              <td>{run.headline.length ? run.headline.map(item => <span className={styles.runMetric} key={item.key}>
                {item.label} {headlineValue(item.value, item.format)}
              </span>) : '—'}</td>
            </tr>)}</tbody>
          </table>
        </div>
      </> : <EmptyState title="暂无运行记录" />}
    </Panel>
    {data.edges.length > 0 && <Panel className={styles.relations} aria-label="派生关系">
      <h2>派生关系</h2>
      <ul aria-label="显式派生关系">
        {data.edges.map(edge => <li key={edge.from + ':' + edge.to}>{renderEndpoint(edge.from)} → {renderEndpoint(edge.to)}</li>)}
      </ul>
    </Panel>}
    <NodeDrawer selected={node ? { node, thread: data } : null} onClose={() => setNode(null)} />
  </div>
}
