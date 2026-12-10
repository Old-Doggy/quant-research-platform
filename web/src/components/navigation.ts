import { LayoutDashboard, ChartCandlestick, FlaskConical, LineChart, PieChart, Database, Beaker, FolderOpen } from 'lucide-react'

export const workspaceLinks = [
  ['/overview', '总控台', LayoutDashboard], ['/watch', '看盘', ChartCandlestick],
  ['/factors', '因子', FlaskConical], ['/strategy', '策略', LineChart], ['/portfolio', '组合', PieChart],
  ['/data', '数据', Database], ['/experiments', '实验', Beaker], ['/showcase', '作品', FolderOpen],
] as const

export const mainId = 'workbench-main'
export const searchShortcut = /Mac|iPhone|iPad/.test(navigator.platform) ? '⌘ K' : 'Ctrl K'
