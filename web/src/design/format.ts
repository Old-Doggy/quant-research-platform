const number = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 2 })
const integer = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 0 })
const amount = new Intl.NumberFormat('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const shortDate = new Intl.DateTimeFormat('zh-CN', {
  year: 'numeric', month: 'numeric', day: 'numeric', timeZone: 'UTC',
})

export function formatMetric(value: number | null | undefined, format: string) {
  if (value == null || !Number.isFinite(value)) return '—'
  switch (format) {
    case 'percent': return `${(value * 100).toFixed(2)}%`
    case 'ratio': return value.toFixed(2)
    case 'ratio3': return value.toFixed(3)
    case 'money': return `${amount.format(value)} 元`
    case 'int': return integer.format(value)
    case 'multiple': return `${value.toFixed(2)}×`
    default: return number.format(value)
  }
}

export function formatDate(value: string | null | undefined, style: 'iso' | 'short' = 'iso') {
  if (!value) return '—'
  const source = /^\d{8}$/.test(value) ? value.replace(/^(\d{4})(\d{2})(\d{2})$/, '$1-$2-$3') : value
  const parsed = new Date(source)
  if (Number.isNaN(parsed.getTime())) return '—'
  return style === 'short' ? shortDate.format(parsed) : parsed.toISOString().slice(0, 10)
}
