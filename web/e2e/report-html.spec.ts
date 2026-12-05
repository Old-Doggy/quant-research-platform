import { expect, test } from '@playwright/test'
import { mkdirSync, statSync } from 'node:fs'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'

for (const [kind, id, rows] of [
  ['strategy', 'run-full-demo', 10],
  ['factor', 'run-factor-demo', 10],
  ['portfolio', 'run-portfolio-demo', 12],
] as const) test(`${kind} self-contained report renders over HTTP and from the downloaded file offline`, async ({ page, context }, info) => {
  await page.setViewportSize({ width: 1440, height: 900 })
  const errors: string[] = []
  const external: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  page.on('console', item => { if (item.type() === 'error') errors.push(item.text()) })
  await context.route('**/*', route => {
    const url = new URL(route.request().url())
    if (url.protocol === 'file:' || url.origin === 'http://127.0.0.1:5173') return route.continue()
    external.push(url.href)
    return route.abort()
  })

  const response = await page.goto(`/api/runs/${id}/report.html`)
  expect(response?.status()).toBe(200)
  await expect(page.locator('.plot .main-svg')).not.toHaveCount(0)
  await expect(page.locator('.plot.js-plotly-plot').filter({ has: page.locator('.main-svg') })).toHaveCount(5)
  await expect(page.getByRole('region', { name: '报告结论' }).locator('strong')).toHaveCount(6)
  await expect(page.locator('tbody tr')).toHaveCount(rows)

  await page.goto(`/reports/${id}`)
  const downloadPromise = page.waitForEvent('download')
  await page.getByRole('link', { name: '下载 HTML' }).click()
  const download = await downloadPromise
  expect(download.suggestedFilename()).toMatch(new RegExp(`^${kind}-${id}-\\d{4}-\\d{2}-\\d{2}\\.html$`))
  mkdirSync(info.outputDir, { recursive: true })
  const file = info.outputPath(download.suggestedFilename())
  await download.saveAs(file)
  expect(statSync(file).size).toBeGreaterThan(4_000_000)
  await context.setOffline(true)
  external.length = 0
  page.on('request', request => {
    if (/^https?:/.test(request.url())) external.push(request.url())
  })
  await page.goto(pathToFileURL(file).href)
  await expect(page.locator('.plot.js-plotly-plot').filter({ has: page.locator('.main-svg') })).toHaveCount(5)
  await expect(page.getByRole('heading', { name: '溯源' })).toBeVisible()
  expect(external).toEqual([])
  expect(errors).toEqual([])
  const screenshots = resolve(`../docs/visual/assets/${kind === 'strategy' ? 'step-m8' : 'step-m9'}`)
  mkdirSync(screenshots, { recursive: true })
  await page.screenshot({ path: resolve(screenshots, kind === 'strategy' ? 'report-html-1440.png' : `report-${kind}-offline.png`), fullPage: true })
  console.log(`offline ${kind} HTML: ${statSync(file).size} bytes, 5 plots, 0 errors, 0 external requests`)
})
