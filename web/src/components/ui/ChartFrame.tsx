import type { ReactNode } from 'react'
import type { Theme } from '../../design/theme'
import { useTheme } from '../../design/theme'
import { Panel } from './Panel'
import { EmptyState, ErrorState, Skeleton } from './States'
import { StatusBadge } from './StatusBadge'
import styles from './ui.module.css'

type ChartState = { type: 'ready' } | { type: 'loading' } | { type: 'empty'; description?: string }
  | { type: 'error'; description?: string; onRetry: () => void }

export function ChartFrame({ title, conclusion, scope, actions, state = { type: 'ready' }, theme, children }: {
  title: string
  conclusion?: string
  scope?: string
  actions?: ReactNode
  state?: ChartState
  theme?: Theme
  children?: ReactNode | ((theme: Theme) => ReactNode)
}) {
  const currentTheme = useTheme()
  const activeTheme = theme ?? currentTheme
  return <Panel aria-label={title}>
    <div className={styles.chartHeader}>
      <h2>{title}</h2>
      {(scope || actions) && <div className={styles.actions}>
        {scope && <StatusBadge>{scope}</StatusBadge>}
        {actions}
      </div>}
    </div>
    {conclusion && <p className={styles.note}>{conclusion}</p>}
    <div className={styles.chartBody}>
      {state.type === 'loading' && <Skeleton shape="chart" label={`正在加载${title}`} />}
      {state.type === 'error' && <ErrorState title="图表加载失败" description={state.description} onRetry={state.onRetry} />}
      {state.type === 'empty' && <EmptyState title="暂无可绘制数据" description={state.description} />}
      {state.type === 'ready' && <div role="img" aria-label={[title, conclusion].filter(Boolean).join('，')}>
        {typeof children === 'function' ? children(activeTheme) : children}
      </div>}
    </div>
  </Panel>
}
