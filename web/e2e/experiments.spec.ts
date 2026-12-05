import { expect, test, type Locator } from '@playwright/test'
import { mkdirSync } from 'node:fs'
import { resolve } from 'node:path'

const output = resolve('../docs/visual/assets/step-m5')
for (const [width, height] of [[1440, 900], [390, 844]]) {
  test(`compares archived strategies at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height })
    const errors: string[] = []
    const external: string[] = []
    page.on('pageerror', err => errors.push(err.message))
    page.on('console', message => { if (message.type() === 'error') errors.push(message.text()) })
    await page.route('**/*', route => {
      if (new URL(route.request().url()).hostname === '127.0.0.1') return route.continue()
      external.push(route.request().url())
      return route.abort()
    })
    await page.goto('/experiments')
    const compare = page.getByRole('button', { name: '对比', exact: true })
    await expect(compare).toBeDisabled()
    await page.getByRole('checkbox', { name: '选择 run-full-demo' }).check()
    await expect(compare).toBeDisabled()
    await page.getByRole('checkbox', { name: '选择 run-strategy-alt' }).check()
    await compare.click()
    await expect(page.getByText('✓ 可比', { exact: true })).toBeVisible()
    await expect(page.getByRole('region', { name: '净值曲线' }).locator('.legendtext')).toHaveCount(2)
    await expect(page.getByRole('region', { name: '指标差异', exact: true }).locator('tbody tr')).toHaveCount(6)
    const params = page.getByRole('region', { name: '参数差异', exact: true })
    await expect(params.locator('tbody th')).toHaveText(['快线', '慢线'])
    await expect(params.locator('tbody tr')).toHaveCount(2)
    await page.getByRole('button', { name: '按收益排名' }).click()
    await expect(page.getByRole('region', { name: '指标差异', exact: true }).locator('thead th').nth(1)).toHaveText(/10\/40/)
    await expect(params.locator('tbody tr').nth(0).locator('td')).toHaveText(['10', '20'])
    await expect(params.locator('tbody tr').nth(1).locator('td')).toHaveText(['40', '60'])
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
    mkdirSync(output, { recursive: true })
    await page.screenshot({ path: resolve(output, `experiments-${width}.png`), fullPage: true })
    expect(errors).toEqual([])
    expect(external).toEqual([])
    console.log(`experiments ${width}: 2 curves, 6 metrics, 2 parameter diffs; 0 errors, 0 external requests`)
  })
}

test('non-comparable runs still display side by side', async ({ page }) => {
  await page.route('**/api/experiments/compare?*', async route => {
    const response = await route.fetch()
    const view = await response.json()
    view.comparability = { ranking_allowed: false, differences: [{ field: 'period', reason: '比较口径不一致' }] }
    await route.fulfill({ response, json: view })
  })
  await page.goto('/experiments?runs=run-full-demo,run-strategy-alt')
  await expect(page.getByText('⚠ 不可比', { exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: '按收益排名' })).toBeDisabled()
  await expect(page.getByRole('region', { name: '指标差异', exact: true }).locator('tbody tr')).toHaveCount(6)
})

async function expectScrollableTable(card: Locator, name: string, width: number) {
  await expect(card.getByText('左右滑动查看完整表格')).toBeVisible()
  const wrap = card.getByRole('region', { name })
  const bounds = await wrap.evaluate(node => {
    const rect = node.getBoundingClientRect()
    const panel = node.closest('section')!.getBoundingClientRect()
    const last = node.querySelector('thead th:last-child')!
    node.scrollLeft = node.scrollWidth
    const lastRect = last.getBoundingClientRect()
    const sizes = {
      cardLeft: panel.left, cardRight: panel.right, left: rect.left, right: rect.right,
      scroll: node.scrollLeft, lastLeft: lastRect.left, lastRight: lastRect.right,
    }
    node.scrollLeft = 0
    return sizes
  })
  expect(bounds.cardLeft).toBeGreaterThanOrEqual(0)
  expect(bounds.cardRight).toBeLessThanOrEqual(width)
  expect(bounds.left).toBeGreaterThan(bounds.cardLeft)
  expect(bounds.right).toBeLessThan(bounds.cardRight)
  expect(bounds.scroll).toBeGreaterThan(0)
  expect(bounds.lastLeft).toBeGreaterThanOrEqual(bounds.left - 1)
  expect(bounds.lastRight).toBeLessThanOrEqual(bounds.right + 1)
}

for (const width of [1440, 390]) {
  test(`factor and portfolio experiment selection at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: width === 390 ? 844 : 900 })
    const errors: string[] = []
    const external: string[] = []
    page.on('pageerror', error => errors.push(error.message))
    page.on('console', message => { if (message.type() === 'error') errors.push(message.text()) })
    page.on('request', request => {
      if (/^https?:/.test(request.url()) && new URL(request.url()).hostname !== '127.0.0.1') external.push(request.url())
    })
    await page.goto('/experiments')
    const kind = page.getByLabel('运行类型')
    const factorIds = ['run-real-factor-30', 'run-real-factor-30-vol']
    const comparison = page.waitForResponse(response =>
      new URL(response.url()).pathname === '/api/experiments/compare' &&
      new URL(response.url()).searchParams.get('kind') === 'factor')
    await kind.selectOption('factor')
    const response = await comparison
    expect(response.ok()).toBe(true)
    const view = await response.json()
    expect(view.runs.map((run: {run_id: string}) => run.run_id)).toEqual(factorIds)
    for (const id of factorIds) {
      await expect(page.getByRole('checkbox', { name: `选择 ${id}`, exact: true })).toBeChecked()
    }
    await expect(page.getByRole('checkbox', { name: '选择 run-real-factor-decay', exact: true })).not.toBeChecked()
    const metrics = view.metrics.filter((item: {key: string}) => ['ic_mean', 'icir'].includes(item.key))
    expect(metrics).toHaveLength(2)
    expect(metrics.some((item: {values: [number | null, number | null]}) =>
      item.values.every(value => typeof value === 'number') && item.values[0] !== item.values[1])).toBe(true)
    const [first, second] = view.curves
    expect(first.points.map((point: {x: string}) => point.x)).toEqual(second.points.map((point: {x: string}) => point.x))
    expect(first.points.some((point: {y: number | null}, index: number) =>
      point.y !== null && second.points[index].y !== null && point.y !== second.points[index].y)).toBe(true)
    const ranking = page.getByRole('button', { name: '按 IC 均值排名' })
    if (view.comparability.ranking_allowed) await expect(ranking).toBeEnabled()
    else await expect(ranking).toBeDisabled()

    const chart = page.getByRole('region', { name: 'IC 时序' })
    await expect(chart.locator('.legendtext')).toHaveCount(2)
    const metricCard = page.getByRole('region', { name: '指标差异', exact: true })
    await expect(metricCard.locator('tbody tr')).toHaveCount(6)
    const params = page.getByRole('region', { name: '参数差异', exact: true })
    await expect(params.locator('tbody td')).toHaveText(['"basic.return_5d"', '"basic.realized_volatility_20d"'])
    if (width === 390) {
      await expectScrollableTable(page.getByRole('region', { name: '选择因子运行' }), '因子运行表', width)
      await expectScrollableTable(metricCard, '指标差异表', width)
      await expectScrollableTable(params, '参数差异表', width)
    }
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
    const m21 = resolve('../docs/visual/assets/step-m21')
    mkdirSync(m21, { recursive: true })
    await page.screenshot({ path: resolve(m21, `experiments-factor-${width}.png`), fullPage: true })

    await kind.selectOption('portfolio')
    await expect(page.getByRole('button', { name: '对比', exact: true })).toBeDisabled()
    await page.getByRole('checkbox', { name: '选择 run-real-portfolio-30', exact: true }).check()
    await page.getByRole('checkbox', { name: '选择 run-factor-strategy', exact: true }).check()
    await page.getByRole('button', { name: '对比', exact: true }).click()
    await expect(page.getByRole('region', { name: '净值曲线' }).locator('.legendtext')).toHaveCount(2)
    await expect(page.getByRole('button', { name: '按收益排名' })).toBeDisabled()
    await expect(page.getByRole('region', { name: '指标差异', exact: true }).locator('tbody tr')).toHaveCount(6)
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
    await page.screenshot({ path: resolve(m21, `experiments-portfolio-${width}.png`), fullPage: true })
    expect(errors).toEqual([])
    expect(external).toEqual([])
  })
}
