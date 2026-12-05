import { useRuns } from '../../app/api'
import { RunLibrary } from '../../components/RunLibrary'

export function FactorList() {
  const runs = useRuns('factor')

  return <RunLibrary kind="factor" title="因子" description="查看和比较已归档的因子研究。"
    runs={runs.data?.items} loading={runs.isLoading} failed={runs.isError}
    onRetry={() => void runs.refetch()} />
}
