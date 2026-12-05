import type { View } from '../../app/api'
import { FactorResult } from './FactorResult'
import { PortfolioResult } from './PortfolioResult'
import { StrategyResult } from './StrategyResult'

export function RunResult({ runId, view, isLoading }: { runId: string; view?: View; isLoading: boolean }) {
  if (isLoading) return <p>加载中…</p>
  if (!view) return <p role="alert">结果加载失败，请检查运行记录。</p>

  switch (view.run.kind) {
    case 'strategy':
      return <StrategyResult key={runId} view={view} />
    case 'factor':
      return <FactorResult key={runId} view={view} />
    case 'portfolio':
      return <PortfolioResult key={runId} view={view} />
    default:
      return <p role="alert">此运行类型暂不支持结果页。</p>
  }
}
