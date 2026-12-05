import { useId, useRef, useState } from 'react'
import type { RefObject } from 'react'
import * as Dialog from '@radix-ui/react-dialog'
import { useNavigate } from 'react-router-dom'
import { ArrowRight, X } from 'lucide-react'
import { useLocalSymbols, useRecentRuns } from '../app/api'
import { IconButton } from './ui/Button'
import { SearchInput } from './ui/SearchInput'
import styles from './Shell.module.css'

export const searchShortcut = /Mac|iPhone|iPad/.test(navigator.platform) ? '⌘ K' : 'Ctrl K'
type Entry = readonly [path: string, label: string, ...icons: unknown[]]
type Result = { path: string; label: string; detail: string }

export function CommandPalette({ open, onOpenChange, trigger, entries }: {
  open: boolean
  onOpenChange: (open: boolean) => void
  trigger: RefObject<HTMLButtonElement | null>
  entries: readonly Entry[]
}) {
  const navigated = useRef(false)
  const panel = useRef<HTMLDivElement>(null)
  const navigate = useNavigate()

  return <Dialog.Root open={open} onOpenChange={onOpenChange}>
    <Dialog.Portal>
      <Dialog.Overlay className={styles.overlay} />
      <Dialog.Content ref={panel} className={styles.palette} onOpenAutoFocus={event => {
        const search = panel.current?.querySelector<HTMLInputElement>('input')
        if (search) {
          event.preventDefault()
          search.focus({ preventScroll: true })
        }
      }} onCloseAutoFocus={event => {
        event.preventDefault()
        if (!navigated.current) trigger.current?.focus({ preventScroll: true })
        navigated.current = false
      }}>
        <div className={styles.drawerHeader}>
          <Dialog.Title>全局搜索</Dialog.Title>
          <Dialog.Close asChild><IconButton label="关闭搜索" variant="ghost"><X size={18} aria-hidden="true" /></IconButton></Dialog.Close>
        </div>
        <Dialog.Description className="sr-only">搜索页面、最近运行和本地标的。用方向键选择，回车打开。</Dialog.Description>
        <PaletteResults entries={entries} onSelect={path => {
          navigated.current = true
          onOpenChange(false)
          navigate(path)
        }} />
      </Dialog.Content>
    </Dialog.Portal>
  </Dialog.Root>
}

function PaletteResults({ entries, onSelect }: { entries: readonly Entry[]; onSelect: (path: string) => void }) {
  const [query, setQuery] = useState('')
  const [selected, setSelected] = useState<string>()
  const listId = useId()
  const recent = useRecentRuns(12)
  const symbols = useLocalSymbols('/watch/symbols', query)
  const term = query.trim().toLowerCase()
  const pages = entries.filter(([path, label]) => `${path} ${label}`.toLowerCase().includes(term))
  const runs = recent.data?.items.filter(run => `${run.title} ${run.run_id}`.toLowerCase().includes(term)) ?? []
  const results: Result[] = [
    ...pages.map(([path, label]) => ({ path, label, detail: '页面' })),
    ...runs.slice(0, term ? 8 : 4).map(run => ({
      path: `/runs/${encodeURIComponent(run.run_id)}`, label: run.title, detail: run.run_id,
    })),
    ...(symbols.data?.items.slice(0, 8) ?? []).map(symbol => ({
      path: `/watch?${new URLSearchParams({ symbol, source: 'local' })}`, label: symbol, detail: '本地标的',
    })),
  ]
  const index = Math.max(0, results.findIndex(item => item.path === selected))
  function move(next: number) {
    setSelected(results[next].path)
    document.getElementById(`${listId}-${next}`)?.scrollIntoView({ block: 'nearest' })
  }
  return <>
    <SearchInput value={query} onChange={value => { setQuery(value); setSelected(undefined) }} label="搜索页面、运行或标的"
      shortcut={searchShortcut} role="combobox" aria-expanded={true} aria-controls={listId}
      aria-activedescendant={results.length ? `${listId}-${index}` : undefined}
      onKeyDown={event => {
        if (event.nativeEvent.isComposing || !results.length) return
        if (event.key === 'Enter') { event.preventDefault(); onSelect(results[index].path) }
        if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
          event.preventDefault()
          move((index + (event.key === 'ArrowDown' ? 1 : results.length - 1)) % results.length)
        }
      }} />
    <ul className={styles.results} id={listId} role="listbox" aria-label="搜索结果">
      {results.map((item, i) => <li key={item.path} id={`${listId}-${i}`} role="option" aria-selected={i === index}
        onMouseDown={event => event.preventDefault()} onClick={() => onSelect(item.path)}>
        <span><strong>{item.label}</strong><small>{item.detail}</small></span><ArrowRight size={14} aria-hidden="true" />
      </li>)}
    </ul>
    {!results.length && <p className={styles.searchState} role="status">
      {recent.isLoading || symbols.isFetching ? '正在搜索…' :
        recent.isError || symbols.isError ? '搜索数据暂不可用' : '没有匹配项'}
    </p>}
  </>
}
