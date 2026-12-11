import { formatMetric } from '../../design/formatMetric'

export const stageLabels: Record<string, string> = {
  dataset: '数据', factor: '因子', strategy: '策略', portfolio: '组合', experiment: '实验', showcase: '作品',
}
export const statusLabels: Record<string, string> = {
  blocked: '不可引用', ready: '已就绪', missing: '待开始', stale: '已过期', failed: '失败', running: '运行中',
  succeeded: '已完成', draft: '草案', skipped: '已跳过',
}
export const runUrl = (id: string) => `/runs/${encodeURIComponent(id)}`
export const threadUrl = (id: string) => `/threads/${encodeURIComponent(id)}`

export function displayDate(value: string) {
  return new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai', dateStyle: 'short', timeStyle: 'short',
  }).format(new Date(value))
}

export function headlineValue(value: number | null, format: string) {
  return format === 'ratio3' && value != null ? value.toFixed(3) : formatMetric(value, format)
}
