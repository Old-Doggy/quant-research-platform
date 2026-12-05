import { useRef } from 'react'
import type { ReactNode, RefObject } from 'react'
import * as Dialog from '@radix-ui/react-dialog'
import styles from './Result.module.css'

export function Drawer({ title, description, onClose, returnFocusTo, returnFocusIndex, returnFocusScope, children }: {
  title: string | null
  description: string
  onClose: () => void
  returnFocusTo?: HTMLElement | null
  returnFocusIndex?: number | null
  returnFocusScope?: RefObject<HTMLDivElement | null>
  children: ReactNode
}) {
  const trigger = useRef<HTMLElement | null>(null)
  return <Dialog.Root open={title !== null} onOpenChange={open => { if (!open) onClose() }}>
    <Dialog.Portal>
      <Dialog.Overlay className={styles.overlay} />
      <Dialog.Content className={styles.drawer}
        onOpenAutoFocus={() => {
          const active = document.activeElement
          trigger.current = returnFocusIndex == null
            ? returnFocusTo ?? (active instanceof HTMLElement ? active : null)
            : null
        }}
        onCloseAutoFocus={event => {
          event.preventDefault()
          const index = returnFocusIndex ?? null
          const restore = trigger.current ?? returnFocusTo ?? null
          trigger.current = null
          if (index !== null) {
            requestAnimationFrame(() => {
              const panel = returnFocusScope?.current?.querySelector('[role="tabpanel"][data-state="active"]')
              const row = panel?.querySelector<HTMLElement>(`[data-row-index="${index}"]`)
              const target = row ?? panel?.querySelector<HTMLElement>('tbody tr')
              target?.focus({ preventScroll: true })
            })
            return
          }
          // Radix runs this after unmount. Keep focus if the user has already moved it.
          const active = document.activeElement
          if (restore?.isConnected && (!active?.isConnected || active === document.body)) {
            restore.focus({ preventScroll: true })
          }
        }}>
        <div className={styles.drawerHeader}>
          <Dialog.Title>{title}</Dialog.Title>
          <Dialog.Close aria-label="关闭">✕</Dialog.Close>
        </div>
        <Dialog.Description>{description}</Dialog.Description>
        {children}
      </Dialog.Content>
    </Dialog.Portal>
  </Dialog.Root>
}

export function Provenance({ data }: { data: Record<string, unknown> }) {
  return <pre>{JSON.stringify(data, null, 2)}</pre>
}
