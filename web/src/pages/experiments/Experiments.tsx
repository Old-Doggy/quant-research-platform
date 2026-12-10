import { useState, type ReactNode } from 'react'
import { ArrowUpRight } from 'lucide-react'
import { Button } from '../../components/ui/Button'
import { PageHeader } from '../../components/ui/PageHeader'
import { Panel } from '../../components/ui/Panel'
import { SearchInput } from '../../components/ui/SearchInput'
import { EmptyState, ErrorState, Skeleton } from '../../components/ui/States'
import { Link, useSearchParams } from 'react-router-dom'
import { useComparison, useRuns } from '../../app/api'
import { Chart } from '../run/ResultContent'
import { formatMetric } from '../../design/formatMetric'
import { displayDate, runUrl } from '../threads/threadDisplay'
import styles from './Experiments.module.css'

const parameterLabels: Record<string, string> = {
  fast_window: '快线', slow_window: '慢线', transaction_cost: '单边费率',
  factor_id: '因子', label_horizon_sessions: '标签交易日', quantiles: '分组数',
  min_assets_per_date: '最小有效截面', max_missing_ratio: '最大缺失比例',
  strategy_key: '策略', top_k: '选股数', rebalance_frequency: '调仓频率',
  cash_weight: '现金权重', lot_size: '每手股数', policy_id: '成交时点',
  commission_bps: '单边费率（bp）', slippage_bps: '滑点（bp）',
}
const kindLabels = { strategy: '策略', factor: '因子', portfolio: '组合' }
type Kind = keyof typeof kindLabels
const factorExamples = ['run-real-factor-30', 'run-real-factor-30-vol']

function ExperimentTable({ label, children }: { label: string; children: ReactNode }) {
  return <>
    <p className={styles.scrollHint}>左右滑动查看完整表格</p>
    <div className={styles.table} role="region" tabIndex={0} aria-label={label}>
      {children}
    </div>
  </>
}

export function Experiments() {
  const [search, setSearch] = useSearchParams()
  const kind = search.get('kind')
  const active: Kind = kind === 'factor' || kind === 'portfolio' ? kind : 'strategy'
  const runs = useRuns(active, active === 'strategy')
  const runIds = search.get('runs')
  const examplesAvailable = active === 'factor' && factorExamples.every(id =>
    runs.data?.items.some(run => run.run_id === id))
  const submitted = runIds === null && examplesAvailable ? factorExamples
    : [...new Set((runIds ?? '').split(',').filter(Boolean))].slice(0, 4)
  return <ExperimentComparison key={`${active}:${submitted.join(',')}`} kind={active} submitted={submitted}
    runs={runs} setSearch={setSearch} />
}

function ExperimentComparison({ kind, submitted, runs, setSearch }: {
  kind: Kind; submitted: string[]; runs: ReturnType<typeof useRuns>
  setSearch: (params: Record<string, string>) => void
}) {
  const [selected, setSelected] = useState(submitted)
  const [rank, setRank] = useState(false)
  const [query, setQuery] = useState('')
  const [sort, setSort] = useState('recent')
  const comparison = useComparison(submitted, kind)
  const view = comparison.data
  const seriesLabels = (view?.figure.layout.meta as {series_labels?: string[]} | undefined)?.series_labels
  const label = kindLabels[kind]
  const chartTitle = kind === 'factor' ? 'IC 时序' : '净值曲线'
  const searchText = query.trim().toLowerCase()
  const items = runs.data?.items.filter(run => !searchText ||
    run.title.toLowerCase().includes(searchText) || run.run_id.toLowerCase().includes(searchText)) ?? []
  if (sort === 'oldest') items.sort((a, b) => Date.parse(a.created_at) - Date.parse(b.created_at))
  if (sort === 'title') items.sort((a, b) => a.title.localeCompare(b.title, 'zh-CN'))
  const order = view?.runs.map((_, index) => index) ?? []
  const returns = view?.metrics.find(metric => metric.key === (kind === 'factor' ? 'ic_mean' : 'total_return'))?.values
  if (rank && view?.comparability.ranking_allowed && returns) {
    order.sort((a, b) => (returns[b] ?? -Infinity) - (returns[a] ?? -Infinity))
  }

  return <div className={styles.workspace}>
    <div className={styles.pageHeading}><PageHeader title="实验" /></div>
    <Panel aria-label={`选择${label}运行`}>
      <div className={styles.sectionHeader}>
        <div><h2>选择{label}运行</h2><p className={styles.note}>选择 2–4 次运行进行比较。</p></div>
        <div className={styles.actions}>
          <span className={styles.note} aria-live="polite">已选 {selected.length} 项</span>
          <Button variant="primary" disabled={selected.length < 2} onClick={() => {
            setRank(false)
            setSearch({ ...(kind === 'strategy' ? {} : { kind }), runs: selected.join(',') })
          }}>对比</Button>
        </div>
      </div>
      <div className={styles.filters}>
        <label>运行类型 <select value={kind} onChange={event => setSearch({ kind: event.target.value })}>
          {Object.entries(kindLabels).map(([key, name]) => <option value={key} key={key}>{name}</option>)}
        </select></label>
        <div className={styles.search}><SearchInput label="搜索运行" placeholder="搜索标题或运行编号" value={query} onChange={setQuery} /></div>
        <label>排序 <select value={sort} onChange={event => setSort(event.target.value)}>
          <option value="recent">最近运行</option><option value="oldest">最早运行</option><option value="title">标题</option>
        </select></label>
      </div>
      {runs.isLoading && <Skeleton label={`正在读取${label}运行`} />}
      {runs.isError && <ErrorState title={`${label}运行读取失败`} onRetry={() => void runs.refetch()} />}
      {runs.data && !items.length && <EmptyState title={runs.data.items.length ? '没有匹配的运行' : `暂无${label}运行`} />}
      {items.length > 0 && <ExperimentTable label={`${label}运行表`}>
        <table className={styles.runTable}><thead><tr>
          <th scope="col">选择</th><th>运行</th><th>时间</th>{kind === 'strategy' && <><th>收益</th><th>回撤</th><th>夏普</th></>}
        </tr></thead><tbody>{items.map(run => <tr key={run.run_id} data-selected={selected.includes(run.run_id)}>
          <td><input type="checkbox" aria-label={`选择 ${run.run_id}`} checked={selected.includes(run.run_id)}
            disabled={selected.length >= 4 && !selected.includes(run.run_id)}
            onChange={event => setSelected(event.target.checked ? [...selected, run.run_id] : selected.filter(id => id !== run.run_id))} /></td>
          <td><Link className={styles.runLink} to={runUrl(run.run_id)}><strong>{run.title}</strong><ArrowUpRight size={14} aria-hidden="true" /><small>{run.run_id}</small></Link></td>
          <td>{displayDate(run.created_at)}</td>
          {kind === 'strategy' && <><td>{formatMetric(run.comparison_metrics?.total_return ?? null, 'percent')}</td>
          <td>{formatMetric(run.comparison_metrics?.max_drawdown ?? null, 'percent')}</td>
          <td>{formatMetric(run.comparison_metrics?.sharpe ?? null, 'ratio')}</td></>}
        </tr>)}</tbody></table>
      </ExperimentTable>}
    </Panel>
    {comparison.isLoading && <Panel><Skeleton shape="chart" label="正在对比" /></Panel>}
    {comparison.isError && <Panel><ErrorState title="对比加载失败，请检查选择的运行"
      onRetry={() => void comparison.refetch()} /></Panel>}
    {submitted.length < 2 && !view && <Panel aria-label="对比结果"><EmptyState title="等待对比"
      description="选择至少两条运行，查看可比性、叠加曲线和差异。" /></Panel>}
    {view && <>
      <Panel aria-label="可比性">
        <div className={styles.sectionHeader}>
          <div className={styles.actions}>
            <h2>可比性</h2>
            <p className={styles.comparability} data-comparable={view.comparability.ranking_allowed}>
              {view.comparability.ranking_allowed ? '✓ 可比' : '⚠ 不可比'}
            </p>
          </div>
          <Button disabled={!view.comparability.ranking_allowed || !returns?.some(value => value != null)}
            aria-pressed={rank} onClick={() => setRank(value => !value)}>{kind === 'factor' ? '按 IC 均值排名' : '按收益排名'}</Button>
        </div>
        {view.comparability.differences.length > 0 && <ul className={styles.differences}>
          {view.comparability.differences.map(item => <li key={item.field}><strong>{item.field}</strong> · {item.reason}</li>)}
        </ul>}
      </Panel>
      <Panel aria-label={chartTitle}>
        <h2>{chartTitle}</h2>
        <p className={styles.note}>{view.curves.some(curve => curve.downsample) ? '日期对齐后统一降采样，缺口保留。' : '按日期对齐，缺口保留。'}</p>
        <Chart figure={view.figure} height={380} fitContainer />
        {Array.isArray(seriesLabels) && <details className={styles.seriesNames}>
          <summary>查看完整曲线名称</summary>
          <ol>{seriesLabels.map((label, index) =>
            <li key={index}>{label}</li>,
          )}</ol>
        </details>}
      </Panel>
      <div className={styles.results}>
        <Panel aria-label="指标差异">
          <h2>指标差异</h2>
          <ExperimentTable label="指标差异表">
            <table><thead><tr><th>指标</th>{order.map(i => <th key={i}>{view.runs[i].title}</th>)}</tr></thead>
              <tbody>{view.metrics.map(metric => <tr key={metric.key}><th scope="row">{metric.label}</th>
                {order.map(i => <td key={i}>{metric.format === 'multiple' && metric.values[i] != null
                  ? `${metric.values[i]?.toFixed(2)}×` : formatMetric(metric.values[i], metric.format)}</td>)}
              </tr>)}</tbody></table>
          </ExperimentTable>
        </Panel>
        <Panel aria-label="参数差异">
          <h2>参数差异</h2>
          {view.params_diff.length ? <ExperimentTable label="参数差异表">
            <table><thead><tr><th>参数</th>{order.map(i => <th key={i}>{view.runs[i].title}</th>)}</tr></thead>
              <tbody>{view.params_diff.map(item => <tr key={item.key}><th scope="row">{parameterLabels[item.key] ?? item.key}</th>
                {order.map(i => <td key={i}>{item.values[i] == null ? '—' : JSON.stringify(item.values[i])}</td>)}
              </tr>)}</tbody></table></ExperimentTable> : <p className={styles.note}>没有参数差异。</p>}
        </Panel>
      </div>
    </>}
  </div>
}
