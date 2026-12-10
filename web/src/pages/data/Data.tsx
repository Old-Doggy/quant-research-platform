import { useRef, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router-dom'
import { get, useDatasets, useLocalSymbols } from '../../app/api'
import type { CountRange, DailyCoverage, Dataset, Run } from '../../app/api'
import { ArrowUpRight, Database, Layers3 } from 'lucide-react'
import { Button } from '../../components/ui/Button'
import { Kpi } from '../../components/ui/Kpi'
import { PageHeader } from '../../components/ui/PageHeader'
import { Panel } from '../../components/ui/Panel'
import { EmptyState, ErrorState, Skeleton } from '../../components/ui/States'
import { displayDate, runUrl, stageLabels } from '../threads/threadDisplay'
import styles from './Data.module.css'
import { MarketUpdate } from './MarketUpdate'
import { DataImport, ImportRows } from './DataImport'
import { datasetPost } from './datasetPost'
import type { ImportPreview } from './DataImport'
import { count, eligibleText, formatCoverage, reasonNames } from './coverage'

type Cell = { symbol: string; month: string; days: number }
type DatasetRun = Pick<Run, 'run_id' | 'kind' | 'title' | 'created_at'> & { version: string | null; as_of: string | null }
type Detail = Omit<Dataset, 'symbols' | 'quality'> & Partial<DailyCoverage> & {
  symbols: string[]
  quality: { status: string; issues: { field: string; value: number | string[] }[] }
  coverage: Cell[]
  sample_rows?: number
  quality_source: 'sample' | 'registry' | 'unknown' | 'not_computed'
  symbols_sample?: string[]
  symbol_count?: number
  runs: DatasetRun[]
  coverage_basis: string | null
  coverage_start: string | null
  coverage_end: string | null
  frequency: string | null
  price_mode: string | null
  source_kind: string | null
  redistribution: string | null
  capabilities: string[]
  import_preview?: ImportPreview | null
}

const qualityLabels: Record<string, string> = { unknown: '未记录', ok: '通过', passed: '通过', warning: '需复核' }
const qualityText = (status: string | null) => status ? qualityLabels[status] ?? status : '未记录'
const number = (value: number | null) => value === null ? '—' : value.toLocaleString('zh-CN')
const countText = (value: number | null, range?: CountRange) => range ? `${number(range.min)}–${number(range.max)}` : number(value)
const sourceLabels: Record<Dataset['source'], string> = {
  registry: '登记清单', derived_from_runs: '归档运行', local_data: '本地行情',
}
const sourceText = (kind: Dataset['source']) => sourceLabels[kind]
const frequencyText = (value: string | null | undefined) => value === '1d' || value === 'daily' ? '日线' : value ?? '—'

function LocalCoverage({ item }: { item: Detail }) {
  const majority = item.majority_date && item.majority_date !== item.latest_date
  const majorityLabel = (item.majority_count ?? 0) * 2 > (item.total_symbols ?? 0) ? '多数' : '最多'
  const status = item.status ?? item.freshness
  return <>
    <span className={styles.cardStats}>
      最新 {item.latest_date ?? '—'} · 当前 {formatCoverage(item.current_count ?? item.latest_count ?? 0, item.total_symbols ?? 0,
        item.total_symbols ? (item.current_count ?? item.latest_count ?? 0) / item.total_symbols : 0)}
    </span>
    {item.target && item.target !== item.latest_date && <span className={styles.note}>覆盖目标 {item.target}</span>}
    <span className={styles.note}>{eligibleText(item)}</span>
    {status !== 'full' && <span className={styles.note}>
      {majority && `${majorityLabel} ${item.majority_date} · `}
      <span className={styles.tag} data-freshness={status}
        title="按本地前复权文件末日统计最新日覆盖">
        {status === 'partial' ? '局部更新' : '暂无可用日期'}
      </span>
    </span>}
  </>
}
const issueLabels: Record<string, string> = {
  missing_columns: '缺少必需列', missing_required_value_rows: '必需值缺失', invalid_ohlc_rows: '异常开高低收',
  non_positive_close_rows: '非正收盘价', invalid_price_rows: '无效价格', duplicate_key_rows: '重复记录',
  non_monotonic_rows: '日期次序异常', invalid_activity_rows: '无效量额',
  normalization_removed_duplicate_rows: '规范化移除重复记录', normalization_removed_invalid_date_rows: '规范化移除无效日期',
}

function Coverage({ detail }: { detail: Detail }) {
  const scroller = useRef<HTMLDivElement>(null)
  const months = [...new Set(detail.coverage.map(cell => cell.month))].sort()
  const symbols = [...new Set(detail.coverage.map(cell => cell.symbol))]
  const counts = new Map(detail.coverage.map(cell => [`${cell.symbol}/${cell.month}`, cell.days]))
  return <Panel aria-labelledby="coverage-title">
    <h2 id="coverage-title">覆盖矩阵</h2>
    {!months.length ? <p className={styles.note}>暂无已记录的覆盖数据。</p> : <>
      <p className={styles.note}>{detail.coverage_basis}{detail.sample_rows != null && ` · ${number(detail.sample_rows)} 行 · ${symbols.length} 标的`} · 已覆盖交易日数 · — 表示无记录<span className={styles.scrollNote}> · 可左右滑动</span></p>
        {months.length > 3 && <div className={styles.matrixJump}>
          <button type="button" onClick={() => scroller.current?.scrollTo({left: 0})}>首月</button>
          <button type="button" onClick={() => scroller.current?.scrollTo({left: scroller.current.scrollWidth})}>末月</button>
        </div>}
        <div className={styles.matrix} ref={scroller} tabIndex={0} role="group" aria-label="按标的和月份查看覆盖">
        <table aria-label="月度覆盖矩阵">
          <thead><tr><th scope="col">标的</th>{months.map(month => <th key={month} scope="col">{month}</th>)}</tr></thead>
          <tbody>{symbols.map(symbol => <tr key={symbol}><th scope="row">{symbol}</th>
            {months.map(month => {
              const days = counts.get(`${symbol}/${month}`)
              return <td key={month} data-recorded={days !== undefined} data-zero={days === 0 || undefined}>{days ?? '—'}</td>
            })}
          </tr>)}</tbody>
        </table>
      </div>
    </>}
  </Panel>
}

function LocalCatalog({ detail }: { detail: Detail }) {
  const [query, setQuery] = useState('')
  const matches = useLocalSymbols('/datasets/local-daily/symbols', query)
  const searching = query.trim().length >= 2
  const symbols = searching ? matches.data?.items ?? [] : detail.symbols_sample ?? []
  return <Panel aria-label="本地标的目录">
    <div className={styles.sectionHeader}>
      <div><h2>本地标的目录</h2>
        <p className={styles.note}>{number(detail.symbol_count ?? null)} 标的 · 按文件末日统计</p></div>
      <label className={styles.symbolSearch}>搜索标的
        <input type="search" placeholder="输入至少两个字符" value={query}
          onChange={event => setQuery(event.target.value)} />
      </label>
    </div>
    <p className={styles.note}>{searching ? '至多 20 个匹配标的' : '前 20 个目录标的'}</p>
    {searching && matches.isPending && <p role="status">搜索中…</p>}
    {searching && matches.isError && <p role="alert">标的搜索失败。</p>}
    {searching && matches.isSuccess && !symbols.length && <p className={styles.note}>没有匹配标的</p>}
    <ul className={styles.symbols} aria-label="本地标的">
      {symbols.map(symbol => <li key={symbol}>
        <Link to={`/watch?${new URLSearchParams({ symbol, source: 'local' })}`}>{symbol}</Link>
      </li>)}
    </ul>
  </Panel>
}

function CoverageClassification({ detail }: { detail: Detail }) {
  return <Panel aria-label="覆盖分类">
    <h2>覆盖分类</h2>
    <p className={styles.note}>覆盖目标 {detail.target ?? '—'} · 上游审计 {detail.classification_target ?? '暂无'} · 审计范围 {count(detail.universe_count)} 只</p>
    <div className={styles.coverageKpis}>
      <Kpi level="secondary" label="本地当前" value={`${count(detail.current_count)}/${count(detail.total_symbols)}`} />
      <Kpi level="secondary" label="有效覆盖" value={`${count(detail.eligible_current_count)}/${count(detail.eligible_count)}`} />
      <Kpi level="secondary" label="排除（本地 / 审计范围）" value={`${count(detail.local_excluded_count)} / ${count(detail.excluded_count)}`} />
    </div>
    <div className={styles.coverageDetails}>
      <div>
        <h3>覆盖明细</h3>
        <dl className={styles.facts}>
          <div><dt>本地旧末日</dt><dd>{count(detail.stale)}</dd></div>
          <div><dt>审计范围无 raw</dt><dd>{count(detail.no_raw_count)}</dd></div>
          <div><dt>未分类</dt><dd>{count(detail.unclassified_count)}</dd></div>
        </dl>
      </div>
      <div>
        <h3>排除原因</h3>
        <dl className={styles.facts}>
          {Object.entries(reasonNames).map(([key, label]) => <div key={key}><dt>{label}</dt>
            <dd>{detail.classification_target ? count(detail.reasons?.[key] ?? 0) : '—'}</dd></div>)}
        </dl>
      </div>
    </div>
  </Panel>
}

function DatasetDetail({ detail }: { detail: Detail }) {
  const { quality, runs } = detail
  const sampleQuality = detail.quality_source === 'sample'
  const hasCoverage = detail.coverage_start && detail.coverage_end
  const local = detail.scope === 'catalog'
  const manifestOnly = detail.scope === 'manifest_only'
  return <>
    <div className={styles.summary}>
      <Panel aria-label="质量摘要">
        <div className={styles.sectionHeader}><h2>质量摘要</h2><span className={styles.status} data-status={quality.status}>{qualityText(quality.status)}{sampleQuality && '（样本）'}</span></div>
        {sampleQuality && <p className={styles.note}>基于演示样本计算。</p>}
        {quality.issues.length ? <ul>{quality.issues.map(({ field, value }) =>
          <li key={field}>{issueLabels[field] ?? field} · {Array.isArray(value) ? value.join('、') : `${value} 行`}</li>)}</ul>
          : <p className={styles.note}>{sampleQuality ? '样本质量检查未发现问题。' :
            local ? '— · 全市场质量未计算。' : '— · 清单未提供问题明细。'}</p>}
      </Panel>
      <Panel aria-label="来源与能力">
        <h2>来源与能力</h2>
        <dl className={styles.facts}>
          <div><dt>来源</dt><dd>{sourceText(detail.source)}{detail.price_mode === 'synthetic' ? ' · 合成样本' : ''}</dd></div>
          <div><dt>频率</dt><dd>{frequencyText(detail.frequency)}</dd></div>
          {hasCoverage && <div><dt>{manifestOnly ? '清单登记期间' : '覆盖期间'}</dt><dd>{detail.coverage_start} 至 {detail.coverage_end}</dd></div>}
          {manifestOnly && <div><dt>文件状态</dt><dd>数据文件不可用</dd></div>}
          <div><dt>再分发</dt><dd>{detail.redistribution ?? '—'}</dd></div>
          <div><dt>登记能力</dt><dd>{detail.capabilities.join('、') || '—'}</dd></div>
        </dl>
      </Panel>
    </div>
    <Panel aria-label="反向血缘">
      <div className={styles.sectionHeader}><h2>反向血缘</h2>
        <span className={styles.note}>{local ? '本地目录' : '所选版本'} · {detail.run_count} 个归档运行{detail.run_count > 50 ? ' · 显示最近 50 条' : ''}</span>
      </div>
      {runs.length ? <ul className={styles.runList}>{runs.map(run => <li key={run.run_id}>
        <Link to={runUrl(run.run_id)}>
          <span><strong>{run.title}</strong><small className={styles.runId}>{run.run_id}</small></span>
          <span className={styles.note}>{stageLabels[run.kind] ?? run.kind} · {displayDate(run.created_at)}
            {run.as_of && ` · 截至 ${run.as_of}`}</span>
          <ArrowUpRight size={15} aria-hidden="true" />
        </Link>
      </li>)}</ul> : <p className={styles.note}>该版本暂无归档运行。</p>}
    </Panel>
  </>
}

function ImportedVersion({ detail, onSelect }: { detail: Detail; onSelect: (id: string, version: string) => void }) {
  const cache = useQueryClient()
  const path = `/${encodeURIComponent(detail.id)}/versions`
  const versions = useQuery({ queryKey: ['dataset-versions', detail.id], queryFn: () =>
    get<{items: {version: string; end_date: string; row_count: number; quality_status: string}[]; active_version: string}>(`/datasets${path}`) })
  const capability = useQuery({ queryKey: ['data-import-status'], queryFn: () => get<{enabled: boolean; max_bytes: number}>('/datasets/import/status') })
  const activate = useMutation({
    mutationFn: (version: string) => datasetPost(`${path}/${encodeURIComponent(version)}/activate`, {}),
    onSuccess: () => Promise.all(['datasets', 'dataset-versions', 'dataset-detail'].map(key => cache.invalidateQueries({ queryKey: [key] }))),
  })
  return <Panel className={styles.registered} aria-label="登记版本">
    <h2>{detail.display_name ?? detail.id}</h2>
    {versions.data && <div className={styles.importActions}>
      <label>数据版本<select value={detail.version ?? ''} onChange={event => onSelect(detail.id, event.target.value)}>
        {versions.data.items.map(item => <option key={item.version} value={item.version}>
          {item.version} · {item.end_date} · {item.row_count} 行 · {qualityText(item.quality_status)}{item.version === versions.data.active_version && ' · 当前'}
        </option>)}
      </select></label>
      {capability.data?.enabled && <Button disabled={!detail.version || detail.version === versions.data.active_version || activate.isPending}
        onClick={() => detail.version && activate.mutate(detail.version)}>设为当前版本</Button>}
    </div>}
    {versions.isError && <p role="alert">版本列表读取失败。</p>}
    {activate.isError && <p role="alert">{activate.error.message}</p>}
    {detail.import_preview ? <ImportRows preview={detail.import_preview} /> : <p>数据文件不可用。</p>}
  </Panel>
}

export function Data() {
  const [params, setParams] = useSearchParams()
  const inventory = useDatasets()
  const items = inventory.data?.items ?? []
  const local = items.find(item => item.scope === 'catalog')
  const selectVersion = (id: string, version: string) => setParams({ dataset: id, version })
  const selected = items.find(item => item.id === params.get('dataset') &&
    (item.version ?? '') === (params.get('version') ?? '')) ??
    items.find(item => item.id === params.get('dataset') && item.active) ??
    items.find(item => item.id === 'seeded-demo' && item.version === 'v001') ?? items[0]
  const datasetIds = [...new Set(items.map(item => item.id))]
  const datasetVersions = items.filter(item => item.id === selected?.id)
  const detail = useQuery({
    queryKey: ['dataset-detail', selected?.id, selected?.version],
    enabled: Boolean(selected),
    queryFn: () => get<Detail>(`/datasets/${encodeURIComponent(selected.id)}?version=${encodeURIComponent(selected.version ?? '')}`),
  })
  const localDetail = useQuery({
    queryKey: ['dataset-detail', local?.id, local?.version],
    enabled: Boolean(local),
    queryFn: () => get<Detail>('/datasets/local-daily?version=qfq'),
  })

  return <div className={styles.workspace}>
    <div className={styles.pageHeading}>
      <PageHeader title="数据" actions={<div className={styles.import}>
        <DataImport onSelect={selectVersion} />
        <MarketUpdate onOpen={() => {
          if (local) setParams({ dataset: local.id, version: local.version ?? '' }, { replace: true })
        }} />
      </div>} />
      {selected && <Panel className={styles.selectors} aria-label="数据视图选择">
        <label><span><Database size={14} aria-hidden="true" />数据集</span>
          <select value={selected.id} onChange={event => {
            const id = event.target.value
            const next = items.find(item => item.id === id && item.active) ?? items.find(item => item.id === id)
            if (next) selectVersion(id, next.version ?? '')
          }}>
            {datasetIds.map(id => <option key={id} value={id}>{id}</option>)}
          </select>
        </label>
        <label><span><Layers3 size={14} aria-hidden="true" />版本</span>
          <select value={selected.version ?? ''} onChange={event => selectVersion(selected.id, event.target.value)}>
            {datasetVersions.map(item => <option key={item.version ?? ''} value={item.version ?? ''}>
              {item.version ?? '—'}{item.active ? ' · 当前版本' : ''}
            </option>)}
          </select>
        </label>
      </Panel>}
    </div>
    {inventory.isPending && <Panel><Skeleton label="正在读取数据集" /></Panel>}
    {inventory.isError && <Panel><ErrorState title="数据集列表读取失败" onRetry={() => void inventory.refetch()} /></Panel>}
    {inventory.data && !items.length && <Panel><EmptyState title="暂无数据集登记或运行归档" /></Panel>}
    {selected && <>
      <section aria-label="数据集列表" className={styles.cards}>
        {items.map(item => <button type="button" key={`${item.id}/${item.version ?? ''}`}
          className={styles.card} aria-pressed={item === selected}
          onClick={() => selectVersion(item.id, item.version ?? '')}>
          <span className={styles.cardHeader}><strong>{item.id}</strong><span className={styles.tag}>{sourceText(item.source)}{item.scope === 'mixed' && ' · 混合范围'}{item.scope === 'manifest_only' && ' · 仅清单'}{item.active && ' · 当前版本'}</span></span>
          <span className={styles.note}>版本 {item.version ?? '—'}{item.scope !== 'catalog' && ` · 截至 ${item.as_of ?? '—'}`}
            {item.scope === 'catalog' && localDetail.data?.frequency && ` · ${frequencyText(localDetail.data.frequency)}`}
            {item === selected && item.scope !== 'catalog' && detail.data?.frequency && ` · ${frequencyText(detail.data.frequency)}`}
          </span>
          <span className={styles.cardStats}>{item.scope !== 'catalog' && `${countText(item.rows, item.rows_range)} 行 · `}{countText(item.symbols, item.symbols_range)} 标的 · {item.run_count} 运行</span>
          <span className={styles.note}>质量 {item.quality === 'unknown' && item.scope !== 'catalog' ? '见详情' : qualityText(item.quality)}{item.scope === 'manifest_only' && ' · 数据文件不可用'}{item.source === 'derived_from_runs' && ' · 行数和标的数来自运行样本'}</span>
          {item.scope === 'catalog' && <span className={styles.cardCoverage}>{localDetail.data ? <LocalCoverage item={localDetail.data} /> :
            <span className={styles.note}>{localDetail.isError ? '覆盖读取失败' : '正在读取最新日覆盖…'}</span>}</span>}
        </button>)}
      </section>
      {detail.isPending && <Panel><Skeleton label="正在读取版本详情" /></Panel>}
      {detail.isError && <Panel><ErrorState title="版本详情读取失败" onRetry={() => void detail.refetch()} /></Panel>}
      {detail.data && <>
        {detail.data.scope === 'catalog' ? <div className={styles.catalogLayout}><CoverageClassification detail={detail.data} /><LocalCatalog detail={detail.data} /></div> :
          detail.data.source_kind === 'web_upload' ? <ImportedVersion detail={detail.data} onSelect={selectVersion} /> :
          detail.data.scope !== 'manifest_only' && <Coverage detail={detail.data} />}
        <DatasetDetail detail={detail.data} />
      </>}
    </>}
  </div>
}
