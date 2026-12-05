import type { ComponentPropsWithoutRef } from 'react'
import styles from './ui.module.css'

export function Panel({ className, ...props }: ComponentPropsWithoutRef<'section'>) {
  return <section {...props} className={[styles.panel, className].filter(Boolean).join(' ')} />
}
