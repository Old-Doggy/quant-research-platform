import type { ReactNode } from 'react'
import * as RadixTabs from '@radix-ui/react-tabs'
import styles from './ui.module.css'

type Tab = { id: string; label: string; content: ReactNode; disabled?: boolean }
type TabItems = [Tab] | [Tab, Tab] | [Tab, Tab, Tab] | [Tab, Tab, Tab, Tab]

export function Tabs({ label, items, defaultValue }: { label: string; items: TabItems; defaultValue?: string }) {
  return <RadixTabs.Root defaultValue={defaultValue ?? items.find(item => !item.disabled)?.id}>
    <RadixTabs.List aria-label={label} className={styles.tabs}>
      {items.map(item => <RadixTabs.Trigger className={styles.button} data-variant="ghost" key={item.id}
        value={item.id} disabled={item.disabled}>{item.label}</RadixTabs.Trigger>)}
    </RadixTabs.List>
    {items.map(item => <RadixTabs.Content className={styles.tabContent} key={item.id} value={item.id}>
      {item.content}
    </RadixTabs.Content>)}
  </RadixTabs.Root>
}
