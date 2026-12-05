import { expect, test } from '@playwright/test'
import { mkdirSync } from 'node:fs'
import { resolve } from 'node:path'

const out = resolve('../docs/visual/assets/step-m4')
for (const [width, height] of [[1440, 900], [390, 844]]) {
  test(`thread opens an archived run at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height })
    const errors: string[] = []
    const viewRequests: string[] = []
    page.on('pageerror', error => errors.push(error.message))
    page.on('console', item => { if (item.type() === 'error') errors.push(item.text()) })
    page.on('request', request => {
      if (new URL(request.url()).pathname === '/api/runs/run-portfolio-demo/view') viewRequests.push(request.url())
    })
    await page.goto('/threads/th-run-portfolio-demo')
    await expect(page.getByRole('heading', { name: '四标的等权 · 趋势组合' })).toBeVisible()
    const stepper = page.getByRole('list', { name: '六阶段研究线' })
    await expect(stepper.getByRole('button')).toHaveCount(6)
    await expect(stepper.getByRole('button', { name: /数据 已就绪/ })).toBeVisible()
    await expect(stepper.getByRole('button', { name: /因子 待开始/ })).toBeVisible()
    await expect(page.getByRole('heading', { name: '运行记录' })).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
    if (width === 1440) {
      mkdirSync(out, { recursive: true })
      await page.screenshot({ path: resolve(out, 'thread-1440.png'), fullPage: true })
    }
    await stepper.getByRole('button', { name: /组合 已就绪/ }).click()
    const drawer = page.getByRole('dialog', { name: '组合节点' })
    await expect(drawer.locator('pre')).toContainText('artifacts')
    if (width === 390) expect((await drawer.boundingBox())?.width).toBe(width)
    await expect(drawer.getByRole('button', { name: '重跑' })).toBeDisabled()
    await drawer.getByRole('link', { name: '打开 run' }).click()
    await expect(page).toHaveURL(/\/runs\/run-portfolio-demo$/)
    await expect(page.getByRole('heading', { name: '组合净值与回撤' })).toBeVisible()
    await page.getByRole('button', { name: '组合收益溯源' }).click()
    await expect(page.getByRole('dialog', { name: '运行溯源' }).locator('pre')).toContainText('artifacts')
    expect(viewRequests).toHaveLength(1)
    expect(errors).toEqual([])
    console.log(`thread ${width}x${height}: 1 view request, 0 console errors`)
  })
}
