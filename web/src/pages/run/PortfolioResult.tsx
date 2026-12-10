import { useState } from 'react'
import * as Tabs from '@radix-ui/react-tabs'
import type { View } from '../../app/api'
import { useTable } from '../../app/api'
import { Chart, DataTable } from './ResultContent'
import { displayRecord } from './recordDisplay'
import { formatMetric } from '../../design/formatMetric'
import { Drawer } from './Drawer'
import { Button } from '../../components/ui/Button'
import { Panel } from '../../components/ui/Panel'
import { EvidenceGrid } from './EvidenceGrid'
import { ResultHeader, ResultFooter, RunProvenance, RecordDetails } from './ResultHeader'
import { VerdictStrip } from './VerdictStrip'
import styles from './Result.module.css'
import v2 from './ResultV2.module.css'

function money(value: number | null | undefined, digits = 2) {
  return value == null ? '—' : `${value.toLocaleString('zh-CN', {
    minimumFractionDigits: digits, maximumFractionDigits: digits,
  })} 元`
}

function PortfolioTable({ view, name, onSelect }: {
  view: View
  name: 'orders' | 'positions'
  onSelect: (row: Record<string, unknown>) => void
}) {
  const [cursor, setCursor] = useState<string>()
  const { data, error, isFetching } = useTable(view.run.run_id, name, cursor)
  const table = data ?? (cursor ? undefined : view.tables[name])
  return <>
    {error && <p role="alert">明细加载失败。</p>}
    {table && <DataTable table={table} label={name === 'orders' ? '订单与拒单表' : '期末持仓表'}
      onSelect={onSelect} formatCell={(key, value) =>
      typeof value === 'number' && ['price', 'close', 'market_value'].includes(key)
        ? formatMetric(value, 'money') : String(value ?? '—')} />}
    {cursor && <button className={styles.action} onClick={() => setCursor(undefined)}>返回首页</button>}
    {table?.next_cursor && <button className={styles.action} disabled={isFetching}
      onClick={() => setCursor(table.next_cursor ?? undefined)}>下一页</button>}
  </>
}

export function PortfolioResult({ view }: { view: View }) {
  const [drawer, setDrawer] = useState<{ title: string; data: Record<string, unknown> } | null>(null)
  const showProvenance = () => setDrawer({ title: '运行溯源', data: view.provenance })
  const account = view.reconciliation
  const symbols = view.context.symbols
  const checks = [
    ['初始资金', money(account?.initial_cash)], ['期末现金', money(account?.cash)],
    ['期末市值', money(account?.market_value)], ['期末净值', money(account?.nav)],
    ['账本差额', money(account?.delta, 6)], ['归因差额', money(account?.attribution_delta, 6)],
  ]
  return <>
    <ResultHeader view={view} onProvenance={showProvenance}>
      <VerdictStrip view={view} primary="total_return" onProvenance={showProvenance} />
    </ResultHeader>
    <div className={styles.mainGrid}>
      <Panel aria-labelledby="portfolio-nav-title">
        <h2 id="portfolio-nav-title" className={v2.chartTitle}>组合净值与回撤</h2>
        <p className={v2.chartNote}>初始资金归一化为 1，阴影为最大回撤区间。</p>
        <Chart figure={view.primary_chart.figure} height={380} fitContainer />
      </Panel>
      <aside className={styles.card} aria-label="账户对账">
        <h2>账户对账</h2>
        <p className={styles.muted}>现金 + 市值 = 净值</p>
        <dl className={styles.reconciliation}>{checks.map(([label, value]) =>
          <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
        {account?.status === 'mismatch' && <p className={styles.accountWarning}>账本未对账</p>}
        {account?.attribution_status === 'mismatch' && <p className={styles.accountWarning}>归因未对账</p>}
        <Button onClick={showProvenance}>查看完整溯源</Button>
      </aside>
    </div>
    <EvidenceGrid evidence={view.evidence} kind="portfolio" scrollFor={item =>
      item.id === 'waterfall' && Array.isArray(symbols) && symbols.length > 8
        ? { label: item.title + '图', hint: '左右滑动查看各段贡献 →' } : undefined} />
    <Panel className={`${styles.detail} ${v2.detail}`}>
      <h2>明细</h2>
      <Tabs.Root defaultValue="orders">
        <Tabs.List className={styles.tabs} aria-label="组合明细">
          <Tabs.Trigger value="orders">订单与拒单</Tabs.Trigger>
          <Tabs.Trigger value="positions">期末持仓</Tabs.Trigger>
          <Tabs.Trigger value="limitations">限制</Tabs.Trigger>
        </Tabs.List>
        <Tabs.Content value="orders"><PortfolioTable view={view} name="orders"
          onSelect={row => setDrawer({ title: '订单详情', data: row })} /></Tabs.Content>
        <Tabs.Content value="positions"><PortfolioTable view={view} name="positions"
          onSelect={row => setDrawer({ title: '持仓详情', data: row })} /></Tabs.Content>
        <Tabs.Content value="limitations"><ul className={styles.factorNotes}>
          {view.limitations.map(text => <li key={text}>{text}</li>)}
        </ul></Tabs.Content>
      </Tabs.Root>
    </Panel>
    <ResultFooter runId={view.run.run_id} />
    <Drawer title={drawer?.title ?? null} description="本次组合的存档信息" onClose={() => setDrawer(null)}>
      {drawer?.title === '运行溯源' ? <RunProvenance view={view} /> : drawer && <RecordDetails row={displayRecord(drawer.data)} />}
    </Drawer>
  </>
}
