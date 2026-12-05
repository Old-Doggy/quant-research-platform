import { Check, Circle, Info, TriangleAlert, X } from 'lucide-react'
import type { ReactNode } from 'react'
import styles from './ui.module.css'

const icons = { ok: Check, info: Info, warn: TriangleAlert, error: X, muted: Circle }
export type StatusTone = keyof typeof icons

export function StatusBadge({ tone = 'muted', children }: { tone?: StatusTone; children: ReactNode }) {
  const Icon = icons[tone]
  return <span className={styles.badge} data-tone={tone}><Icon size={13} aria-hidden="true" />{children}</span>
}
