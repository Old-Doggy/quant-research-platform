import type { ReactNode } from 'react'
import styles from './ui.module.css'

export function Kpi({ label, value, secondary, scope, guard, level = 'primary' }: {
  label: string
  value: ReactNode
  secondary?: ReactNode
  scope?: string
  guard?: string
  level?: 'primary' | 'secondary'
}) {
  return <dl className={styles.kpi} data-level={level}>
    <dt>{label}</dt>
    <dd className={styles.kpiValue}>{value ?? '—'}</dd>
    {secondary != null && <dd className={styles.kpiMeta}>{secondary}</dd>}
    {scope && <dd className={styles.kpiMeta}>{scope}</dd>}
    {guard && <dd className={styles.kpiGuard}>⚠ {guard}</dd>}
  </dl>
}
