import { orderStatus, quality, runStatus, side } from '../../design/labels'

const detailStatus: Record<string, string> = { ...runStatus, ...orderStatus, ...quality }

export function recordValue(key: string, value: unknown): unknown {
  if (typeof value !== 'string') return value
  if (key === 'side') return side[value.toUpperCase() as keyof typeof side] ??
    (value.toLowerCase() === 'unknown' ? quality.unknown : value)
  if (key === 'status' || key === 'quality') return detailStatus[value] ?? quality[value.toLowerCase() as keyof typeof quality] ?? value
  return value
}

export function displayRecord(row: Record<string, unknown>) {
  return Object.fromEntries(Object.entries(row).map(([key, value]) => [key, recordValue(key, value)]))
}
