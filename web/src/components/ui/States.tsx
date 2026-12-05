import type { ReactNode } from 'react'
import { Button } from './Button'
import styles from './ui.module.css'

export function EmptyState({ title, description, actions }: {
  title: string
  description?: string
  actions?: ReactNode
}) {
  return <div className={styles.state}>
    <strong>{title}</strong>
    {description && <p>{description}</p>}
    {actions && <div className={styles.actions}>{actions}</div>}
  </div>
}

export function Skeleton({ shape = 'rows', label = '正在加载' }: {
  shape?: 'rows' | 'block' | 'chart'
  label?: string
}) {
  return <div className={styles.skeleton} data-shape={shape} role="status" aria-label={label}>
    {Array.from({ length: shape === 'rows' ? 3 : 1 }, (_, index) => <span key={index} aria-hidden="true" />)}
  </div>
}

export function ErrorState({ title = '加载失败', description, requestId, onRetry }: {
  title?: string
  description?: string
  requestId?: string
  onRetry: () => void
}) {
  return <div className={styles.state}>
    <div role="alert">
      <strong>{title}</strong>
      {description && <p>{description}</p>}
      {requestId && <p>请求编号 {requestId}</p>}
    </div>
    <Button onClick={onRetry}>重试</Button>
  </div>
}
