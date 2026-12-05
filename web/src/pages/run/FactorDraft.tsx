import { useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { Drawer } from './Drawer'
import styles from './Result.module.css'

type Draft = {
  source: { factor_run_id: string; factor_id: string; dataset_id: string; data_version?: string }
  selection: { top_k: number; direction: string; rebalance_frequency: string }
  execution_policy: { status: string; message: string }
  disclosure?: string
}

const frequencies = { daily: '每日', weekly: '每周', monthly: '每月' }

async function submit<T>(runId: string, action: string, body: object): Promise<T> {
  const response = await fetch(`/api/factors/${encodeURIComponent(runId)}/${action}`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  })
  const result = await response.json()
  if (!response.ok) throw new Error(result.error?.message ?? `请求失败 (${response.status})`)
  return result as T
}

export function FactorDraft({ runId, symbolCount }: { runId: string; symbolCount: number }) {
  const queries = useQueryClient()
  const [open, setOpen] = useState(false)
  const [topK, setTopK] = useState(Math.min(symbolCount || 1, 10))
  const [frequency, setFrequency] = useState<keyof typeof frequencies>('weekly')
  const [draft, setDraft] = useState<Draft | null>(null)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const [running, setRunning] = useState(false)
  const [resultLink, setResultLink] = useState('')

  return <>
    <p><button className={styles.action} onClick={() => setOpen(true)}>生成策略草案</button></p>
    <Drawer title={open ? '生成策略草案' : null} description="从本次因子结果选择标的与调仓频率。"
      onClose={() => setOpen(false)}>
      <form onSubmit={async event => {
        event.preventDefault()
        setDraft(null)
        setResultLink('')
        setError('')
        setPending(true)
        try {
          setDraft(await submit<Draft>(runId, 'draft', {
            top_k: topK, direction: 'long', rebalance_frequency: frequency,
          }))
        } catch (err) {
          setError(String(err instanceof Error ? err.message : err))
        } finally {
          setPending(false)
        }
      }}>
        <p><label>选股数 <input type="number" min={1} max={symbolCount || undefined}
          value={topK || ''} required disabled={pending || running}
          onChange={event => { setTopK(Number(event.target.value)); setDraft(null) }} /></label></p>
        <p><label>调仓频率 <select value={frequency} disabled={pending || running} onChange={event => {
          setFrequency(event.target.value as keyof typeof frequencies)
          setDraft(null)
        }}>{Object.entries(frequencies).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label></p>
        <p>方向 · 仅做多</p>
        <button className={styles.action} disabled={pending || running}>生成草案</button>
      </form>
      {pending && <p role="status">正在生成草案…</p>}
      {error && <p role="alert">{error}</p>}
      {draft && <section aria-label="草案详情">
        <dl>
          <dt>来源运行</dt><dd>{draft.source.factor_run_id}</dd>
          <dt>因子</dt><dd>{draft.source.factor_id}</dd>
          <dt>数据集</dt><dd>{draft.source.dataset_id}</dd>
          <dt>数据版本</dt><dd style={{ overflowWrap: 'anywhere' }}>{draft.source.data_version ?? '公开视图已隐藏'}</dd>
          <dt>选股数</dt><dd>{draft.selection.top_k}</dd>
          <dt>调仓频率</dt><dd>{frequencies[frequency]}</dd>
        </dl>
        {draft.disclosure === 'public_redacted' ? <p>仅本地工作台可运行草案。</p> :
          <form onSubmit={async event => {
            event.preventDefault()
            const data = new FormData(event.currentTarget)
            setError('')
            setResultLink('')
            setRunning(true)
            try {
              const result = await submit<{ href: string }>(runId, 'strategy-run', {
                ...draft.selection, cost_bps: Number(data.get('cost')), slippage_bps: Number(data.get('slippage')),
                cash_weight: Number(data.get('cash')) / 100, policy: data.get('policy'),
              })
              setResultLink(result.href)
              await queries.invalidateQueries()
            } catch (err) {
              setError(err instanceof Error ? err.message : '离线模拟失败')
            } finally {
              setRunning(false)
            }
          }}>
            <p>待确认执行口径。初始资金 100,000 元。</p>
            <fieldset disabled={running}>
              <legend>离线模拟</legend>
              <p><label>成交时点 <select name="policy">
                <option value="next_close">下一交易日收盘</option><option value="next_open">下一交易日开盘</option>
              </select></label></p>
              <p><label>单边费率 (bp) <input name="cost" type="number" min={0} max={9999} step="any" defaultValue={10} required /></label></p>
              <p><label>滑点 (bp) <input name="slippage" type="number" min={0} max={9999} step="any" defaultValue={0} required /></label></p>
              <p><label>现金权重 (%) <input name="cash" type="number" min={0} max={100} step="any" defaultValue={10} required /></label></p>
              <button className={styles.action}>运行草案</button>
            </fieldset>
          </form>}
        {running && <p role="status">正在核验输入并运行离线模拟…</p>}
        {resultLink && <p role="status">运行完成 · <Link to={resultLink}>查看组合结果</Link></p>}
      </section>}
    </Drawer>
  </>
}
