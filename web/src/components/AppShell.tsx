import { Suspense, useEffect, useRef, useState, useSyncExternalStore } from 'react'
import type { ReactNode } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import * as Dialog from '@radix-ui/react-dialog'
import * as Tooltip from '@radix-ui/react-tooltip'
import { Menu, PanelLeftClose, PanelLeftOpen, LayoutDashboard, ChartCandlestick, FlaskConical, LineChart, PieChart, Database, Beaker, FolderOpen, Moon, Search, Sun, X } from 'lucide-react'
import { loadRunResult } from '../app/runPrefetch'
import { setTheme, useTheme } from '../design/theme'
import { Button, IconButton } from './ui/Button'
import { Skeleton } from './ui/States'
import { CommandPalette, searchShortcut } from './CommandPalette'
import styles from './Shell.module.css'

export const workspaceLinks = [
  ['/overview', '总控台', LayoutDashboard], ['/watch', '看盘', ChartCandlestick],
  ['/factors', '因子', FlaskConical], ['/strategy', '策略', LineChart], ['/portfolio', '组合', PieChart],
  ['/data', '数据', Database], ['/experiments', '实验', Beaker], ['/showcase', '作品', FolderOpen],
] as const
const sidebarKey = 'quant.sidebar.collapsed'
const mobile = window.matchMedia('(width < 768px)')
const compact = window.matchMedia('(width < 1024px)')

export function isMobile() { return mobile.matches }

function subscribeViewport(callback: () => void) {
  mobile.addEventListener('change', callback)
  compact.addEventListener('change', callback)
  return () => {
    mobile.removeEventListener('change', callback)
    compact.removeEventListener('change', callback)
  }
}

function viewport() {
  return mobile.matches ? 'mobile' : compact.matches ? 'compact' : 'desktop'
}

export const mainId = 'workbench-main'
type Context = { label: string; object?: string; dataset?: string; asOf?: string; actions?: ReactNode }

export function AppShell({ context }: { context: Context }) {
  const theme = useTheme()
  const location = useLocation()
  const screen = useSyncExternalStore(subscribeViewport, viewport)
  const [open, setOpen] = useState(false)
  const [searchOpen, setSearchOpen] = useState(false)
  const [tooltip, setTooltip] = useState<string | null>(null)
  const menu = useRef<HTMLButtonElement>(null)
  const paletteTrigger = useRef<HTMLButtonElement>(null)
  const mobileOpen = screen === 'mobile' && open
  const [preference, setPreference] = useState(() => {
    try { return localStorage.getItem(sidebarKey) } catch { return null }
  })
  const collapsed = screen !== 'mobile' && (preference === null ? screen === 'compact' : preference === 'true')
  useEffect(() => {
    const toggleSearch = (event: KeyboardEvent) => {
      if (!(event.ctrlKey || event.metaKey) || event.altKey || event.key.toLowerCase() !== 'k') return
      event.preventDefault()
      if (event.repeat) return
      setOpen(false)
      setSearchOpen(value => !value)
    }
    window.addEventListener('keydown', toggleSearch)
    return () => window.removeEventListener('keydown', toggleSearch)
  }, [])
  useEffect(() => {
    function prefetchRun(event: Event) {
      const target = event.target
      if (!(target instanceof Element)) return
      const link = target.closest('a[href]')
      if (link instanceof HTMLAnchorElement && link.origin === window.location.origin && link.pathname.startsWith('/runs/')) {
        void loadRunResult().catch(() => {})
      }
    }
    document.addEventListener('pointerover', prefetchRun, true)
    document.addEventListener('focusin', prefetchRun, true)
    return () => {
      document.removeEventListener('pointerover', prefetchRun, true)
      document.removeEventListener('focusin', prefetchRun, true)
    }
  }, [])
  const skip = <a href={`#${mainId}`} className={styles.skip}
    onClick={event => {
      event.preventDefault()
      setOpen(false)
      requestAnimationFrame(() => document.getElementById(mainId)?.focus())
    }}>跳到主内容</a>
  const navigation = <nav id="workbench-navigation" className={styles.nav} aria-label="主导航" data-collapsed={collapsed}>
    {workspaceLinks.map(([path, label, Icon]) => <div className={styles.navItem} key={path}>
      <Tooltip.Root open={collapsed && tooltip === label}
          onOpenChange={visible => setTooltip(current => visible ? label : current === label ? null : current)}>
          <Tooltip.Trigger asChild>
            <NavLink to={path} onClick={() => setOpen(false)} aria-label={label} className={({ isActive }) => isActive ? styles.active : ''}>
              <Icon size={17} aria-hidden="true"/><span>{label}</span>
            </NavLink>
          </Tooltip.Trigger>
          <Tooltip.Portal><Tooltip.Content side="right" sideOffset={10} className={styles.navTooltip}>{label}</Tooltip.Content></Tooltip.Portal>
      </Tooltip.Root>
    </div>)}
    {screen !== 'mobile' && <Button variant="ghost" className={styles.collapseButton}
      aria-label={collapsed ? '展开侧栏' : '折叠侧栏'} onClick={() => {
        try { localStorage.setItem(sidebarKey, String(!collapsed)) } catch { /* Keep the session preference. */ }
        setTooltip(null)
        setPreference(String(!collapsed))
      }}>
      {collapsed ? <PanelLeftOpen size={17} aria-hidden="true" /> : <><PanelLeftClose size={17} aria-hidden="true" />折叠侧栏</>}
    </Button>}
  </nav>
  const ThemeIcon = theme === 'light' ? Moon : Sun

  return <Tooltip.Provider delayDuration={250}>
    <div className={styles.body}>
      <header className={styles.top}>
        {skip}
        <button type="button" ref={menu} className={styles.menu} onClick={() => setOpen(!open)}
          aria-label="打开导航" aria-controls={mobileOpen ? 'workbench-navigation' : undefined}
          aria-expanded={mobileOpen}><Menu size={20} aria-hidden="true" /></button>
        <span className={styles.brand}>量化研究工作台</span>
        <Button ref={paletteTrigger} variant="ghost" className={styles.search}
          aria-label="全局搜索" aria-keyshortcuts="Control+K Meta+K" aria-haspopup="dialog"
          onClick={() => { setOpen(false); setSearchOpen(true) }}>
          <Search size={16} aria-hidden="true" /><span>搜索页面、运行或标的</span>
          <kbd>{searchShortcut}</kbd>
        </Button>
        <div className={styles.tools}>
          {context.dataset && <span className={styles.chip} title={context.dataset}>{context.dataset}</span>}
          <span className={styles.mode} title="本地 · 只读结果"><i aria-hidden="true" /><span>本地 · 只读</span></span>
          <IconButton label={theme === 'light' ? '切换到深色主题' : '切换到浅色主题'} variant="ghost"
            onClick={() => setTheme(theme === 'light' ? 'dark' : 'light')}><ThemeIcon size={18} aria-hidden="true" /></IconButton>
        </div>
      </header>
      {screen !== 'mobile' && navigation}
      <div className={styles.context}>
        <span className={styles.crumb}>研究工作区 <span aria-hidden="true">/</span> <b>{context.label}</b></span>
        {context.object && <span className={styles.object} title={context.object}>{context.object}</span>}
        <span className={styles.contextActions}>
          {context.asOf && <span>数据截至 <time dateTime={context.asOf}>{context.asOf}</time></span>}
          {context.actions}
        </span>
      </div>
      <main id={mainId} tabIndex={-1} className={styles.content}
        data-report-surface={location.pathname.startsWith('/reports/') || undefined}>
        <Suspense fallback={<Skeleton label="正在加载工作区" />}><Outlet/></Suspense>
      </main>
    </div>
    <Dialog.Root open={mobileOpen} onOpenChange={setOpen}>
      <Dialog.Portal>
        <Dialog.Overlay className={styles.overlay} />
        <Dialog.Content className={styles.drawer} onCloseAutoFocus={event => {
          event.preventDefault()
          if (isMobile()) menu.current?.focus({ preventScroll: true })
        }}>
          <div className={styles.drawerHeader}>
            <Dialog.Title>工作区</Dialog.Title>
            <Dialog.Close asChild><IconButton label="关闭导航" variant="ghost"><X size={18} aria-hidden="true" /></IconButton></Dialog.Close>
          </div>
          <Dialog.Description className="sr-only">打开工作区页面</Dialog.Description>
          {navigation}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
    <CommandPalette open={searchOpen} onOpenChange={setSearchOpen} trigger={paletteTrigger} entries={workspaceLinks} />
  </Tooltip.Provider>
}
