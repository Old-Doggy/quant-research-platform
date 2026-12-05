import { useRef } from 'react'
import type { ComponentPropsWithoutRef } from 'react'
import { Search, X } from 'lucide-react'
import { IconButton } from './Button'
import styles from './ui.module.css'

type Props = Omit<ComponentPropsWithoutRef<'input'>, 'value' | 'onChange' | 'aria-label' | 'type'> & {
  value: string
  onChange: (value: string) => void
  label: string
  shortcut?: string
}

export function SearchInput({ value, onChange, label, shortcut, ...props }: Props) {
  const input = useRef<HTMLInputElement>(null)
  return <div className={styles.searchInput}>
    <Search size={16} aria-hidden="true" />
    <input {...props} ref={input} aria-label={label} value={value} spellCheck={false}
      autoComplete="off" onChange={event => onChange(event.target.value)} />
    {value && <IconButton label="清除搜索" variant="ghost" onClick={() => {
      onChange('')
      input.current?.focus()
    }}><X size={16} aria-hidden="true" /></IconButton>}
    {shortcut && <kbd className={styles.shortcut}>{shortcut}</kbd>}
  </div>
}
