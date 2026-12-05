import { expect, test } from '@playwright/test'
import type { Page } from '@playwright/test'
import { mkdirSync } from 'node:fs'
import { resolve } from 'node:path'

const out = resolve('../docs/visual/assets/step-m4')
for (const [width, height] of [[1440, 900], [390, 844]]) {
  test(`portfolio list and result ${width}`, async ({ page }) => {
    await page.setViewportSize({ width, height })
    const errors: string[] = []
    const external: string[] = []
    page.on('pageerror', error => errors.push(error.message))
    page.on('console', entry => { if (entry.type() === 'error') errors.push(entry.text()) })
    await page.route('**/*', route => {
      if (new URL(route.request().url()).hostname === '127.0.0.1') return route.continue()
      external.push(route.request().url())
      return route.abort()
    })
    await page.goto('/portfolio')
    const run = page.getByRole('link', { name: /run-portfolio-demo/ })
    await expect(run).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
    mkdirSync(out, { recursive: true })
    if (width === 1440) await page.screenshot({ path: resolve(out, 'portfolio-list-1440.png') })
    await run.click()
    await expect(page).toHaveURL(/\/runs\/run-portfolio-demo$/)
    await expect(page.getByRole('region', { name: '结论指标' }).getByRole('button')).toHaveCount(6)
    const account = page.getByRole('complementary', { name: '账户对账' })
    await expect(account.getByText('0.000000 元', { exact: true }).first()).toBeVisible()
    for (const title of ['组合净值与回撤', '收益归因瀑布', '个股贡献与权重', '现金与标的暴露', '累计交易费用']) {
      const chart = page.getByRole('region', { name: title }).locator('.js-plotly-plot')
      await expect(chart.locator('.main-svg').first()).toBeVisible()
      if (width === 390 && ['组合净值与回撤', '现金与标的暴露', '累计交易费用'].includes(title)) {
        await expect(chart.locator('.xtick text:visible').nth(1)).toBeVisible()
        const ticks = await chart.locator('.xtick text:visible').evaluateAll(labels =>
          labels.map(label => {
            const { left, right } = label.getBoundingClientRect()
            return { left, right }
          }).sort((a, b) => a.left - b.left))
        expect(ticks.every((tick, i) => i === 0 || tick.left >= ticks[i - 1].right)).toBeTruthy()
      }
    }
    await expect(page.locator('.modebar:visible')).toHaveCount(0)
    await expect(page.locator('tbody tr')).toHaveCount(25)
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
    await page.screenshot({ path: resolve(out, `portfolio-${width}.png`), fullPage: true })
    await page.getByRole('button', { name: '组合收益溯源' }).click()
    const source = page.getByRole('dialog', { name: '运行溯源' })
    await expect(source).toBeVisible()
    if (width === 390) expect((await source.boundingBox())?.width).toBe(width)
    await source.getByRole('button', { name: '关闭' }).click()
    await page.locator('tbody tr').first().press('Enter')
    const order = page.getByRole('dialog', { name: '订单详情' })
    await expect(order).toBeVisible()
    await order.getByRole('button', { name: '关闭' }).click()
    await page.getByRole('button', { name: '下一页' }).click()
    await expect(page.getByRole('button', { name: '返回首页' })).toBeVisible()
    await page.getByRole('tab', { name: '期末持仓' }).click()
    await expect(page.locator('tbody tr')).toHaveCount(2)
    await page.getByRole('tab', { name: '限制' }).click()
    await expect(page.getByText('未配置基准时，超额收益不可用。')).toBeVisible()
    expect(errors).toEqual([])
    expect(external).toEqual([])
    console.log(`portfolio ${width}x${height}: ${errors.length} errors, ${external.length} external requests`)
  })
}

test('unreconciled attribution remains visible', async ({ page }) => {
  await page.route('**/api/runs/run-portfolio-demo/view', async route => {
    const response = await route.fetch()
    const view = await response.json()
    view.reconciliation.attribution_status = 'mismatch'
    Object.assign(view.evidence[0], {
      title: '标的贡献条形', status: 'mismatch', conclusion: '未对账。归因与净值变化相差 10 元。',
      figure: { data: [{ type: 'bar', x: ['SYNTH_ALPHA'], y: [10] }], layout: {} },
    })
    await route.fulfill({ response, json: view })
  })
  await page.goto('/runs/run-portfolio-demo')
  await expect(page.getByText('归因未对账', { exact: true })).toBeVisible()
  const chart = page.getByRole('region', { name: '标的贡献条形' })
  await expect(chart.getByText('未对账。', { exact: false })).toBeVisible()
  await expect(chart.locator('.barlayer .point').first()).toBeVisible()
})

const feV3 = resolve('../docs/visual/assets/step-fe-v3')

async function measurePortfolioPrimary(page: Page) {
  const plot = page.getByRole('region', { name: '组合净值与回撤' }).locator('.js-plotly-plot')
  await expect(plot).toBeVisible()
  await expect(plot.locator('.main-svg').first()).toBeVisible()
  return plot.evaluate(node => {
    const graph = node as HTMLElement & { _fullLayout: { yaxis: { _length: number } } }
    const nav = Array.from(node.querySelectorAll('g.ytick text'))
    const tops = nav.map(label => label.getBoundingClientRect().top)
    const gaps = tops.slice(1).map((top, index) => Math.abs(top - tops[index]))
    const xTicks = Array.from(node.querySelectorAll('g.xtick text')).map(label => label.getBoundingClientRect())
    const xGaps = xTicks.slice(1).map((rect, index) => rect.left - xTicks[index].right)
    return {
      height: Math.round(node.getBoundingClientRect().height),
      navLabels: nav.map(label => label.textContent ?? ''),
      navGap: gaps.length ? Math.round(Math.min(...gaps)) : 0,
      drawdownCount: node.querySelectorAll('g.y2tick text').length,
      xMinGap: xGaps.length ? Math.round(Math.min(...xGaps)) : 0,
      legendRows: new Set(Array.from(node.querySelectorAll('g.legend g.traces'))
        .map(item => Math.round(item.getBoundingClientRect().top))).size,
      navPlotArea: Math.round(graph._fullLayout.yaxis._length),
    }
  })
}

test('FE-V3 组合主图 380 与五刻度', async ({ page }) => {
  mkdirSync(feV3, { recursive: true })
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.goto('/runs/run-portfolio-demo')
  await expect.poll(async () => (await measurePortfolioPrimary(page)).navPlotArea, { timeout: 5000 })
    .toBeGreaterThanOrEqual(165)
  const measured = await measurePortfolioPrimary(page)
  console.log('FE-V3 portfolio desktop', JSON.stringify(measured))
  expect(measured.height).toBe(380)
  expect(measured.navLabels).toEqual(['0.98', '1.00', '1.02', '1.04', '1.06'])
  expect(measured.navGap).toBeGreaterThanOrEqual(20)
  expect(measured.drawdownCount).toBe(3)
  expect(measured.legendRows).toBe(1)
  expect(measured.xMinGap).toBeGreaterThanOrEqual(12)
  await page.getByRole('region', { name: '组合净值与回撤' })
    .screenshot({ path: resolve(feV3, 'portfolio-primary-1440.png') })
})

test('FE-V3 组合主图移动端', async ({ page }) => {
  mkdirSync(feV3, { recursive: true })
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/runs/run-portfolio-demo')
  await expect.poll(async () => (await measurePortfolioPrimary(page)).navPlotArea, { timeout: 5000 })
    .toBeGreaterThanOrEqual(165)
  const measured = await measurePortfolioPrimary(page)
  console.log('FE-V3 portfolio mobile', JSON.stringify(measured))
  expect(measured.height).toBe(380)
  expect(measured.navLabels).toHaveLength(5)
  expect(measured.drawdownCount).toBe(3)
  expect(measured.legendRows).toBeLessThanOrEqual(2)
  expect(measured.xMinGap).toBeGreaterThanOrEqual(4)
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0)
  await page.getByRole('region', { name: '组合净值与回撤' })
    .screenshot({ path: resolve(feV3, 'portfolio-primary-390.png') })
})
