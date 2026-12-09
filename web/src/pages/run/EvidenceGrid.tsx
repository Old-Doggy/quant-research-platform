import type { View } from '../../app/api'
import { Panel } from '../../components/ui/Panel'
import { Chart } from './ResultContent'
import styles from './Result.module.css'
import v2 from './ResultV2.module.css'

export function EvidenceGrid({ evidence, kind, scrollFor }: {
  evidence: View['evidence']
  kind: 'strategy' | 'factor' | 'portfolio'
  scrollFor?: (item: View['evidence'][number]) => { label: string; hint: string } | undefined
}) {
  return <div className={`${styles.evidence} ${v2.evidence}`}>
    {evidence.map(item => {
      const scroll = scrollFor?.(item)
      const wide = kind === 'portfolio' && (
        (item.id === 'waterfall' && !!scroll) ||
        (item.id === 'exposure' && item.figure.data.length > 6))
      return <Panel className={v2.evidenceCard} key={item.id} data-wide={wide || undefined}
        aria-labelledby={`${kind}-${item.id}`}>
        <div className={v2.evidenceHeader}>
          <h3 id={`${kind}-${item.id}`}>{item.title}</h3>
          {item.scope && <span className={v2.scope}>{item.scope}</span>}
        </div>
        <p className={item.status === 'mismatch' ? v2.guard : undefined}>{item.conclusion}</p>
        <div className={v2.evidencePlot}><Chart figure={item.figure} height={280} scroll={scroll} /></div>
      </Panel>
    })}
  </div>
}
