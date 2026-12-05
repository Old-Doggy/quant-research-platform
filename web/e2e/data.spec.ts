import { expect, test } from '@playwright/test'
import { mkdirSync } from 'node:fs'
import { resolve } from 'node:path'

const output = resolve('../docs/visual/assets/step-m7')

for (const [width, height] of [[1440, 900], [390, 844]]) {
  test(`data coverage and lineage at ${width}px`, async ({ page }) => {
    const errors: string[] = []
    const external: string[] = []
    await page.setViewportSize({ width, height })
    page.on('pageerror', error => errors.push(error.message))
    page.on('console', item => { if (item.type() === 'error') errors.push(item.text()) })
    page.on('request', request => {
      if (new URL(request.url()).origin !== 'http://127.0.0.1:5173') external.push(request.url())
    })
    await page.goto('/data')
    await expect(page.getByRole('heading', { name: '数据', exact: true })).toBeVisible()
    await expect(page.getByRole('button', { name: '导入数据' })).toBeEnabled()
    const cards = page.getByRole('region', { name: '数据集列表' }).getByRole('button', { name: /seeded-demo/ })
    await expect(cards).toHaveCount(2)
    await expect(cards.first()).toContainText('seeded-demo')
    await expect(cards.first()).toContainText('归档运行')
    await expect(cards.first()).toContainText('版本 v001')
    await expect(cards.first()).toContainText('混合范围')
    await expect(cards.first()).toContainText('300–1,144 行 · 1–4 标的 · 4 运行')
    await expect(cards.first()).toContainText('质量 见详情')
    const matrix = page.getByRole('table', { name: '月度覆盖矩阵' })
    await expect(matrix.getByRole('rowheader')).toHaveText([
      'SYNTH_ALPHA', 'SYNTH_BETA', 'SYNTH_DEFENSIVE', 'SYNTH_VOLATILE',
    ])
    await expect(matrix.getByRole('columnheader')).toHaveCount(15)
    await expect(matrix.getByRole('cell')).toHaveCount(56)
    const total = (await matrix.getByRole('cell').allTextContents()).reduce((sum, cell) => sum + Number(cell), 0)
    expect(total).toBe(1185)
    const quality = page.getByRole('region', { name: '质量摘要' })
    await expect(quality).toContainText('通过（样本）')
    await expect(quality).toContainText('基于演示样本计算')
    const lineage = page.getByRole('region', { name: '反向血缘' })
    await expect(lineage.getByRole('link')).toHaveCount(4)
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
    mkdirSync(output, { recursive: true })
    await page.screenshot({ path: resolve(output, `data-${width}.png`), fullPage: true })

    if (width === 390) {
      const scroller = page.getByRole('group', { name: '按标的和月份查看覆盖' })
      await scroller.scrollIntoViewIfNeeded()
      await scroller.evaluate(el => { el.scrollLeft = el.scrollWidth })
      expect(await scroller.evaluate(el => el.scrollLeft)).toBeGreaterThan(0)
      await expect(matrix.getByRole('columnheader', { name: '2024-02' })).toBeInViewport()
      await expect(matrix.getByRole('rowheader', { name: 'SYNTH_ALPHA' })).toBeInViewport()
    }
    await cards.nth(1).click()
    await expect(lineage.getByRole('link')).toHaveCount(1)
    const factor = lineage.getByRole('link', { name: /run-factor-demo/ })
    await expect(factor).toHaveAttribute('href', '/runs/run-factor-demo')
    await factor.click()
    await expect(page).toHaveURL(/\/runs\/run-factor-demo$/)
    await expect(page.getByRole('heading', { name: '5 日收益率 · basic.return_5d', exact: true })).toBeVisible()
    await expect(page.getByRole('region', { name: '结论指标' }).getByRole('button', { name: /· 样本不足$/ })).toHaveCount(6)
    expect(errors).toEqual([])
    expect(external).toEqual([])
    console.log(`data ${width}: 4 symbols, 56 coverage cells, 1185 observed days, 0 errors, 0 external requests`)
  })
}



test('local catalog search, reverse lineage and registry metadata', async ({ page }) => {
  const live = process.env.WEB_LOCAL_SCREENSHOTS === '1'
  const id = 'acceptance_20261106_upload'
  const paths = [
    '/api/datasets',
    '/api/datasets/local-daily?version=qfq',
    '/api/datasets/local-daily/symbols?q=000001&limit=20',
    `/api/datasets/${id}?version=v001`,
  ]
  if (!live) {
    const { execFileSync } = await import('node:child_process')
    const responses = JSON.parse(execFileSync('python', ['-m', 'tests.web_market_fixture', ...paths],
      {cwd: resolve('..'), encoding: 'utf-8'}))
    for (const path of paths) await page.route(url => url.pathname + url.search === path,
      route => route.fulfill({ json: responses[path] }))
  }
  const errors: string[] = []
  const external: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  page.on('console', message => { if (message.type() === 'error') errors.push(message.text()) })
  page.on('request', request => {
    if (new URL(request.url()).origin !== 'http://127.0.0.1:5173') external.push(request.url())
  })
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.goto('/data?dataset=local-daily&version=qfq')
  const cards = page.getByRole('region', { name: '数据集列表' })
  await expect(cards.getByRole('button', { name: /local-daily/ })).toContainText(
    live ? '5,844 标的 · 9 运行' : '1 标的 · 1 运行')
  await expect(cards.getByRole('button', { name: /local-daily/ })).toContainText('本地行情')
  await expect(cards.getByRole('button', { name: /local-daily/ })).toContainText('质量 未记录')
  const localCard = cards.getByRole('button', { name: /local-daily/ })
  await expect(localCard).toContainText(live
    ? /最新 \d{8} · 当前 5,573\/5,844（95\.36%）/
    : '最新 20240226 · 当前 1/1（100.00%）')
  await expect(localCard).not.toContainText('截至')
  if (live) {
    await expect(localCard.getByText('局部更新', { exact: true })).toBeVisible()
    await expect(localCard).toContainText('有效覆盖 5,573/5,573 · 排除 352（退市 344、目标日无上游行情 8）')
  } else {
    await expect(localCard.getByText('局部更新', { exact: true })).toHaveCount(0)
  }
  const classification = page.getByRole('region', { name: '覆盖分类' })
  await expect(classification).toContainText(live ? '5,573/5,573' : '1/1')
  const catalog = page.getByRole('region', { name: '本地标的目录' })
  await expect(catalog.getByRole('link')).toHaveCount(live ? 20 : 1)
  await expect(page.getByRole('table', { name: '月度覆盖矩阵' })).toHaveCount(0)
  const lineage = page.getByRole('region', { name: '反向血缘' })
  const runId = live ? 'run-real-000001' : 'run-test-local-watch'
  if (live) {
    await expect(lineage.getByRole('link')).toHaveCount(9)
    await expect(lineage.locator('a[href="/runs/run-factor-strategy"]')).toBeVisible()
    await expect(lineage.locator('a[href="/runs/run-real-factor-30-vol"]')).toBeVisible()
    await expect(lineage.locator(`a[href="/runs/${runId}"]`)).toBeVisible()
  } else {
    await expect(lineage.getByRole('link')).toHaveAttribute('href', `/runs/${runId}`)
  }
  const out = resolve('../docs/visual/assets/step-m11')
  if (live) {
    mkdirSync(out, { recursive: true })
    await page.screenshot({path: resolve(out, 'data-local-1440.png'), fullPage:true})
  }

  await catalog.getByRole('searchbox', { name: '搜索标的' }).fill('000001')
  const results = catalog.getByRole('link')
  await expect(results).toHaveCount(1)
  await expect(results).toHaveAttribute('href', '/watch?symbol=000001.SZ&source=local')
  await cards.getByRole('button', { name: new RegExp(id) }).click()
  await expect(cards.getByRole('button', { name: new RegExp(id) })).toContainText('仅清单')
  await expect(page.getByRole('region', { name: '质量摘要' })).toContainText('需复核')
  await expect(page.getByRole('region', { name: '来源与能力' })).toContainText('数据文件不可用')
  await expect(catalog).toHaveCount(0)
  await expect(page.getByRole('table', { name: '月度覆盖矩阵' })).toHaveCount(0)
  if (live) await page.screenshot({path: resolve(out, 'data-registry-1440.png'), fullPage:true})
  await page.setViewportSize({width: 390, height: 844})
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390)
  if (live) {
    await cards.getByRole('button', { name: /local-daily/ }).click()
    await lineage.locator(`a[href="/runs/${runId}"]`).click()
    await expect(page.getByRole('region', { name: '结论指标' }).getByRole('button', { name: /溯源/ })).toHaveCount(6)
    await expect(page.locator('.js-plotly-plot .svg-container')).toHaveCount(5)
    await expect(page.getByRole('region', { name: '策略明细' }).locator('tbody tr')).toHaveCount(5)
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390)
  }
  expect(errors).toEqual([])
  expect(external).toEqual([])
})

