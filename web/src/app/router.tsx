import { lazy, Suspense, useEffect, useRef } from 'react'
import { Routes, Route, Navigate, Link, useLocation, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { type Dataset, get, useDatasets, useRunView, useThread } from './api'
import { AppShell } from '../components/AppShell'
import { mainId, workspaceLinks } from '../components/navigation'
import { formatDate } from '../design/format'
import { StrategyList } from '../pages/strategy/StrategyList'
import { FactorList } from '../pages/factors/FactorList'
import { PortfolioList } from '../pages/portfolio/PortfolioList'
import { Overview } from '../pages/overview/Overview'
import { ThreadResult } from '../pages/threads/ThreadResult'
import { Data } from '../pages/data/Data'
import { loadRunResult } from './runPrefetch'
import { watchRequest } from '../pages/watch/market'

const RunResult = lazy(() => loadRunResult().then(module => ({default: module.RunResult})))
const Watch = lazy(() => import('../pages/watch/Watch').then(module => ({default: module.Watch})))
const Experiments = lazy(() => import('../pages/experiments/Experiments').then(module => ({default: module.Experiments})))
const Report = lazy(() => import('../pages/reports/Report').then(module => ({default: module.Report})))
const Showcase = lazy(() => import('../pages/showcase/Showcase').then(module => ({default: module.Showcase})))

function RunResultRoute() {
  const { runId = '' } = useParams()
  const query = useRunView(runId)
  return <Suspense fallback={<p role="status">正在加载结果图表…</p>}>
    <RunResult runId={runId} view={query.data} isLoading={query.isLoading} />
  </Suspense>
}

function ShellRoute() {
  const { pathname, search } = useLocation()
  const [section, segment] = pathname.split('/').slice(1)
  const id = segment ? decodeURIComponent(segment) : undefined
  const params = new URLSearchParams(search)
  const runId = section === 'runs' || section === 'reports' ? id : undefined
  const run = useRunView(runId ?? '').data
  const thread = useThread(section === 'threads' ? id ?? '' : '').data
  const label = workspaceLinks.find(([path]) => path === `/${section}`)?.[1] ??
    ({ runs: '运行结果', reports: '研究报告', threads: '研究线' } as Record<string, string>)[section] ?? '总控台'
  const inventory = useDatasets().data?.items ?? []
  const requested = params.get('dataset')
  const version = params.get('version')
  const overviewDataset = inventory.find(item => item.scope === 'catalog') ?? inventory.find(item => item.id === 'seeded-demo')
  const selected = inventory.find(item => item.id === requested && item.version === version)
    ?? inventory.find(item => item.id === requested && item.active)
    ?? inventory.find(item => item.id === 'seeded-demo' && item.version === 'v001') ?? inventory[0]
  const activeDataset = section === 'data' ? selected : overviewDataset
  const localDetail = useQuery({
    queryKey: ['dataset-detail', activeDataset?.id, activeDataset?.version],
    enabled: false,
    queryFn: () => get<Dataset & { latest_date?: string }>('/datasets/local-daily?version=qfq'),
  }).data
  const watch = watchRequest(params)
  const watchData = useQuery({ ...watch.queryOptions, enabled: false }).data
  const isWatch = section === 'watch'
  const dataset = run?.context.dataset_id ?? thread?.dataset.dataset_id ??
    (isWatch ? watchData?.context.dataset_id ?? watch.dataset : !id ? activeDataset?.id : undefined)
  const asOf = run?.context.as_of ?? thread?.dataset.as_of ??
    (isWatch ? watchData?.quote.date : section === 'data' ? localDetail?.latest_date ?? selected?.as_of : undefined)
  const object = run?.title ?? thread?.title ?? (isWatch ? watch.symbol : section === 'data' ? selected?.id : id)
  const previousPath = useRef(pathname)
  useEffect(() => {
    document.title = [object && object !== label ? object : null, label, '量化研究工作台'].filter(Boolean).join(' · ')
  }, [label, object])
  useEffect(() => {
    if (previousPath.current === pathname) return
    previousPath.current = pathname
    window.scrollTo(0, 0)
    document.getElementById(mainId)?.focus({ preventScroll: true })
  }, [pathname])

  return <AppShell context={{
    label, object, dataset: typeof dataset === 'string' ? dataset : undefined,
    asOf: typeof asOf === 'string' && asOf ? formatDate(asOf) : undefined,
    actions: runId && section === 'reports' ? <Link to={`/runs/${encodeURIComponent(runId)}`}>查看运行</Link> : undefined,
  }} />
}

export function App() {
  return <Routes><Route element={<ShellRoute />}>
    <Route index element={<Navigate to="/overview" replace />} />
    <Route path="overview" element={<Overview />} />
    <Route path="watch" element={<Watch />} />
    <Route path="factors" element={<FactorList />} />
    <Route path="strategy" element={<StrategyList />} />
    <Route path="portfolio" element={<PortfolioList />} />
    <Route path="data" element={<Data />} />
    <Route path="experiments" element={<Experiments />} />
    <Route path="showcase/:projectId?" element={<Showcase />} />
    <Route path="threads/:threadId" element={<ThreadResult />} />
    <Route path="reports/:runId" element={<Report />} />
    <Route path="runs/:runId" element={<RunResultRoute />} />
  </Route></Routes>
}
