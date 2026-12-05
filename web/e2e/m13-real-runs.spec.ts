import { expect, test } from '@playwright/test'
import { mkdirSync } from 'node:fs'
import { resolve } from 'node:path'

const output = resolve('../docs/visual/assets/step-m13')

for (const [width, height] of [[1440, 900], [390, 844]]) {
  test(`real 30-symbol factor result at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height })
    const errors: string[] = []
    const external: string[] = []
    page.on('pageerror', error => errors.push(error.message))
    page.on('console', message => { if (message.type() === 'error') errors.push(message.text()) })
    page.on('request', request => {
      if (new URL(request.url()).origin !== 'http://127.0.0.1:5173') external.push(request.url())
    })

    await page.goto('/runs/run-real-factor-30')
    await expect(page.getByRole('heading', { name: '5 日收益率 · CSI300 30 标的因子' })).toBeVisible()
    await expect(page.getByText('截至 2026-05-06', { exact: true })).toBeVisible()
    const metrics = page.getByRole('region', { name: '结论指标' })
    await expect(metrics.getByRole('button', { name: /溯源/ })).toHaveCount(6)
    await expect(page.getByText('30 只标的', { exact: false }).first()).toBeVisible()
    await expect(page.getByText('5 日标签', { exact: true })).toBeVisible()
    await expect(page.getByText('样本不足，仅供流程演示', { exact: false })).toHaveCount(0)
    await expect(page.getByRole('region', { name: 'IC 时序' }).locator('.main-svg').first()).toBeVisible()
    for (const name of ['IC 分布', '月度 IC', '分组累计', '换手', '分位平均收益']) {
      await expect(page.getByRole('region', { name, exact: true }).locator('.main-svg').first()).toBeVisible()
    }
    const groups = page.getByRole('region', { name: '分组累计', exact: true })
    await expect(groups.locator('.legendtext')).toHaveCount(3)
    await expect(groups.locator('.legendtext')).toHaveText(['低组', '中组', '高组'])
    await expect(page.locator('tbody tr')).toHaveCount(25)
    await expect(page.locator('.modebar:visible')).toHaveCount(0)
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
    mkdirSync(output, { recursive: true })
    await page.screenshot({ path: resolve(output, `factor-30-${width}.png`), fullPage: true })
    expect(errors).toEqual([])
    expect(external).toEqual([])
  })

  test(`real 30-symbol portfolio result at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height })
    const errors: string[] = []
    const external: string[] = []
    page.on('pageerror', error => errors.push(error.message))
    page.on('console', message => { if (message.type() === 'error') errors.push(message.text()) })
    page.on('request', request => {
      if (new URL(request.url()).origin !== 'http://127.0.0.1:5173') external.push(request.url())
    })

    await page.goto('/runs/run-real-portfolio-30')
    await expect(page.getByRole('heading', { name: 'CSI300 30 标的等权 · 趋势组合' })).toBeVisible()
    const metrics = page.getByRole('region', { name: '结论指标' })
    await expect(metrics.getByRole('button', { name: /溯源/ })).toHaveCount(6)
    const account = page.getByRole('complementary', { name: '账户对账' })
    await expect(account.getByText('0.000000 元', { exact: true }).first()).toBeVisible()
    const waterfall = page.getByRole('region', { name: '收益归因瀑布' })
    await expect(waterfall.locator('.main-svg').first()).toBeVisible()
    await expect(waterfall.locator('.xtick text')).toHaveCount(12)
    await expect(waterfall.locator('.xtick text').filter({ hasText: /^其他 22 只$/ })).toBeVisible()
    await expect(waterfall.getByText(/起始 0%.*各段合计 \+2\.42 个百分点/)).toBeVisible()
    const exposure = page.getByRole('region', { name: '现金与标的暴露', exact: true })
    await expect(exposure.locator('.legendtext')).toHaveCount(10)
    await expect(exposure.locator('.legendtext').filter({ hasText: '其他' })).toHaveCount(1)
    await expect(page.locator('tbody tr')).toHaveCount(25)
    await expect(page.locator('.modebar:visible')).toHaveCount(0)
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
    mkdirSync(output, { recursive: true })
    await page.screenshot({ path: resolve(output, `portfolio-30-${width}.png`), fullPage: true })

    const positionsResponse = page.waitForResponse(response =>
      response.url().includes('/api/runs/run-real-portfolio-30/tables/positions'))
    await page.getByRole('tab', { name: '期末持仓' }).click()
    expect((await positionsResponse).status()).toBe(200)
    await expect(page.locator('tbody tr')).toHaveCount(11)
    expect(errors).toEqual([])
    expect(external).toEqual([])
  })
}

test('local dataset lineage includes nine real runs and watch remains on the latest strategy', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 })
  const errors: string[] = []
  const external: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  page.on('console', message => { if (message.type() === 'error') errors.push(message.text()) })
  page.on('request', request => {
    if (new URL(request.url()).origin !== 'http://127.0.0.1:5173') external.push(request.url())
  })

  const catalogDetail = page.waitForResponse(response =>
    new URL(response.url()).pathname === '/api/datasets/local-daily')
  await page.goto('/data?dataset=local-daily&version=qfq')
  expect((await catalogDetail).status()).toBe(200)
  const lineage = page.getByRole('region', { name: '反向血缘' })
  await expect(lineage.getByRole('link')).toHaveCount(9)
  for (const runId of [
    'run-real-000001', 'run-real-000001-alt', 'run-real-factor',
    'run-real-portfolio', 'run-real-factor-30', 'run-real-portfolio-30',
    'run-real-factor-decay', 'run-factor-strategy', 'run-real-factor-30-vol',
  ]) {
    await expect(lineage.locator(`a[href="/runs/${runId}"]`)).toBeVisible()
  }
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(1440)
  const lineageOutput = resolve('../docs/visual/assets/step-m21')
  mkdirSync(lineageOutput, { recursive: true })
  await page.screenshot({ path: resolve(lineageOutput, 'data-lineage-9-1440.png'), fullPage: true })

  const watch = await page.evaluate(async () => {
    const response = await fetch('/api/watch/000001.SZ?source=local&as_of=2024-02-26')
    return { status: response.status, payload: await response.json() }
  })
  expect(watch.status).toBe(200)
  const payload = watch.payload
  expect(payload.context.event_run_id).toBe('run-real-000001-alt')
  expect(payload.events).toHaveLength(13)
  expect(errors).toEqual([])
  expect(external).toEqual([])
})
