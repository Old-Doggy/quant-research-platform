import { expect, test } from '@playwright/test'
import type { Page } from '@playwright/test'
import { mkdirSync } from 'node:fs'
import { resolve } from 'node:path'

const output = resolve('../docs/visual/assets/step-fe-v2')
const routes = [
  { slug: 'overview', path: '/overview', ready: 'section[aria-label="研究线"] article' },
  { slug: 'watch', path: '/watch?symbol=000001.SZ&source=local', ready: '.tv-lightweight-charts canvas' },
  { slug: 'factors', path: '/factors', ready: 'a[href="/runs/run-real-factor-30"]' },
  { slug: 'strategy', path: '/strategy', ready: 'a[href="/runs/run-real-000001"]' },
  { slug: 'portfolio', path: '/portfolio', ready: 'a[href="/runs/run-real-portfolio-30"]' },
  { slug: 'data', path: '/data?dataset=local-daily&version=qfq', ready: 'section[aria-label="覆盖分类"]' },
  { slug: 'experiments', path: '/experiments?runs=run-real-000001,run-real-000001-alt', plots: 1 },
  { slug: 'showcase', path: '/showcase', plots: 1 },
  { slug: 'strategy-result', path: '/runs/run-real-000001', plots: 5, detail: '买卖事件表' },
  { slug: 'factor-30', path: '/runs/run-real-factor-30', plots: 6, detail: 'IC 明细表' },
  { slug: 'factor-30-vol', path: '/runs/run-real-factor-30-vol', plots: 6, detail: 'IC 明细表' },
  { slug: 'portfolio-30', path: '/runs/run-real-portfolio-30', plots: 5, detail: '订单与拒单表' },
  { slug: 'factor-decay', path: '/runs/run-real-factor-decay', plots: 7, detail: 'IC 明细表' },
  { slug: 'thread', path: '/threads/th-run-real-factor-30', ready: 'ol[aria-label="六阶段研究线"]' },
  { slug: 'report', path: '/reports/run-real-factor-decay', plots: 6 },
] as const

const viewports = [[1440, 900], [1280, 800], [768, 1024], [390, 844]] as const
const themes = ['light', 'dark'] as const
const lightSurface = 'rgb(255, 255, 255)'
const darkSurface = 'rgb(17, 27, 42)'

async function assertPlotSurface(page: Page, plots: number, surface: string) {
  const charts = page.locator('main .js-plotly-plot')
  await expect(charts).toHaveCount(plots)
  for (const chart of await charts.all()) {
    await expect(chart.locator('.main-svg').first()).toHaveCSS('background-color', surface)
  }
}

for (const [width, height] of viewports) {
  for (const theme of themes) {
    test('FE-V2 ' + width + '×' + height + ' ' + theme, async ({ page, baseURL }) => {
      test.setTimeout(120_000)
      await page.setViewportSize({ width, height })
      const origin = new URL(baseURL!).origin
      const errors: string[] = []
      const external: string[] = []
      const failed: string[] = []
      const titles = new Set<string>()
      page.on('console', item => { if (item.type() === 'error') errors.push(item.text()) })
      page.on('pageerror', error => errors.push(error.message))
      page.on('request', request => {
        if (new URL(request.url()).origin !== origin) external.push(request.url())
      })
      page.on('response', response => {
        if (response.status() >= 400) failed.push(response.status() + ' ' + response.url())
      })
      await page.addInitScript(value => {
        if (localStorage.getItem('quant.theme') === null) localStorage.setItem('quant.theme', value)
      }, theme)
      mkdirSync(output, { recursive: true })

      for (const route of routes) {
        await test.step(route.path, async () => {
          const response = await page.goto(route.path)
          expect(response?.status()).toBe(200)
          await expect(page.locator('html')).toHaveAttribute('data-theme', theme)
          const main = page.getByRole('main')
          await expect(main.getByRole('heading', { level: 1 })).toBeVisible()
          if ('ready' in route) await expect(page.locator(route.ready).first()).toBeVisible()
          if ('plots' in route) {
            const surface = theme === 'dark' && route.slug !== 'report' ? darkSurface : lightSurface
            await assertPlotSurface(page, route.plots, surface)
          }
          if (route.slug === 'report') {
            await expect(main.getByRole('article', { name: '研究报告' })).toHaveAttribute('data-report-surface', 'true')
          }
          if (width === 390 && 'detail' in route) {
            const table = main.getByRole('region', { name: route.detail })
            await expect(main.getByText('左右滑动查看完整表格', { exact: true })).toBeVisible()
            await expect(table.locator('tbody td:first-child').first()).toHaveCSS('position', 'sticky')
            expect(await table.evaluate(node => node.scrollWidth)).toBeGreaterThan(await table.evaluate(node => node.clientWidth))
          }
          if (theme === 'dark' && route.slug !== 'report') {
            const whitePanels = await main.locator('section, article, aside, .svg-container').evaluateAll(nodes =>
              nodes.filter(node => {
                const box = node.getBoundingClientRect()
                return box.width >= 180 && box.height >= 100 && getComputedStyle(node).backgroundColor === 'rgb(255, 255, 255)'
              }).map(node => node.getAttribute('aria-label') ?? node.className))
            expect(whitePanels).toEqual([])
          }
          const lines = (await main.innerText()).split('\n')
          expect.soft(lines.filter(line => /\b(?:succeeded|FILLED|UNKNOWN|MACD signal|ok)\b/i.test(line)
            || (/\b(?:BUY|SELL)\b/i.test(line) && !/\p{Script=Han}/u.test(line))),
          '可见原始枚举 · ' + route.path).toEqual([])
          expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
          const title = await page.title()
          expect(title).toMatch(/\S/)
          expect(titles.has(title), title).toBe(false)
          titles.add(title)
          await page.evaluate(() => document.fonts.ready.then(() => true))
          await page.screenshot({ path: resolve(output, [route.slug, width, theme].join('-') + '.png'),
            fullPage: true, animations: 'disabled' })
          expect(errors).toEqual([])
          expect(external).toEqual([])
          expect(failed).toEqual([])
        })
      }
      console.log('FE-V2 ' + width + '×' + height + ' ' + theme + ': ' + titles.size +
        ' unique route titles, HTTP 200, 0 console errors, 0 external requests, 0 overflow')
    })
  }
}

test('FE-V2 theme persists before first paint, with a themed heatmap and a light report', async ({ page }) => {
  await page.goto('/runs/run-full-demo')
  const monthly = page.getByRole('region', { name: '月度收益', exact: true }).locator('.js-plotly-plot')
  const midpoint = () => monthly.evaluate(node => {
    const plot = node as Element & { data: { type: string; colorscale: [number, string][] }[] }
    return plot.data.find(trace => trace.type === 'heatmap')?.colorscale.find(([position]) => position === .5)?.[1]
  })
  await expect(monthly.locator('.main-svg').first()).toHaveCSS('background-color', lightSurface)
  await expect.poll(midpoint).toBe('#FFFFFF')
  const toggle = page.getByRole('button', { name: '切换到深色主题' })
  await toggle.focus()
  await toggle.press('Enter')
  await expect(page.getByRole('button', { name: '切换到浅色主题' })).toBeFocused()
  await expect(monthly.locator('.main-svg').first()).toHaveCSS('background-color', darkSurface)
  await expect.poll(midpoint).toMatch(/^(#111B2A|rgb\(17, 27, 42\))$/i)

  await page.addInitScript(() => {
    requestAnimationFrame(() => {
      document.documentElement.dataset.firstFrameTheme = document.documentElement.dataset.theme
    })
  })
  await page.reload()
  await expect(page.locator('html')).toHaveAttribute('data-first-frame-theme', 'dark')
  await expect(monthly.locator('.main-svg').first()).toHaveCSS('background-color', darkSurface)
  await page.goto('/reports/run-real-factor-decay')
  await assertPlotSurface(page, 6, lightSurface)
  await page.emulateMedia({ media: 'print' })
  await assertPlotSurface(page, 6, lightSurface)
  await expect(page.getByRole('button', { name: '打印', includeHidden: true })).toBeHidden()
})
