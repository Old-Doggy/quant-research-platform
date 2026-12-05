import { useRuns } from '../../app/api'
import { RunLibrary } from '../../components/RunLibrary'

export function StrategyList() {
  const runs = useRuns('strategy', true)

  return <RunLibrary kind="strategy" title="策略" description="查看和比较已归档的策略研究。"
    runs={runs.data?.items} includeMetrics loading={runs.isLoading} failed={runs.isError}
    onRetry={() => void runs.refetch()} />
}
