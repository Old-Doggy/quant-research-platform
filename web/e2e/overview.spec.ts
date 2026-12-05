import { expect, test } from '@playwright/test'
import { mkdirSync } from 'node:fs'
import { resolve } from 'node:path'

const out = resolve('../docs/visual/assets/step-m4')
for (const [width, height] of [[1440, 900], [390, 844]]) {
  test(`overview lists archived research at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height })
    const errors: string[] = []
    page.on('pageerror', error => errors.push(error.message))
    page.on('console', item => { if (item.type() === 'error') errors.push(item.text()) })
    await page.goto('/overview')
    await expect(page.getByText('研究总览', { exact: true })).toBeVisible()
    await expect(page.getByRole('region', { name: '概览状态' }).getByRole('heading')).toHaveCount(3)
    const threads = page.getByRole('region', { name: '研究线', exact: true })
    await expect(threads.getByRole('article').nth(1)).toBeVisible()
    const cards = threads.getByRole('article')
    for (const card of await cards.all()) {
      await expect(card.getByRole('list', { name: '六阶段研究线' }).getByRole('button')).toHaveCount(6)
    }
    await expect(page.getByRole('link', { name: '查看看盘' })).toHaveAttribute('href', '/watch')
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
    if (width === 1440) {
      mkdirSync(out, { recursive: true })
      await page.screenshot({ path: resolve(out, 'overview-1440.png'), fullPage: true })
    }
    const portfolio = cards.filter({ has: page.getByRole('link', { name: '四标的等权 · 趋势组合', exact: true }) })
    await threads.getByRole('button', { name: /查看全部/ }).click()
    await expect(portfolio.getByRole('list', { name: '六阶段研究线' }).getByRole('button')).toHaveCount(6)
    await portfolio.getByRole('button', { name: /组合 已就绪/ }).click()
    const drawer = page.getByRole('dialog', { name: '组合节点' })
    await expect(drawer).toBeVisible()
    await expect(drawer.locator('pre')).toContainText('artifacts')
    await drawer.getByRole('button', { name: '关闭' }).click()
    await portfolio.getByRole('link', { name: '继续' }).click()
    await expect(page).toHaveURL(/\/threads\/th-run-portfolio-demo$/)
    await expect(page.getByRole('heading', { name: '研究阶段' })).toBeVisible()
    expect(errors).toEqual([])
    console.log(`overview ${width}x${height}: 0 console errors`)
  })
}
