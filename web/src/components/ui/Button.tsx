import type { ComponentPropsWithRef } from 'react'
import * as Tooltip from '@radix-ui/react-tooltip'
import styles from './ui.module.css'

type ButtonProps = ComponentPropsWithRef<'button'> & {
  variant?: 'primary' | 'secondary' | 'ghost' | 'danger'
}

export function Button({ variant = 'secondary', type = 'button', className, ...props }: ButtonProps) {
  return <button {...props} type={type} data-variant={variant}
    className={[styles.button, className].filter(Boolean).join(' ')} />
}

export function IconButton({ label, className, ...props }: Omit<ButtonProps, 'aria-label'> & { label: string }) {
  return <Tooltip.Provider delayDuration={250}>
    <Tooltip.Root>
      <Tooltip.Trigger asChild>
        <Button {...props} aria-label={label} className={[styles.iconButton, className].filter(Boolean).join(' ')} />
      </Tooltip.Trigger>
      <Tooltip.Portal>
        <Tooltip.Content sideOffset={6} className={styles.tooltip}>{label}</Tooltip.Content>
      </Tooltip.Portal>
    </Tooltip.Root>
  </Tooltip.Provider>
}
