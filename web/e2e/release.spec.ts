import { expect, test } from '@playwright/test'
import { mkdirSync } from 'node:fs'
import { resolve } from 'node:path'

const routes = [
  { path: '/overview', name: 'overview', ready: 'section[aria-label="研究线"] article' },
  { path: '/watch', name: 'watch', ready: '.tv-lightweight-charts', count: 3 },
  { path: '/factors', name: 'factors', ready: 'a[href="/runs/run-factor-demo"]' },
  { path: '/strategy', name: 'strategy', ready: 'a[href="/runs/run-full-demo"]' },
  { path: '/portfolio', name: 'portfolio', ready: 'a[href="/runs/run-portfolio-demo"]' },
  { path: '/data', name: 'data', ready: 'table[aria-label="月度覆盖矩阵"]' },
  { path: '/experiments', name: 'experiments', ready: 'input[aria-label="选择 run-strategy-alt"]' },
  { path: '/showcase', name: 'showcase', ready: 'article[aria-label="作品详情"]' },
  { path: '/runs/run-full-demo', name: 'run', ready: '.js-plotly-plot', count: 5 },
  { path: '/threads/th-run-portfolio-demo', name: 'thread', ready: 'ol[aria-label="六阶段研究线"]' },
  { path: '/reports/run-full-demo', name: 'report', ready: '.js-plotly-plot', count: 5 },
]

const realRoutes = [
  ...routes.slice(0, 8).map(route => {
    if (route.name === 'watch') return { ...route, path: '/watch?symbol=000001.SZ&source=local' }
    if (route.name === 'data') return {
      ...route, path: '/data?dataset=local-daily&version=qfq', ready: 'section[aria-label="覆盖分类"]',
    }
    return route
  }),
  { path: '/runs/run-real-factor-30', name: 'factor-30', ready: '.js-plotly-plot', count: 6 },
  { path: '/runs/run-real-factor-30-vol', name: 'factor-30-vol', ready: '.js-plotly-plot', count: 6 },
  { path: '/runs/run-real-portfolio-30', name: 'portfolio-30', ready: '.js-plotly-plot', count: 5 },
  { path: '/runs/run-factor-strategy', name: 'factor-strategy', ready: '.js-plotly-plot', count: 5 },
  { path: '/runs/run-real-factor-decay', name: 'factor-decay', ready: '.js-plotly-plot', count: 7 },
  { path: '/threads/th-run-real-factor-30', name: 'thread', ready: 'ol[aria-label="六阶段研究线"]' },
  { path: '/reports/run-real-factor-decay', name: 'report', ready: '.js-plotly-plot', count: 6 },
]

for (const width of [1440, 390]) {
  test(`release routes at ${width}px`, async ({ page, baseURL }) => {
    test.setTimeout(90_000)
    const origin = new URL(process.env.WEB_RELEASE_URL ?? baseURL!).origin
    const output = process.env.WEB_RELEASE_SCREENSHOTS
    const errors: string[] = []
    const external: string[] = []
    const failed: string[] = []

    await page.setViewportSize({ width, height: width === 390 ? 844 : 900 })
    page.on('pageerror', error => errors.push(error.message))
    page.on('console', message => { if (message.type() === 'error') errors.push(message.text()) })
    page.on('request', request => {
      if (new URL(request.url()).origin !== origin) external.push(request.url())
    })
    page.on('response', response => {
      if (response.status() >= 400) failed.push(`${response.status()} ${response.url()}`)
    })
    if (output) mkdirSync(output, { recursive: true })

    const real = process.env.WEB_RELEASE_REAL === '1'
    for (const { path, name, ready, count } of real ? realRoutes : routes) {
      await test.step(path, async () => {
        const showcaseDetail = name === 'showcase'
          ? page.waitForResponse(res => new URL(res.url()).pathname === '/api/showcase/model1')
          : undefined
        const response = await page.goto(origin + path)
        expect(response?.status()).toBe(200)
        if (showcaseDetail) expect((await showcaseDetail).status()).toBe(200)
        const target = page.locator(ready)
        if (count) await expect(target).toHaveCount(count)
        await expect(target.first()).toBeVisible({ timeout: 15_000 })
        if (ready === '.js-plotly-plot') {
          await expect(page.locator('.js-plotly-plot .svg-container')).toHaveCount(count!)
        }
        if (real && name === 'thread') {
          await expect(page.getByRole('list', { name: '显式派生关系' }))
            .toHaveText('因子运行 · 5 日收益率因子 → 策略运行 · 因子策略 · 30 标的 · Top 10')
        }
        if (real && name === 'data') {
          await expect(page.getByRole('region', { name: '反向血缘' }).getByRole('link')).toHaveCount(9)
        }
        if (name === 'experiments') {
          await page.getByRole('checkbox', { name: '选择 run-full-demo' }).check()
          await page.getByRole('checkbox', { name: '选择 run-strategy-alt' }).check()
          await page.getByRole('button', { name: '对比', exact: true }).click()
          await expect(page.locator('.legendtext')).toHaveCount(2)
        }
        await expect(page.getByRole('alert')).toHaveCount(0)
        if (output) await page.screenshot({ path: resolve(output, `${name}-${width}.png`), fullPage: true })
        const layout = await page.evaluate(() => ({ width: innerWidth, scroll: document.documentElement.scrollWidth }))
        expect(layout).toEqual({ width, scroll: width })
        expect(errors).toEqual([])
        expect(external).toEqual([])
        expect(failed).toEqual([])
        console.log(`release ${width} ${path}: 200, scrollWidth ${layout.scroll}, console errors 0, external requests 0`)
      })
    }
  })
}

