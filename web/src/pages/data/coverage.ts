import type { DailyCoverage } from '../../app/api'

export const formatCoverage = (latest: number, total: number, ratio: number) =>
  `${latest.toLocaleString('zh-CN')}/${total.toLocaleString('zh-CN')}（${(ratio * 100).toFixed(2)}%）`

export const reasonNames = { delisted: '退市', suspended: '暂停上市', no_upstream: '目标日无上游行情' }
export const count = (value?: number | null) => value == null ? '—' : value.toLocaleString('zh-CN')

export function eligibleText(item: Partial<DailyCoverage>) {
  if (item.eligible_count == null) return '有效覆盖待审计'
  const reasons = Object.entries(reasonNames).filter(([key]) => item.reasons?.[key])
    .map(([key, label]) => `${label} ${count(item.reasons?.[key])}`)
  return `有效覆盖 ${count(item.eligible_current_count)}/${count(item.eligible_count)} · 排除 ${count(item.excluded_count)}${reasons.length ? `（${reasons.join('、')}）` : ''}`
}
