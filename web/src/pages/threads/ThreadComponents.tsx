import { Link } from 'react-router-dom'
import type { ThreadNode, ThreadSummary } from '../../app/api'
import { useRunView } from '../../app/api'
import { Drawer, Provenance } from '../run/Drawer'
import ui from '../run/Result.module.css'
import styles from './Threads.module.css'

import { displayDate, headlineValue, runUrl, stageLabels, statusLabels } from './threadDisplay'

export { displayDate, headlineValue, runUrl, stageLabels, statusLabels, threadUrl } from './threadDisplay'

const icons: Record<string, string> = { ready: '✓', missing: '○', stale: '!', failed: '×', running: '◌' }

export function DatasetDetails({ dataset }: { dataset: ThreadSummary['dataset'] }) {
  return <p className={styles.metadata}>
    {dataset.dataset_id ?? '数据集未记录'} · 版本 {dataset.version ?? '—'} · 截至 {dataset.as_of ?? '—'}
  </p>
}

export function Stepper({ nodes, onSelect }: { nodes: ThreadNode[]; onSelect: (node: ThreadNode) => void }) {
  return <ol className={styles.stepper} aria-label="六阶段研究线">
    {nodes.map(node => <li key={node.stage}>
      <button className={styles.step} data-status={node.status} onClick={() => onSelect(node)}>
        <span className={styles.stepName}><span className={styles.stepIcon} aria-hidden="true">{icons[node.status] ?? '○'}</span>
          {stageLabels[node.stage]}</span>
        <span className={styles.stepStatus}>{statusLabels[node.status] ?? node.status}</span>
        {node.headline[0] && <span className={styles.stepValue}>{headlineValue(node.headline[0].value, node.headline[0].format)}</span>}
      </button>
    </li>)}
  </ol>
}

export function NodeDrawer({ selected, onClose }: {
  selected: { node: ThreadNode; thread: ThreadSummary } | null
  onClose: () => void
}) {
  const node = selected?.node
  const { data, isLoading, error } = useRunView(node?.run_id ?? '')
  return <Drawer title={node ? `${stageLabels[node.stage]}节点` : null} onClose={onClose}
    description="研究线节点的状态与归档来源">
    {node && selected && <div className={styles.nodeDetails}>
      <p>{statusLabels[node.status] ?? node.status}{node.updated_at && ` · ${displayDate(node.updated_at)}`}</p>
      {node.stage === 'dataset' && <DatasetDetails dataset={selected.thread.dataset} />}
      {node.blockers.map(item => <p key={item.code}>{item.text}</p>)}
      {node.headline.map(item => <p key={item.key}>{item.label} {headlineValue(item.value, item.format)}</p>)}
      {node.run_id && <>
        <div className={styles.actions}>
          <Link className={styles.primary} to={runUrl(node.run_id)} onClick={onClose}>打开 run</Link>
          <button className={ui.action} disabled>重跑</button>
        </div>
        <h3>运行溯源</h3>
        {isLoading && <p>正在加载溯源…</p>}
        {error && <p role="alert">运行溯源加载失败。</p>}
        {data && <Provenance data={data.provenance} />}
      </>}
    </div>}
  </Drawer>
}
