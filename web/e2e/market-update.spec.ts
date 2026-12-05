import { expect, test } from '@playwright/test'

for (const [width, height] of [[1440, 900], [390, 844]]) {
  test(`market update drawer and cancellation at ${width}px`, async ({ page }) => {
    const errors: string[] = []
    const external: string[] = []
    await page.setViewportSize({ width, height })
    page.on('pageerror', error => errors.push(error.message))
    page.on('console', message => { if (message.type() === 'error') errors.push(message.text()) })
    page.on('request', req => {
      if (new URL(req.url()).origin !== 'http://127.0.0.1:5173') external.push(req.url())
    })
    const statusResponse = await page.request.get('/api/market/update/status')
    expect(statusResponse.ok()).toBeTruthy()
    const inventory = await statusResponse.json()
    const localPath = '/api/datasets/local-daily?version=qfq'
    const localResponse = await page.request.get(localPath)
    expect(localResponse.ok()).toBeTruthy()
    const local = await localResponse.json()
    // Freeze both views at one real inventory snapshot while the updater is running.
    const coverage = local
    await page.route(url => url.pathname + url.search === localPath, route => route.fulfill({ json: local }))
    const currentCount = coverage.current_count ?? coverage.latest_count
    const coverageText = `${currentCount.toLocaleString('zh-CN')}/${coverage.total_symbols.toLocaleString('zh-CN')}（${(currentCount / coverage.total_symbols * 100).toFixed(2)}%）`
    const provider = { available: true, reason: null }
    let state = 'running'
    let started = false
    const final = { ...inventory.last_success, state: 'succeeded', provider: 'tushare', done: 5924, total: 5924,
      skipped: 167, failed: 0, error_count: 0, errors: [], current_symbol: null, current_date: null, eta_seconds: null }
    const job = () => ({
      job_id: 'test-job', state, provider: 'akshare', done: 1, total: 3, current_symbol: '000002.SZ',
      current_date: null, dates_done: null, dates_total: null, eta_seconds: state === 'running' ? 120 : null,
      updated_symbols: 0, skipped: 1, failed: 1, error_count: 1,
      errors: [{ item: '000003.SZ', message: '测试夹具：因子缺失' }], finished_at: null,
    })
    await page.route('**/api/market/update/**', route => {
      const path = new URL(route.request().url()).pathname
      if (path.endsWith('/status')) return route.fulfill({ json: {
        latest: started ? job() : final, busy: started && state === 'running',
        daily_coverage: coverage, last_success: final, schedule: inventory.schedule,
        providers: { auto: provider, akshare: provider, baostock: provider,
          tushare: { available: false, reason: '未设置 TUSHARE_TOKEN' } },
      } })
      if (path.endsWith('/cancel')) {
        state = 'cancelled'
        return route.fulfill({ status: 202, json: { cancel_requested: true } })
      }
      return route.fulfill({ json: job() })
    })
    await page.route('**/api/market/update', route => {
      expect(route.request().postDataJSON()).toMatchObject({ source: 'akshare', universe: 'existing', mode: 'incremental', workers: 2 })
      started = true
      return route.fulfill({ status: 202, json: job() })
    })
    await page.goto('/data')
    await expect(page.getByRole('table', { name: '月度覆盖矩阵' })).toBeVisible()
    const trigger = page.getByRole('button', { name: '更新行情', exact: true })
    await trigger.click()
    const card = page.getByRole('button', { name: /local-daily/, includeHidden: true })
    await expect(card).toHaveAttribute('aria-pressed', 'true')
    await expect(card).toContainText(`最新 ${coverage.latest_date ?? '—'} · 当前 ${coverageText}`)
    await expect(card).not.toContainText('截至')
    if (coverage.freshness === 'partial') await expect(card.getByText('局部更新')).toBeVisible()
    await expect(page.getByText('按文件末日统计', { exact: false })).toBeVisible()
    await expect(page.getByRole('list', { name: '本地标的', includeHidden: true })
      .getByRole('link', { includeHidden: true })).toHaveCount(20)
    await expect(page.getByText('SYNTH_ALPHA', { exact: true })).toHaveCount(0)
    await expect(page.getByRole('table', { name: '月度覆盖矩阵', includeHidden: true })).toHaveCount(0)
    const drawer = page.getByRole('dialog', { name: '更新行情' })
    await expect(drawer.getByLabel('范围')).toHaveValue('tracking')
    await expect(drawer.getByRole('option', { name: '跟踪池（CSI300 300 + 自选）' })).toBeAttached()
    await drawer.getByLabel('范围').selectOption('all')
    await expect(drawer).toContainText('在后台运行，可先使用已有数据')
    await expect(drawer).toContainText('全市场首轮预计耗时为小时–天级')
    await expect(drawer).toContainText('日更建议 Tushare')
    await drawer.getByLabel('范围').selectOption('tracking')
    const field = (name: string) => drawer.locator('dl div')
      .filter({ has: page.getByText(name, { exact: true }) }).locator('dd')
    await expect(field('最新')).toHaveText(coverage.latest_date ?? '暂无')
    await expect(field('当前')).toHaveText(coverageText)
    if (coverage.eligible_count != null) {
      const eligible = `有效覆盖 ${coverage.eligible_current_count.toLocaleString('zh-CN')}/${coverage.eligible_count.toLocaleString('zh-CN')}`
      await expect(drawer).toContainText(eligible)
      await expect(card).toContainText(eligible)
    }
    await expect(drawer.getByRole('region', { name: '每日调度' })).toContainText('日志保留 30 天')
    if (coverage.freshness === 'partial') await expect(field('覆盖状态')).toContainText('局部更新')
    await expect(field('最近成功')).toContainText('Tushare（5924/5924 标的）')
    const progress = drawer.getByRole('region', { name: '行情更新进度' })
    await expect(progress).toContainText('已完成 · Tushare')
    await expect(progress).toContainText('已完成 5,924 / 5,924 标的（100%） · 跳过 167（无 raw） · 失败 0')
    await expect(progress.getByRole('progressbar')).toHaveAttribute('value', '5924')
    await expect(drawer).toContainText(`${coverage.total_symbols.toLocaleString('zh-CN')} 标的`)
    await expect(drawer.getByRole('option', { name: /Tushare/ })).toBeDisabled()
    await drawer.getByText('高级选项', { exact: true }).click()
    const workers = drawer.getByLabel('发布并发数')
    await expect(workers).toHaveValue('1')
    await expect(workers.getByRole('option')).toHaveText(['1', '2', '4', '8'])
    await expect(drawer).toContainText('本机全市场基准推荐 1 worker')
    await drawer.getByLabel('数据源').selectOption('akshare')
    await drawer.getByLabel('范围').selectOption('existing')
    await workers.selectOption('2')
    await drawer.getByRole('button', { name: '开始更新' }).click()
    await expect(progress).toContainText('已完成 1 / 3 标的')
    await expect(progress).toContainText('跳过 1（无 raw） · 失败 1 · 错误 1')
    await expect(progress).toContainText('当前标的 000002.SZ')
    await expect(progress).toContainText('预计剩余约 2 分钟')
    expect(await drawer.evaluate(node => node.scrollWidth)).toBeLessThanOrEqual(width)
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
    await drawer.getByRole('button', { name: '取消更新' }).click()
    await expect(progress).toContainText('已取消')
    await page.keyboard.press('Escape')
    await expect(trigger).toBeFocused()
    expect(errors).toEqual([])
    expect(external).toEqual([])
  })
}
