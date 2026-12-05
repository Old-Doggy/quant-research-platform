import { test, expect } from '@playwright/test'
import { mkdirSync } from 'node:fs'
import { resolve } from 'node:path'

const output = resolve('../docs/visual/assets/step-m3')

test('factor draft runs and links to the archived portfolio and thread', async ({ page, request }) => {
  expect((await request.get('/api/runs/run-factor-strategy')).status()).toBe(200)
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.goto('/runs/run-real-factor-30')
  await page.getByRole('button', { name: '生成策略草案' }).click()
  const drawer = page.getByRole('dialog', { name: '生成策略草案' })
  await expect(drawer.getByRole('spinbutton', { name: '选股数' })).toHaveValue('10')
  await drawer.getByRole('button', { name: '生成草案' }).click()
  const details = drawer.getByRole('region', { name: '草案详情' })
  await expect(details).toContainText('run-real-factor-30')
  await expect(details).toContainText('basic.return_5d')
  await expect(details).toContainText('local-daily')
  await expect(details).toContainText('data-230afb920')
  await expect(details).toContainText('待确认执行口径')
  await expect(details).not.toContainText('期末净值')
  await drawer.getByRole('button', { name: '运行草案' }).click()
  await drawer.getByRole('link', { name: '查看组合结果' }).click()
  await expect(page).toHaveURL(/\/runs\/run-factor-strategy$/)
  await expect(page.getByRole('heading', { name: '因子策略 · 30 标的 · Top 10' })).toBeVisible()
  await expect(page.getByText('现金与市值已对账').first()).toBeVisible()
  await page.goto('/threads/th-run-real-factor-30')
  await expect(page.getByRole('list', { name: '显式派生关系' })).toHaveText(
    '因子运行 · 5 日收益率因子 → 策略运行 · 因子策略 · 30 标的 · Top 10',
  )
  await expect(page.getByRole('list', { name: '显式派生关系' })
    .getByRole('link', { name: '策略运行 · 因子策略 · 30 标的 · Top 10' }))
    .toHaveAttribute('href', '/runs/run-factor-strategy')
  const m21 = resolve('../docs/visual/assets/step-m21')
  mkdirSync(m21, { recursive: true })
  await page.screenshot({ path: resolve(m21, 'thread-real-1440.png'), fullPage: true })
})

for (const [width, height] of [[1440, 900], [390, 844]]) {
  test(`factor results at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height })
    const errors: string[] = []
    const external: string[] = []
    let viewRequests = 0
    page.on('pageerror', error => errors.push(error.message))
    page.on('console', message => {
      if (message.type() === 'error') errors.push(message.text())
    })
    await page.route('**/*', route => {
      const url = new URL(route.request().url())
      if (url.origin !== 'http://127.0.0.1:5173') {
        external.push(url.href)
        return route.abort()
      }
      if (url.pathname === '/api/runs/run-factor-demo/view') viewRequests += 1
      return route.continue()
    })

    const listing = page.waitForResponse(response => response.url().endsWith('/api/runs?kind=factor'))
    await page.goto('/factors')
    expect((await listing).status()).toBe(200)
    const run = page.getByRole('link', { name: /run-factor-demo/ })
    await expect(run).toBeVisible()
    await expect(run).toContainText('截至 2024-02-26')
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
    mkdirSync(output, { recursive: true })
    if (width === 1440) await page.screenshot({ path: resolve(output, 'factors-list-1440.png') })

    await run.click()
    await expect(page).toHaveURL(/\/runs\/run-factor-demo$/)
    await expect(page.getByRole('heading', { name: /basic\.return_5d/ })).toBeVisible()
    const metrics = page.getByRole('region', { name: '结论指标' })
    await expect(metrics.getByRole('button', { name: /溯源/ })).toHaveCount(6)
    await expect(metrics.locator('[data-sample-limited="true"]')).toHaveCount(6)
    for (const name of ['IC 均值', 'ICIR', '正 IC 占比']) {
      await expect(metrics.getByRole('button', { name: `${name} · 样本不足` })).toBeVisible()
    }
    await expect(page.getByText('样本不足，仅供流程演示', { exact: false }).first()).toBeVisible()
    await expect(page.getByText('PIT 未验证', { exact: true })).toBeVisible()
    await expect(page.getByRole('region', { name: 'IC 时序' }).locator('.js-plotly-plot .main-svg').first()).toBeVisible()
    for (const name of ['IC 分布', '月度 IC', '分组累计', '换手', '分位平均收益']) {
      const evidence = page.getByRole('region', { name, exact: true })
      await expect(evidence.locator('.js-plotly-plot .main-svg').first()).toBeVisible()
      await expect(evidence.getByText('样本不足，仅供流程演示', { exact: false })).toBeVisible()
    }
    const plots = page.locator('.js-plotly-plot')
    await expect(plots).toHaveCount(6)
    const visibleModebars = page.locator('.modebar:visible')
    await expect(visibleModebars).toHaveCount(0)
    console.log(`factor ${width}: ${await visibleModebars.count()} visible modebars`)

    const guardedValues = metrics.locator('[data-sample-limited="true"] [class*="_metricValue_"]')
    const guardedDetails = metrics.locator('[data-sample-limited="true"] [class*="_metricSub_"]')
    await expect(guardedValues).toHaveCount(6)
    for (const value of await guardedValues.all()) {
      await expect(value).toBeVisible()
      await expect(value).toHaveCSS('opacity', '1')
      await expect(value).toHaveCSS('color', 'rgb(90, 107, 128)')
    }
    for (const detail of await guardedDetails.all()) {
      await expect(detail).toHaveCSS('opacity', '1')
      await expect(detail).toHaveCSS('color', 'rgb(90, 107, 128)')
    }
    console.log(`factor ${width}: ${await guardedValues.count()} visible guarded values in accessible muted text`)

    const groups = page.getByRole('region', { name: '分组累计', exact: true })
    await expect(groups.locator('.legendtext')).toHaveText(['低组', '高组'])
    await expect(groups.getByText('高组较低组', { exact: false })).toBeVisible()
    console.log('group legend', await groups.locator('.legendtext').allTextContents())

    if (width === 390) {
      for (const name of ['IC 时序', '换手', '分组累计']) {
        const ticks = page.getByRole('region', { name, exact: true }).locator('.xtick text:visible')
        await expect(ticks.nth(1)).toBeVisible()
        const boxes = await ticks.evaluateAll(labels => labels.map(label => {
          const { left, right, top, bottom } = label.getBoundingClientRect()
          return { text: label.textContent, left, right, top, bottom }
        }).sort((a, b) => a.left - b.left))
        const overlaps = boxes.slice(1).filter((box, index) => {
          const previous = boxes[index]
          return box.left < previous.right && box.top < previous.bottom && previous.top < box.bottom
        })
        console.log(`390 ${name} x ticks`, boxes.map(({ text, left, right }) =>
          [text, Number(left.toFixed(1)), Number(right.toFixed(1))]))
        expect(overlaps, `${name} adjacent x-axis tick boxes`).toEqual([])
      }
    }
    await expect(page.locator('tbody tr')).toHaveCount(25)
    await expect(page.getByRole('tab', { name: 'IC 明细' })).toHaveAttribute('aria-selected', 'true')
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
    await page.screenshot({ path: resolve(output, `factor-${width}.png`), fullPage: true })

    await metrics.getByRole('button', { name: 'ICIR · 样本不足' }).focus()
    await expect(page.getByRole('tooltip')).toHaveText('样本不足（4 只标的）')
    await metrics.getByRole('button', { name: 'ICIR · 样本不足' }).press('Escape')
    await page.getByRole('button', { name: 'ICIR溯源' }).click()
    await expect(page.getByRole('dialog', { name: '运行溯源' })).toBeVisible()
    if (width === 390) expect((await page.getByRole('dialog').boundingBox())?.width).toBe(390)
    await page.getByRole('button', { name: '关闭' }).click()
    await page.locator('tbody tr').first().press('Enter')
    await expect(page.getByRole('dialog', { name: 'IC 记录' })).toBeVisible()
    await page.getByRole('button', { name: '关闭' }).click()
    await page.getByRole('tab', { name: '分组与样本' }).click()
    await expect(page.getByText('分组数 2，每日最低有效截面要求 2 只。')).toBeVisible()
    await page.getByRole('tab', { name: '限制' }).click()
    await expect(page.getByText('标签时点已检查，尾部缺失标签保留。')).toBeVisible()

    expect(viewRequests).toBe(1)
    expect(errors).toEqual([])
    expect(external).toEqual([])
    console.log(`factor ${width}x${height}: ${viewRequests} view request, ${errors.length} errors, ${external.length} external requests`)
  })
}


test('factor diagnostics and dated IC drilldown', async ({ page }) => {
  await page.setViewportSize({ width:1440, height:900 })
  const m9 = resolve('../docs/visual/assets/step-m9')
  mkdirSync(m9, { recursive:true })
  const errors: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  page.on('console', message => { if (message.type() === 'error') errors.push(message.text()) })
  await page.goto('/runs/run-factor-demo')
  const qq = page.getByRole('region', { name:'IC 分布', exact:true })
  await expect(qq.getByText('IC QQ', { exact:true })).toBeVisible()
  await expect(qq.locator('.scatterlayer path.point')).toHaveCount(290)
  await qq.screenshot({ path:resolve(m9,'factor-qq-1440.png') })
  const groups = page.getByRole('region', { name:'分位平均收益', exact:true })
  await expect(groups.locator('.xtick text')).toHaveText(['低组','高组'])
  await expect(groups.locator('.barlayer path')).toHaveCount(2)
  await expect(groups).toContainText('样本不足')
  await groups.screenshot({ path:resolve(m9,'factor-quantile-1440.png') })

  const response = page.waitForResponse(result => result.url().includes('/tables/ic?date='))
  const point = page.getByRole('region', { name:'IC 时序', exact:true }).locator('.scatterlayer path.point').nth(100)
  await point.click({force:true})
  const result = await response
  expect(result.status()).toBe(200)
  const section = await result.json()
  const drawer = page.getByRole('dialog', { name:`IC 截面 · ${section.date}` })
  await expect(drawer.getByRole('columnheader')).toHaveText(['标的','因子值','前瞻标签','截面排名'])
  expect(section.rows.length).toBeGreaterThan(0)
  await expect(drawer.locator('tbody tr')).toHaveCount(section.rows.length)
  await expect(drawer.locator('tbody tr').first()).toContainText(section.rows[0].symbol)
  expect(errors).toEqual([])
  await page.screenshot({ path:resolve(m9,'factor-drilldown-1440.png') })
})

for (const [width, height] of [[1440, 900], [390, 844]]) {
  test(`real factor IC decay at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height })
    const errors: string[] = []
    const external: string[] = []
    page.on('pageerror', error => errors.push(error.message))
    page.on('console', message => { if (message.type() === 'error') errors.push(message.text()) })
    page.on('request', request => {
      if (new URL(request.url()).origin !== 'http://127.0.0.1:5173') external.push(request.url())
    })
    await page.goto('/runs/run-real-factor-decay')
    await expect(page.getByRole('heading', { name: 'CSI300 30 标的 · IC 衰减（1/5/10/20日）' })).toBeVisible()
    await expect(page.getByText('1/5/10/20日', { exact: true })).toBeVisible()
    const metrics = page.getByRole('region', { name: '结论指标' })
    await expect(metrics.getByRole('button', { name: /溯源/ })).toHaveCount(6)
    const decay = page.getByRole('region', { name: 'IC 衰减', exact: true })
    await expect(decay.locator('.main-svg').first()).toBeVisible()
    await expect(decay).toContainText('1日 0.009')
    await expect(decay).toContainText('5日 0.010')
    await expect(decay).toContainText('10日 -0.002')
    await expect(decay).toContainText('20日 0.047')
    await expect(page.locator('.js-plotly-plot')).toHaveCount(7)
    await expect(page.locator('.modebar:visible')).toHaveCount(0)
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
    const output = resolve('../docs/visual/assets/step-m15')
    mkdirSync(output, { recursive: true })
    await page.screenshot({ path: resolve(output, `factor-ic-decay-${width}.png`), fullPage: true })
    expect(errors).toEqual([])
    expect(external).toEqual([])
  })
}
