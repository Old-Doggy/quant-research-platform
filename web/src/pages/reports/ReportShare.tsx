import { useState } from 'react'
import ui from '../run/Result.module.css'
import styles from './Report.module.css'

export function ReportShare({ runId }: { runId: string }) {
  const [state, setState] = useState<'idle' | 'copied' | 'manual'>('idle')
  const href = `${window.location.origin}/reports/${encodeURIComponent(runId)}`

  async function copy() {
    try {
      await navigator.clipboard.writeText(href)
      setState('copied')
    } catch {
      setState('manual')
    }
  }

  return <span className={styles.share}>
    <button className={ui.action} onClick={copy}>复制报告链接</button>
    {state === 'copied' && <span role="status">链接已复制</span>}
    {state === 'manual' && <input aria-label="报告链接" readOnly value={href} onFocus={event => event.target.select()} />}
  </span>
}
