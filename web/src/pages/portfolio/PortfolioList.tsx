import { useRuns } from '../../app/api'
import { RunLibrary } from '../../components/RunLibrary'

export function PortfolioList() {
  const runs = useRuns('portfolio')

  return <RunLibrary kind="portfolio" title="组合" description="查看和比较已归档的组合研究。"
    runs={runs.data?.items} loading={runs.isLoading} failed={runs.isError}
    onRetry={() => void runs.refetch()} />
}
