import { expect, test } from '@playwright/test'
import { mkdirSync, readFileSync } from 'node:fs'
import { resolve } from 'node:path'

const output = resolve('../docs/visual/assets/step-m22')

for (const [width, height] of [[1440, 900], [390, 844]]) {
  test(`showcase public evidence at ${width}px`, async ({ page, context }) => {
    const errors: string[] = []
    const external: string[] = []
    await page.setViewportSize({ width, height })
    page.on('pageerror', error => errors.push(error.message))
    page.on('console', item => { if (item.type() === 'error') errors.push(item.text()) })
    page.on('request', request => {
      if (new URL(request.url()).origin !== 'http://127.0.0.1:5173') external.push(request.url())
    })
    await page.goto('/showcase')
    await expect(page.getByRole('heading', { name: '作品', exact: true })).toBeVisible()
    const directory = page.getByRole('region', { name: '项目目录' })
    const projects = directory.getByRole('link')
    await expect(projects).toHaveCount(7)
    await expect(projects.last()).toBeInViewport()
    for (const [index, count] of [2, 1, 1, 1, 2, 2, 3].entries()) {
      await expect(projects.nth(index)).toHaveAttribute('href', `/showcase/model${index + 1}`)
      await expect(projects.nth(index)).toContainText(`${count} 条证据`)
    }
    const detail = page.getByRole('article', { name: '作品详情' })
    await expect(detail.getByRole('region', { name: '研究结论' })).toContainText('年化收益 19.90%')
    const evidence = detail.getByRole('region', { name: '公开证据' })
    await expect(evidence.getByRole('article')).toHaveCount(2)
    await expect(evidence.getByRole('article', { name: '2 倍成本' })).toContainText('12.54%')
    await expect(detail.getByRole('region', { name: '研究方法' })).toContainText('引擎 未披露')
    await expect(detail.getByRole('region', { name: '研究限制' }).getByRole('listitem')).toHaveCount(2)
    await expect(detail.getByRole('region', { name: '公开产物' }).getByRole('listitem')).toHaveCount(1)
    const copy = detail.getByRole('button', { name: '复制链接' })
    await context.grantPermissions(['clipboard-read', 'clipboard-write'])
    await copy.click()
    await expect(detail.getByRole('status')).toHaveText('链接已复制')
    expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(new URL('/showcase/model1', page.url()).href)
    const chart = detail.getByRole('region', { name: '证据图' })
    await expect(chart.getByRole('heading', { name: '可比成本情景 · 年化收益' })).toBeVisible()
    await expect(chart.locator('.js-plotly-plot .barlayer path')).toHaveCount(2)
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
    mkdirSync(output, { recursive: true })
    await page.screenshot({ path: resolve(output, `showcase-model1-${width}.png`), fullPage: true })

    await projects.nth(2).click()
    await expect(chart.getByRole('heading', { name: '年度样本外收益' })).toBeVisible()
    await expect(chart.locator('.js-plotly-plot .barlayer path')).toHaveCount(5)
    const annual = detail.getByRole('link', { name: '下载 年度样本外' })
    const url = '/api/showcase/model3/artifacts/model3_annual_oos.csv'
    await expect(annual).toHaveAttribute('href', url)
    const received = await page.request.get(url)
    expect(received.status()).toBe(200)
    const downloaded = page.waitForEvent('download')
    await annual.click()
    const csv = await downloaded
    expect(csv.suggestedFilename()).toBe('model3_annual_oos.csv')
    expect(readFileSync(await csv.path())).toEqual(await received.body())
    await projects.nth(4).click()
    await expect(chart.locator('.js-plotly-plot .barlayer path')).toHaveCount(2)
    await expect(detail.getByRole('link', { name: '下载 公开摘要' })).toHaveAttribute('href', '/api/showcase/model5/artifacts/model5_summary.csv')

    await page.evaluate(() => Object.defineProperty(navigator, 'clipboard', {
      value: { writeText: async () => { throw new Error('Clipboard unavailable') } },
    }))
    for (const id of ['model2', 'model4', 'model7']) {
      await directory.locator(`a[href="/showcase/${id}"]`).click()
      await expect(detail.getByRole('link', { name: '只读链接' })).toHaveAttribute('href', `/showcase/${id}`)
      await expect(chart).toContainText('公开摘要未提供图形')
      await expect(chart.locator('.js-plotly-plot')).toHaveCount(0)
      await expect(evidence.getByLabel('公开指标').first()).toBeVisible()
      await copy.click()
      const link = detail.getByRole('textbox', { name: '作品链接' })
      await expect(link).toHaveValue(new URL(`/showcase/${id}`, page.url()).href)
      await expect(link).toHaveJSProperty('readOnly', true)
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
      await page.screenshot({ path: resolve(output, `showcase-${id}-${width}.png`), fullPage: true })
    }
    await expect(page).toHaveURL(/\/showcase\/model7$/)
    await expect(detail.getByRole('link', { name: '只读链接' })).toHaveAttribute('href', '/showcase/model7')
    await expect(evidence.getByRole('article')).toHaveCount(3)
    const runtime = evidence.getByRole('article', { name: '运行状态层' })
    await expect(runtime).toContainText('仅历史运行状态')
    await expect(runtime.getByLabel('公开指标')).toHaveCount(0)
    await expect(chart).toContainText('公开摘要未提供图形')
    await expect(detail.getByRole('region', { name: '公开产物' }).getByRole('link')).toHaveCount(0)
    await expect(detail).not.toContainText(/public_evidence\/|output\/|[a-z]:[\\/]|sha256|account_id|private_path|exact_parameters/i)
    await page.reload()
    await expect(detail.getByRole('heading', { name: '模型7：多股票池聚合调仓' })).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
    expect(errors).toEqual([])
    expect(external).toEqual([])
    console.log(`showcase ${width}: 7 projects, 12 total evidence layers, model7 runtime without metrics, 0 errors, 0 external requests`)
  })
}
