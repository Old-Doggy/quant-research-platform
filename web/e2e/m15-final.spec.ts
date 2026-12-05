import { expect, test } from '@playwright/test'
const routes = [
  ['/overview', 'section[aria-label="研究线"] article'],
  ['/watch', '.tv-lightweight-charts'],
  ['/factors', 'a[href="/runs/run-real-factor-decay"]'],
  ['/strategy', 'a[href="/runs/run-real-000001"]'],
  ['/portfolio', 'a[href="/runs/run-real-portfolio-30"]'],
  ['/data', 'table[aria-label="月度覆盖矩阵"]'],
  ['/experiments', 'input[aria-label="选择 run-real-000001"]'],
  ['/showcase', 'article[aria-label="作品详情"]'],
  ['/runs/run-real-000001', 'section[aria-label="策略主图"] .main-svg'],
  ['/runs/run-real-factor-30', 'section[aria-labelledby="factor-ic-title"] .main-svg'],
  ['/runs/run-real-portfolio-30', 'section[aria-labelledby="portfolio-nav-title"] .main-svg'],
  ['/runs/run-real-factor-decay', 'section[aria-labelledby="factor-ic_decay"] .main-svg'],
  ['/threads/th-run-real-factor-30', 'ol[aria-label="六阶段研究线"]'],
  ['/reports/run-real-000001', 'article[aria-label="研究报告"] .main-svg'],
] as const

for (const [width, height] of [[1440, 900], [390, 844]] as const) {
  test(`M15 final route matrix at ${width}px`, async ({ page }) => {
    test.setTimeout(90_000)
    await page.setViewportSize({ width, height })
    const errors: string[] = []
    const external: string[] = []
    const failed: string[] = []
    page.on('pageerror', error => errors.push(error.message))
    page.on('console', message => { if (message.type() === 'error') errors.push(message.text()) })
    page.on('request', request => {
      if (new URL(request.url()).origin !== 'http://127.0.0.1:5173') external.push(request.url())
    })
    page.on('response', response => { if (response.status() >= 400) failed.push(response.url()) })
    for (const [path, ready] of routes) {
      const showcase = path === '/showcase' ? page.waitForResponse(res =>
        new URL(res.url()).pathname === '/api/showcase/model1') : undefined
      const response = await page.goto(path)
      expect(response?.status(), path).toBe(200)
      if (showcase) expect((await showcase).status()).toBe(200)
      await expect(page.locator(ready).first()).toBeVisible()
      if (path.includes('factor-decay')) {
        await expect(page.getByRole('heading', { name: 'CSI300 30 标的 · IC 衰减（1/5/10/20日）' })).toBeVisible()
        await expect(page.getByRole('region', { name: 'IC 衰减', exact: true })).toBeVisible()
      }
      if (path.includes('portfolio-30')) {
        await expect(page.getByRole('complementary', { name: '账户对账' })).toContainText('0.000000 元')
      }
      if (path === '/watch') {
        const watchUrl = '/watch?symbol=000001.SZ&source=local&as_of=2024-02-26'
        for (const [period, label] of [['1d', '日'], ['1w', '周'], ['1m', '月']]) {
          const watch = page.waitForResponse(res => {
            const url = new URL(res.url())
            return url.pathname === '/api/watch/000001.SZ' && url.searchParams.get('bar_period') === period
          })
          if (period === '1d') await page.goto(watchUrl)
          else await page.getByRole('button', { name: label, exact: true }).click()
          const result = await watch
          expect(result.status()).toBe(200)
          const data = await result.json()
          expect(data.context.event_run_id).toBe('run-real-000001-alt')
          expect(data.events).toHaveLength(13)
          await expect(page.getByRole('button', { name: label, exact: true })).toHaveAttribute('aria-pressed', 'true')
          await expect(page.locator('.tv-lightweight-charts')).toHaveCount(3)
        }
      }
      if (path === '/experiments') {
        await page.getByRole('checkbox', { name: '选择 run-real-000001', exact: true }).check()
        await page.getByRole('checkbox', { name: '选择 run-real-000001-alt', exact: true }).check()
        await page.getByRole('button', { name: '对比', exact: true }).click()
        await expect(page.getByRole('button', { name: '按收益排名' })).toBeEnabled()
        await expect(page.locator('.legendtext')).toHaveCount(2)
      }
      if (path.startsWith('/threads/')) {
        await expect(page.locator('a[href="/runs/run-real-factor-30"]').first()).toBeVisible()
        await expect(page.locator('a[href="/runs/run-factor-strategy"]').first()).toBeVisible()
        await expect(page.getByRole('list', { name: '显式派生关系' })).toHaveText(
          '因子运行 · 5 日收益率因子 → 策略运行 · 因子策略 · 30 标的 · Top 10',
        )
      }
      if (path.startsWith('/reports/')) await expect(page.locator('.js-plotly-plot .svg-container')).toHaveCount(5)
      await expect(page.getByRole('alert')).toHaveCount(0)
      expect(await page.evaluate(() => document.documentElement.scrollWidth), path).toBe(width)
      expect(errors, path).toEqual([])
      expect(external, path).toEqual([])
      expect(failed, path).toEqual([])
      console.log(`M15 ${width} ${path}: 200, overflow 0, console errors 0, external requests 0`)
    }
  })
}
