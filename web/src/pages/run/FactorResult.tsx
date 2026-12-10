import { useState } from 'react'
import { Drawer } from './Drawer'
import * as Tabs from '@radix-ui/react-tabs'
import { useICSection } from '../../app/api'
import type { View } from '../../app/api'
import { Chart, DataTable } from './ResultContent'
import { displayRecord } from './recordDisplay'
import { Button } from '../../components/ui/Button'
import { Panel } from '../../components/ui/Panel'
import { EvidenceGrid } from './EvidenceGrid'
import { ResultHeader, ResultFooter, RunProvenance, RecordDetails } from './ResultHeader'
import { VerdictStrip } from './VerdictStrip'
import { FactorDraft } from './FactorDraft'
import styles from './Result.module.css'
import v2 from './ResultV2.module.css'

export function FactorResult({ view }: { view: View }) {
  const [drawer, setDrawer] = useState<{ title: string; data: Record<string, unknown> } | null>(null)
  const [date, setDate] = useState<string | null>(null)
  const section = useICSection(view.run.run_id, date)
  const showProvenance = () => setDrawer({ title: '运行溯源', data: view.provenance })
  const sample = view.badges.find(badge => badge.kind === 'sample')
  const sampleLimited = sample?.level === 'warn'

  return <>
    <ResultHeader view={view} onProvenance={showProvenance}>
      <VerdictStrip view={view} primary="ic_mean" sampleLimited={sampleLimited} onProvenance={showProvenance} />
    </ResultHeader>

    <div className={styles.mainGrid}>
      <Panel aria-labelledby="factor-ic-title">
        <h2 id="factor-ic-title" className={v2.chartTitle}>IC 时序</h2>
        <p className={v2.chartNote}>每日 Rank IC 与 20 日均线 · 点击每日点查看截面</p>
        <Chart figure={view.primary_chart.figure} height={380} fitContainer onClick={({ points }) => {
          const point = points.find(item => item.curveNumber === 0 && typeof item.x === 'string')
          if (point) setDate(String(point.x).slice(0, 10))
        }} />
      </Panel>
      <Panel aria-label="样本与口径">
        <h2>样本与口径</h2>
        <ul className={styles.factorNotes}>
          {view.limitations.slice(0, 3).map(text => <li key={text}>{text}</li>)}
        </ul>
        <Button onClick={showProvenance}>查看完整溯源</Button>
        <FactorDraft key={view.run.run_id} runId={view.run.run_id}
          symbolCount={Number(sample?.text.match(/\d+/)?.[0] ?? 0)} />
      </Panel>
    </div>

    <EvidenceGrid evidence={view.evidence} kind="factor" scrollFor={item => item.id === 'monthly_ic'
      ? { label: '月度 IC 图', hint: '左右滑动查看其余月份 →' } : undefined} />

    <Panel className={`${styles.detail} ${v2.detail}`}>
      <h2>明细</h2>
      <Tabs.Root defaultValue="ic">
        <Tabs.List className={styles.tabs} aria-label="因子明细">
          <Tabs.Trigger value="ic">IC 明细</Tabs.Trigger>
          <Tabs.Trigger value="sample">分组与样本</Tabs.Trigger>
          <Tabs.Trigger value="limitations">限制</Tabs.Trigger>
        </Tabs.List>
        <Tabs.Content value="ic" className={styles.factorTable}>
          <DataTable table={view.tables.ic} label="IC 明细表" formatCell={(key, value) =>
            key === 'ic' && typeof value === 'number' ? value.toFixed(3) : String(value ?? '—')}
            onSelect={row => setDrawer({ title: 'IC 记录', data: row })} />
        </Tabs.Content>
        <Tabs.Content value="sample">
          <ul className={styles.factorNotes}>
            {view.badges.map(badge => <li key={badge.kind}>{badge.text}</li>)}
            {view.limitations.filter(text => text.startsWith('分组数')).map(text => <li key={text}>{text}</li>)}
          </ul>
        </Tabs.Content>
        <Tabs.Content value="limitations">
          <ul className={styles.factorNotes}>
            {view.limitations.map(text => <li key={text}>{text}</li>)}
          </ul>
        </Tabs.Content>
      </Tabs.Root>
    </Panel>

    <ResultFooter runId={view.run.run_id} />
    <Drawer title={drawer?.title ?? null} description="本次运行的存档信息" onClose={() => setDrawer(null)}>
      {drawer?.title === '运行溯源' ? <RunProvenance view={view} /> : drawer && <RecordDetails row={displayRecord(drawer.data)} />}
    </Drawer>
    <Drawer title={date ? `IC 截面 · ${date}` : null} description="截面排名按因子值升序，并列取平均"
      onClose={() => setDate(null)}>
      {date && section.isPending && <p role="status">正在读取截面…</p>}
      {section.isError && <p role="alert">截面读取失败。</p>}
      {section.data && <div className={styles.factorTable}><DataTable table={section.data} label="IC 截面表" formatCell={(key, value) =>
        (key === 'factor' || key === 'forward_label') && typeof value === 'number' ? value.toFixed(6) : String(value ?? '—')} /></div>}
    </Drawer>
  </>
}
