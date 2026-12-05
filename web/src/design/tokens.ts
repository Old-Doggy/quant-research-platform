import css from './tokens.css?raw'
import type { Theme } from './theme'

const colorFields = {
  up: 'up', down: 'down', primary: 'primary', benchmark: 'benchmark',
  warning: 'warning', danger: 'danger', text: 'text', textSecondary: 'muted',
  textMuted: 'faint', background: 'bg', surface: 'surface', border: 'border',
} as const

export type ColorToken = keyof typeof colorFields

export function readColor(token: ColorToken, theme: Theme = 'light') {
  const fallback = css.slice(0, css.indexOf('}'))
  const block = theme === 'dark' ? css.split('html[data-theme="dark"] {')[1]?.split('}')[0] : fallback
  const pattern = new RegExp(`--${colorFields[token]}:\\s*(#[0-9A-Fa-f]{6})\\s*;`)
  const color = block?.match(pattern)?.[1] ?? fallback.match(pattern)?.[1]
  if (!color) throw new Error(`Missing color token: ${token}`)
  return color
}

// Existing chart callers require resolved light hex colors until their theme migration.
export const tokens = Object.freeze(Object.fromEntries(
  (Object.keys(colorFields) as ColorToken[]).map(key => [key, readColor(key)]),
) as Record<ColorToken, string>)
