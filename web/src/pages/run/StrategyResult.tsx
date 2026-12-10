import { useEffect, useMemo, useRef, useState } from 'react'
import type { KeyboardEvent } from 'react'
import { Button } from '../../components/ui/Button'
import { ChartFrame } from '../../components/ui/ChartFrame'
import { Panel } from '../../components/ui/Panel'
import { EvidenceGrid } from './EvidenceGrid'
import { ResultHeader, ResultFooter, RunProvenance, RecordDetails } from './ResultHeader'
import { VerdictStrip } from './VerdictStrip'
import * as Tabs from '@radix-ui/react-tabs'
import type { PlotMouseEvent, Shape } from 'plotly.js'
import { useTable } from '../../app/api'
import type { Drawdown, View } from '../../app/api'
import { tokens } from '../../design/tokens'
import { Drawer } from './Drawer'
import { Chart, DataTable } from './ResultContent'
import { displayRecord } from './recordDisplay'
import { formatMetric } from '../../design/formatMetric'
import styles from './Result.module.css'
import v2 from './ResultV2.module.css'

type Row = Record<string, unknown>
type Marker = { index: number; date: string }
type Selection = { drawdown: Drawdown } | { trade: Marker } | null

function TablePanel({ id, name, jump, selected, onSelect }: {
  id: string; name: string; jump?: Marker | null; selected?: number
  onSelect: (row: Row, index: number, rowIndex: number) => void
}) {
  const [page, setPage] = useState<{ cursor?: string; jump?: Marker | null }>({})
  const cursor = page.jump === jump ? page.cursor : undefined
  const { data, isLoading, error } = useTable(id, name, cursor, cursor === '' ? undefined : jump?.index)
  const container = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (jump && data && !cursor) {
      container.current?.querySelector('[data-highlighted="true"]')?.scrollIntoView({ block: 'center' })
    }
  }, [jump, data, cursor])
  if (isLoading) return <p>加载中…</p>
  if (error || !data) return <p role="alert">明细加载失败。</p>
  const offset = data.offset ?? 0
  return <div ref={container}>
    <DataTable table={data} label={name === 'trades' ? '买卖事件表' : '持仓明细表'}
      onSelect={(row, rowIndex) => onSelect(row, offset + rowIndex, rowIndex)}
      highlightedIndex={selected === undefined ? undefined : selected - offset} />
    {offset > 0 && <Button onClick={() => setPage({ cursor: '', jump })}>返回首页</Button>}
    {data.next_cursor && <Button onClick={() => setPage({ cursor: data.next_cursor!, jump })}>下一页</Button>}
  </div>
}

function Drawdowns({ rows, active, onSelect }: {
  rows: Drawdown[]; active: Drawdown | undefined; onSelect: (row: Drawdown) => void
}) {
  return <section aria-label="回撤 Top5">
    <h2>回撤 Top5</h2>
    {rows.length ? <div className={styles.tableWrap}>
      <table className={styles.drawdowns}>
        <thead><tr>{['区间', '深度', '天数', '恢复'].map(label => <th key={label} scope="col">{label}</th>)}</tr></thead>
        <tbody>{rows.map(row => <tr key={row.start} data-highlighted={active === row}>
          <th scope="row"><button type="button" className={styles.interval} aria-pressed={active === row}
            onClick={() => onSelect(row)}>{row.start}<span>{row.end}</span></button></th>
          <td>{formatMetric(row.depth, 'percent')}</td><td>{row.days}</td>
          <td>{row.recovered ? '已恢复' : '未恢复'}</td>
        </tr>)}</tbody>
      </table>
    </div> : <p className={styles.muted}>暂无可识别回撤区间。</p>}
  </section>
}

function moveDetailTab(event: KeyboardEvent<HTMLDivElement>) {
  if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return
  const key = event.key
  if (key !== 'ArrowLeft' && key !== 'ArrowRight' && key !== 'Home' && key !== 'End') return
  const tabs = Array.from(event.currentTarget.querySelectorAll<HTMLButtonElement>('[role="tab"]:enabled'))
  const current = tabs.findIndex(tab => tab === event.target)
  if (current < 0) return

  // Move focus before the user can enter the selected panel. Radix normally
  // defers arrow-key focus, which can pull focus away from a row or its drawer.
  event.preventDefault()
  const forward = (key === 'ArrowRight') !== (getComputedStyle(event.currentTarget).direction === 'rtl')
  const next = key === 'Home' ? 0 : key === 'End' ? tabs.length - 1
    : (current + (forward ? 1 : -1) + tabs.length) % tabs.length
  tabs[next].focus()
}

export function StrategyResult({ view }: { view: View }) {
  const runId = view.run.run_id
  const [drawer, setDrawer] = useState<Row | 'provenance' | null>(null)
  const [returnFocus, setReturnFocus] = useState<{
    element: HTMLElement | null; index: number | null
  }>({ element: null, index: null })
  const detailTabs = useRef<HTMLDivElement>(null)
  const [selection, setSelection] = useState<Selection>(null)
  const [jump, setJump] = useState<Marker | null>(null)
  const [tab, setTab] = useState('trades')
  const active = selection && 'drawdown' in selection ? selection.drawdown : undefined
  const trade = selection && 'trade' in selection ? selection.trade : undefined
  const highlight = useMemo<Partial<Shape> | null>(() => {
    const axis = { xref: 'x' as const, yref: 'paper' as const, y0: 0, y1: 1 }
    if (active) return { ...axis, type: 'rect', x0: active.start, x1: active.end,
      fillcolor: tokens.primary, opacity: .22, line: { width: 0 }, layer: 'below' }
    if (trade) return { ...axis, type: 'line', x0: trade.date, x1: trade.date,
      line: { color: tokens.primary, width: 2, dash: 'dot' } }
    return null
  }, [active, trade])

  function openDrawer(content: Row | 'provenance', index?: number) {
    const active = document.activeElement
    setReturnFocus({
      element: index === undefined && active instanceof HTMLElement ? active : null,
      index: index ?? null,
    })
    setDrawer(content)
  }

  const showProvenance = () => openDrawer('provenance')

  function selectTrade(row: Row, index: number, rowIndex: number) {
    const date = row.effective_date ?? row.decision_date
    if (typeof date === 'string') setSelection({ trade: { index, date } })
    openDrawer(row, rowIndex)
  }
  function selectMarker({ points }: Readonly<PlotMouseEvent>) {
    const point = points.find(item => typeof item.customdata === 'number' && typeof item.x === 'string')
    if (!point) return
    const marker = { index: point.customdata as number, date: point.x as string }
    setSelection({ trade: marker })
    setTab('trades')
    setJump(marker)
  }

  return <>
    <ResultHeader view={view} onProvenance={showProvenance}>
      <VerdictStrip view={view} primary="total_return" onProvenance={showProvenance} />
    </ResultHeader>
    <div className={styles.mainGrid}>
      <ChartFrame title="策略主图" conclusion="策略净值、同期基准与回撤">
        <Chart figure={view.primary_chart.figure} height={380} fitContainer onClick={selectMarker} highlight={highlight} />
      </ChartFrame>
      <Panel aria-label="策略运行摘要">
        <Drawdowns rows={view.side?.drawdowns ?? []} active={active}
          onSelect={drawdown => setSelection(active === drawdown ? null : { drawdown })} />
        <div className={styles.runInfo}>
          <h2>运行信息</h2>
          <p className={styles.muted}>数据集 {String(view.context.dataset_id ?? '—')}<br />
            版本 {String(view.context.version ?? '—')}<br />截至 {String(view.context.as_of ?? '—')}</p>
          <Button onClick={showProvenance}>查看完整溯源</Button>
        </div>
      </Panel>
    </div>
    <EvidenceGrid evidence={view.evidence} kind="strategy" scrollFor={item => item.id === 'monthly'
      ? { label: '月度收益图', hint: '左右滑动查看其余月份和全年 →' } : undefined} />
    <Panel className={`${styles.detail} ${v2.detail}`} aria-label="策略明细">
      <h2>策略明细</h2>
      <Tabs.Root ref={detailTabs} value={tab} onValueChange={setTab}>
        <Tabs.List className={styles.tabs} onKeyDownCapture={moveDetailTab}><Tabs.Trigger value="trades">买卖事件</Tabs.Trigger>
          <Tabs.Trigger value="positions">持仓</Tabs.Trigger><Tabs.Trigger value="limitations">限制</Tabs.Trigger></Tabs.List>
        <Tabs.Content value="trades"><TablePanel id={runId} name="trades" jump={jump}
          selected={trade?.index} onSelect={selectTrade} /></Tabs.Content>
        <Tabs.Content value="positions"><TablePanel id={runId} name="positions"
          onSelect={(row, _index, rowIndex) => openDrawer(row, rowIndex)} /></Tabs.Content>
        <Tabs.Content value="limitations"><ul>{view.limitations.map((line, index) => <li key={index}>{line}</li>)}</ul></Tabs.Content>
      </Tabs.Root>
    </Panel>
    <ResultFooter runId={runId} />
    <Drawer title={drawer ? '详细信息' : null} description="运行溯源或记录详情" onClose={() => setDrawer(null)}
      returnFocusTo={returnFocus.element} returnFocusIndex={returnFocus.index} returnFocusScope={detailTabs}>
      {drawer === 'provenance' ? <RunProvenance view={view} /> : drawer && <RecordDetails row={displayRecord(drawer)} />}
    </Drawer>
  </>
}
