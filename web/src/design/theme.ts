import { useSyncExternalStore } from 'react'

export type Theme = 'light' | 'dark'
const storageKey = 'quant.theme'

export function getTheme(): Theme {
  return document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light'
}

export function applyTheme(theme: Theme) {
  document.documentElement.dataset.theme = theme
}

export function setTheme(theme: Theme) {
  try { localStorage.setItem(storageKey, theme) } catch { /* Persist when storage is available. */ }
  applyTheme(theme)
}

function subscribe(listener: () => void) {
  const observer = new MutationObserver(listener)
  observer.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] })
  const sync = (event: StorageEvent) => {
    if (event.key === storageKey || event.key === null) {
      applyTheme(event.newValue === 'dark' ? 'dark' : 'light')
    }
  }
  window.addEventListener('storage', sync)
  return () => {
    observer.disconnect()
    window.removeEventListener('storage', sync)
  }
}

export function useTheme() {
  return useSyncExternalStore(subscribe, getTheme)
}
