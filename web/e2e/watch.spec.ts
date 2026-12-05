import { expect, test } from '@playwright/test'
import { mkdirSync } from 'node:fs'
import { resolve } from 'node:path'

const output = resolve('../docs/visual/assets/step-m6')
const m14 = resolve('../docs/visual/assets/step-m14')
for (const width of [1440, 390]) {
  test(`watch terminal at ${width}`, async ({ page }) => {
    const height = width === 1440 ? 900 : 844
    await page.setViewportSize({ width, height })
    const errors: string[] = []
    const external: string[] = []
    page.on('pageerror', error => errors.push(error.message))
    page.on('console', message => { if (message.type() === 'error') errors.push(message.text()) })
    await page.route('**/*', route => {
      if (new URL(route.request().url()).origin === 'http://127.0.0.1:5173') return route.continue()
      external.push(route.request().url())
      return route.abort()
    })

    const response = page.waitForResponse(res => res.url().includes('/api/watch/SYNTH_SINGLE'))
    await page.goto('/watch')
    expect((await response).status()).toBe(200)
    const quote = page.getByLabel('报价', { exact: true })
    await expect(quote.getByLabel('最新价')).toHaveText('108.28')
    await expect(quote.getByLabel('成交量', { exact: true })).toHaveText('149,089')
    await expect(quote.getByLabel('成交额', { exact: true })).toHaveText('—')
    await expect(quote.getByText('成交额缺失', { exact: true })).toBeVisible()

    const panes = page.getByLabel('行情图表')
    const price = panes.getByRole('region', { name: '价格', exact: true })
    const volume = panes.getByRole('region', { name: '成交量', exact: true })
    const study = panes.getByRole('region', { name: 'MACD', exact: true })
    for (const pane of [price, volume, study]) {
      await expect(pane.locator('.tv-lightweight-charts')).toBeInViewport()
    }
    const axes = await panes.locator('.tv-lightweight-charts tr:first-child td:last-child').evaluateAll(
      cells => cells.map(cell => cell.getBoundingClientRect().width),
    )
    expect(axes).toEqual([64, 64, 64])
    const timeAxes = await panes.locator('.tv-lightweight-charts tr:nth-child(2) td:nth-child(2)').evaluateAll(
      cells => cells.map(cell => cell.getBoundingClientRect().height),
    )
    expect(timeAxes).toHaveLength(3)
    expect(timeAxes.slice(0, 2)).toEqual([0, 0])
    expect(timeAxes[2]).toBeGreaterThan(0)
    await expect(page.getByRole('link', { name: 'TradingView', exact: true })).toHaveCount(1)
    expect(await page.evaluate(() => ({ width: innerWidth, scroll: document.documentElement.scrollWidth })))
      .toEqual({ width, scroll: width })
    const inspector = page.getByRole('complementary', { name: '行情检查器', includeHidden: true })
    if (width === 1440) {
      await expect(inspector).toHaveCSS('width', '280px')
      await expect(quote).toHaveCSS('height', '56px')
    } else {
      await expect(inspector).toBeHidden()
      await page.getByRole('button', { name: '检查器', exact: true }).click()
      await expect(page.getByRole('dialog', { name: '行情检查器' }).getByText('数据质量 · 通过')).toBeVisible()
      await page.getByRole('button', { name: '关闭', exact: true }).click()
    }

    const recent = page.getByRole('region', { name: '最近 20 条事件' })
    await expect(recent.getByRole('button')).toHaveCount(20)
    mkdirSync(output, { recursive: true })
    await page.screenshot({ path: resolve(output, `watch-${width}.png`) })
    const latestEvent = recent.getByRole('button', { name: /2023-12-28.*卖出成交/ })
    await latestEvent.click()
    const details = page.getByRole('dialog', { name: '成交事件' })
    await expect(details).toContainText('fill-0024')
    await expect(details).toContainText('114.02')
    await expect(page.getByTestId('event-highlight')).toBeVisible()
    await details.getByRole('button', { name: '关闭', exact: true }).click()
    await expect(latestEvent).toHaveAttribute('aria-pressed', 'true')

    // Hit-test the marker at the selected bar using actual canvas pointer input.
    const plot = price.locator('.tv-lightweight-charts tr:first-child td:nth-child(2) canvas').last()
    const plotBox = (await plot.boundingBox())!
    const focusBox = (await page.getByTestId('event-highlight').boundingBox())!
    const pricePath = price.locator('.tv-lightweight-charts')
    await pricePath.scrollIntoViewIfNeeded()
    const top = (await plot.boundingBox())!.y
    for (let offset = 18; offset < plotBox.height - 18; offset += 3) {
      await page.mouse.click(focusBox.x, top + offset)
      if (await details.isVisible()) break
    }
    await expect(details).toBeVisible()
    await expect(details).toContainText('fill-0024')
    await details.getByRole('button', { name: '关闭', exact: true }).click()

    await page.getByRole('button', { name: '指标 · MACD' }).click()
    const settings = page.getByRole('dialog', { name: '图表设置' })
    await settings.getByRole('button', { name: 'RSI', exact: true }).click()
    await settings.getByRole('button', { name: '关闭', exact: true }).click()
    await expect(panes.getByRole('region', { name: 'RSI', exact: true })).toContainText('38.56')
    await page.getByRole('button', { name: '事件层' }).click()
    await expect(page.getByTestId('event-highlight')).toBeHidden()
    await page.getByRole('button', { name: '近1月' }).click()
    await expect(page.getByText('约 21 根', { exact: true })).toBeVisible()
    console.log(`watch ${width}: right axes ${axes.join('/')}; time axes ${timeAxes.join('/')}; console errors ${errors.length}; external requests ${external.length}`)
    expect(errors).toEqual([])
    expect(external).toEqual([])
  })
}

for (const [period, label, expectedBars] of [['1w', '周', 61], ['1m', '月', 14] ] as const) {
  test(`watch ${label} bars at 1440`, async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 })
    const errors: string[] = []
    const external: string[] = []
    page.on('pageerror', error => errors.push(error.message))
    page.on('console', message => { if (message.type() === 'error') errors.push(message.text()) })
    page.on('request', request => {
      if (new URL(request.url()).origin !== 'http://127.0.0.1:5173') external.push(request.url())
    })
    await page.goto('/watch')
    const periodResponse = page.waitForResponse(response =>
      response.url().includes(`/api/watch/SYNTH_SINGLE`) && response.url().includes(`bar_period=${period}`))
    await page.getByRole('button', { name: label, exact: true }).click()
    const response = await periodResponse
    expect(response.status()).toBe(200)
    const payload = await response.json()
    expect(payload.context.bar_period).toBe(period)
    expect(payload.payload.bars).toHaveLength(expectedBars)
    await expect(page.getByRole('button', { name: label, exact: true })).toHaveAttribute('aria-pressed', 'true')
    await expect(page.getByText(`约 ${expectedBars} 根`, { exact: true })).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(1440)
    mkdirSync(m14, { recursive: true })
    await page.screenshot({ path: resolve(m14, `watch-${period === '1w' ? 'week' : 'month'}-1440.png`), fullPage: true })
    expect(errors).toEqual([])
    expect(external).toEqual([])
  })
}

for (const [period, label, expectedBars] of [['1w', '周', 61], ['1m', '月', 14]] as const) {
test(`watch ${label} bars stay readable on 390px`, async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  const errors: string[] = []
  const external: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  page.on('console', message => { if (message.type() === 'error') errors.push(message.text()) })
  page.on('request', request => {
    if (new URL(request.url()).origin !== 'http://127.0.0.1:5173') external.push(request.url())
  })
  await page.goto('/watch')
  const response = page.waitForResponse(result =>
    result.url().includes('/api/watch/SYNTH_SINGLE') && result.url().includes(`bar_period=${period}`))
  await page.getByRole('button', { name: label, exact: true }).click()
  expect((await response).status()).toBe(200)
  await expect(page.getByText(`约 ${expectedBars} 根`, { exact: true })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390)
  mkdirSync(m14, { recursive: true })
  await page.screenshot({ path: resolve(m14, `watch-${period === '1w' ? 'week' : 'month'}-390.png`), fullPage: true })
  expect(errors).toEqual([])
  expect(external).toEqual([])
})
}



for (const width of [1440, 390]) {
  test(`searches local daily bars at ${width}px`, async ({page}) => {
    await page.setViewportSize({width, height: width === 1440 ? 900 : 844})
    const errors: string[] = []
    const external: string[] = []
    page.on('pageerror', error => errors.push(error.message))
    page.on('console', message => { if (message.type() === 'error') errors.push(message.text()) })
    page.on('request', request => {
      if (new URL(request.url()).origin !== 'http://127.0.0.1:5173') external.push(request.url())
    })
    const live = process.env.WEB_LOCAL_SCREENSHOTS === '1'
    const paths = [
      '/api/watch/symbols?q=000001&limit=20',
      '/api/watch/000001.SZ?source=local&bar_period=1d',
    ]
    if (!live) {
      const { execFileSync } = await import('node:child_process')
      const responses = JSON.parse(execFileSync('python', ['-m', 'tests.web_market_fixture', ...paths],
        {cwd: resolve('..'), encoding: 'utf-8'}))
      for (const path of paths) await page.route(url => url.pathname + url.search === path,
        route => route.fulfill({ json: responses[path] }))
    }

    await page.goto('/watch')
    await expect(page.getByLabel('报价', {exact: true}).getByText('演示', {exact:true})).toBeVisible()
    const search = page.getByRole('searchbox', {name: '搜索本地标的'})
    await search.fill('000001')
    const symbol = page.getByRole('button', {name: '000001.SZ', exact:true})
    await expect(symbol).toBeVisible()
    const result = page.waitForResponse(res => res.url().includes(paths[1]))
    await symbol.click()
    await expect(page).toHaveURL(/\/watch\?symbol=000001\.SZ&source=local$/)
    const response = await result
    expect(response.status()).toBe(200)
    const watch = await response.json()
    expect(watch.payload.bars).toHaveLength(300)
    expect(watch.quality.status).toBe('通过')
    expect(watch.quote.date).toBe(live ? watch.context.as_of : '2024-02-26')
    const quote = page.getByLabel('报价', {exact: true})
    await expect(quote.getByText('本地行情', {exact: true})).toBeVisible()
    await expect(quote.getByLabel('最新价')).toHaveText(live ? watch.quote.close.toFixed(2) : '108.28')
    await expect(page.locator('.tv-lightweight-charts')).toHaveCount(3)
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
    if (live) {
      const out = resolve('../docs/visual/assets/step-m11')
      mkdirSync(out, {recursive: true})
      await page.screenshot({path: resolve(out, `watch-real-${width}.png`), fullPage:true})
    }
    expect(errors).toEqual([])
    expect(external).toEqual([])
    console.log(`local watch ${width}: 300 bars, ${watch.events.length} fills, 0 errors, 0 external requests`)
  })
}


for (const width of [1440, 390]) {
  test(`watchlist quotes and selection at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: width === 1440 ? 900 : 844 })
    const errors: string[] = []
    const external: string[] = []
    page.on('pageerror', error => errors.push(error.message))
    page.on('console', message => { if (message.type() === 'error') errors.push(message.text()) })
    page.on('request', request => {
      if (new URL(request.url()).origin !== 'http://127.0.0.1:5173') external.push(request.url())
    })
    const { execFileSync } = await import('node:child_process')
    const endpoint = '/api/watch/watchlist'
    const paths = [endpoint, ...['000001.SZ', '600000.SH'].map(id => `/api/watch/${id}?source=local&bar_period=1d`)]
    const responses = JSON.parse(execFileSync('python', ['-m', 'tests.web_market_fixture', ...paths],
      { cwd: resolve('..'), encoding: 'utf-8' }))
    for (const path of paths) await page.route(url => url.pathname + url.search === path,
      route => route.fulfill({ json: responses[path] }))

    await page.goto('/watch')
    const watchlist = page.getByRole('region', { name: '自选日线' })
    const first = watchlist.getByRole('button', { name: '查看 000001.SZ' })
    const second = watchlist.getByRole('button', { name: '查看 600000.SH' })
    const unknown = watchlist.getByRole('button', { name: '查看 UNKNOWN' })
    await expect(first).toContainText('最新 108.28')
    await expect(first).toContainText('截至 2024-02-26')
    await expect(first).toContainText(/涨跌 [+-]?\d+\.\d{2}%/)
    await expect(unknown).toBeDisabled()
    await expect(unknown).toContainText('无可用日线')
    await first.click()
    await expect(page).toHaveURL(/\/watch\?symbol=000001\.SZ&source=local$/)
    await expect(first).toHaveAttribute('aria-pressed', 'true')
    await second.click()
    await expect(page).toHaveURL(/\/watch\?symbol=600000\.SH&source=local$/)
    await expect(first).toHaveAttribute('aria-pressed', 'false')
    await expect(second).toHaveAttribute('aria-pressed', 'true')
    const quote = page.getByLabel('报价', { exact: true })
    await expect(quote).toContainText('600000.SH')
    await expect(quote.getByLabel('最新价')).toHaveText('108.28')
    await expect(page.locator('.tv-lightweight-charts')).toHaveCount(3)
    if (width === 390) {
      const list = watchlist.getByRole('list', { name: '自选标的列表' })
      expect(await list.evaluate(node => {
        node.scrollLeft = node.scrollWidth
        const last = node.querySelector('li:last-child')!.getBoundingClientRect()
        const viewport = node.getBoundingClientRect()
        const available = node.scrollLeft > 0 && last.left >= viewport.left && last.right <= viewport.right
        node.scrollLeft = 0
        return available
      })).toBe(true)
    }
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
    const out = resolve('../docs/visual/assets/step-m22')
    mkdirSync(out, { recursive: true })
    await page.screenshot({ path: resolve(out, `watch-watchlist-${width}.png`), fullPage: true })

    await page.route('**/api/watch/watchlist', route => route.fulfill({ json: { items: [] } }))
    await page.reload()
    await expect(watchlist.getByText('暂无自选标的')).toBeVisible()
    await expect(watchlist.getByRole('button')).toHaveCount(0)
    expect(errors).toEqual([])
    expect(external).toEqual([])
  })
}
