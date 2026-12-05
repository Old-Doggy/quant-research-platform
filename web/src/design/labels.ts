export const runStatus = {
  succeeded: '已完成', failed: '失败', running: '运行中', queued: '等待中',
  stale: '已过期', draft: '草案', skipped: '已跳过', cancelled: '已取消',
} as const
export const side = { BUY: '买入', SELL: '卖出' } as const
export const orderStatus = {
  PLANNED: '待提交', SUBMITTED: '已提交', FILLED: '已成交', REJECTED: '已拒绝',
  PARTIAL: '部分成交', PARTIALLY_FILLED: '部分成交', CANCELLED: '已撤销', EXPIRED: '已过期',
} as const
export const quality = { ok: '通过', warning: '需复核', unknown: '未记录', failed: '不通过' } as const
export const stage = {
  dataset: '数据', factor: '因子', strategy: '策略', portfolio: '组合',
  experiment: '实验', showcase: '作品',
} as const
export const freshness = { full: '完整覆盖', partial: '局部更新', unknown: '未记录', empty: '暂无行情' } as const
