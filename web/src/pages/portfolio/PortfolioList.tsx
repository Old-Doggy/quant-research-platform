import { useQuery } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router-dom'
import { get, useRuns } from '../../app/api'
import { RunLibrary } from '../../components/RunLibrary'
import { PageHeader } from '../../components/ui/PageHeader'
import { Panel } from '../../components/ui/Panel'
import { ErrorState, Skeleton } from '../../components/ui/States'

type LinkedPortfolios = {
  strategy: { run_id: string; title: string }
  items: { run_id: string; title: string; restriction: string | null }[]
}

function SourcePortfolios({ source }: { source: string }) {
  const query = useQuery({
    queryKey: ['linked-portfolios', source],
    queryFn: () => get<LinkedPortfolios>(`/runs/${encodeURIComponent(source)}/portfolios`),
  })
  return <>
    <PageHeader title="关联组合" description="按已归档的策略来源查询组合。" />
    <Panel aria-label="策略来源与关联组合">
      {query.isPending ? <Skeleton label="正在读取关联组合" /> :
        query.isError ? <ErrorState title="无法读取策略来源" onRetry={() => void query.refetch()} /> : <>
          <h2>来源策略</h2>
          <p><Link to={`/runs/${encodeURIComponent(query.data.strategy.run_id)}`}>{query.data.strategy.title}</Link></p>
          {query.data.items.length ? <ul aria-label="关联的组合归档">
            {query.data.items.map(item => <li key={item.run_id}>
              <Link to={`/runs/${encodeURIComponent(item.run_id)}`}>{item.title}</Link>
              {item.restriction && <p>{item.restriction}</p>}
            </li>)}
          </ul> : <p>此策略暂无已关联的组合归档。</p>}
        </>}
      <p><Link to="/portfolio">查看全部组合</Link></p>
    </Panel>
  </>
}

export function PortfolioList() {
  const [params] = useSearchParams()
  const source = params.get('from_run')
  return source ? <SourcePortfolios source={source} /> : <PortfolioLibrary />
}

function PortfolioLibrary() {
  const runs = useRuns('portfolio')

  return <RunLibrary kind="portfolio" title="组合" description="查看和比较已归档的组合研究。"
    runs={runs.data?.items} loading={runs.isLoading} failed={runs.isError}
    onRetry={() => void runs.refetch()} />
}
