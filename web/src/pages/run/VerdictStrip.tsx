import * as Tooltip from '@radix-ui/react-tooltip'
import { Link } from 'react-router-dom'
import type { View } from '../../app/api'
import { StatusBadge } from '../../components/ui/StatusBadge'
import { formatMetric } from '../../design/formatMetric'
import styles from './Result.module.css'
import v2 from './ResultV2.module.css'

export function VerdictStrip({ view, primary, onProvenance, sampleLimited = false }: {
  view: View; primary: string; onProvenance: () => void; sampleLimited?: boolean
}) {
  return <Tooltip.Provider>
    <section aria-label="结论指标" className={`${styles.metrics} ${v2.metrics}`}>
      {view.verdict.map(metric => {
        const interactiveGuard = metric.guard && view.run.kind === 'factor'
        const isPrimary = metric.key === primary
        return <div className={`${styles.metric} ${metric.guard ? styles.guarded : ''}`}
          data-sample-limited={sampleLimited || undefined} data-level={isPrimary ? 'primary' : 'secondary'} key={metric.key}>
          <div className={styles.metricLabel}>
            <span>{metric.label}</span>
            <button type="button" className={styles.info} aria-label={`${metric.label}溯源`} onClick={onProvenance}>ⓘ</button>
          </div>
          <div className={styles.metricValue}>{formatMetric(metric.value, metric.format)}</div>
          {metric.compare && <div className={styles.metricSub}>
            {metric.compare.label} {formatMetric(metric.compare.value, metric.compare.format)}
            {metric.compare.guard && metric.compare.guard.reason !== metric.guard?.reason &&
              <span> · {metric.compare.guard.reason}</span>}
          </div>}
          <div className={styles.metricSub}>{metric.scope} · n={metric.n}</div>
          {interactiveGuard ? <Tooltip.Root>
            <Tooltip.Trigger asChild>
              <button type="button" className={styles.guardTrigger}
                aria-label={`${metric.label} · ${sampleLimited ? '样本不足' : '口径提示'}`}>
                {sampleLimited ? '样本不足' : '口径提示'}
              </button>
            </Tooltip.Trigger>
            <Tooltip.Portal><Tooltip.Content className={styles.guardTooltip}>{metric.guard?.reason}</Tooltip.Content></Tooltip.Portal>
          </Tooltip.Root> : metric.guard && <p className={v2.guard}>{metric.guard.reason}</p>}
        </div>
      })}
    </section>
    <div className={v2.judgement}>
      <p>{view.judgement}</p>
      {view.badges.length > 0 && <div className={v2.badges} aria-label="可信度">
        {view.badges.map(badge => <span key={badge.kind} data-level={badge.level}>
          {badge.run_id ?
            <Link className={v2.action} to={`/runs/${encodeURIComponent(badge.run_id)}`}>{badge.text}</Link> :
            <StatusBadge tone={badge.level === 'warn' ? 'warn' : badge.level === 'ok' ? 'ok' : 'info'}>{badge.text}</StatusBadge>}
        </span>)}
      </div>}
    </div>
  </Tooltip.Provider>
}
