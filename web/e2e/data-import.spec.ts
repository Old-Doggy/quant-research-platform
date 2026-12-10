import { expect, test as base } from '@playwright/test'
import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { mkdirSync, mkdtempSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'

const output = resolve('../docs/visual/assets/step-m19')
const test = base.extend<object, { importApi: string }>({
  importApi: [async ({ browserName }, provideOrigin, { workerIndex }) => {
    const root = mkdtempSync(join(tmpdir(), `quant-m19-${browserName}-${workerIndex}-`))
    const child = spawn('python', ['-m', 'uvicorn', 'api.main:app', '--host', '127.0.0.1', '--port', '0'], {
      cwd: resolve('..'), env: {
        ...process.env, PORTFOLIO_MODE: 'local', PORTFOLIO_READ_ONLY: '0',
        PORTFOLIO_STATE_DIR: join(root, 'state'), PORTFOLIO_DATA_IMPORT_DIR: join(root, 'uploads'),
        PORTFOLIO_WEB_STATE_DIR: join(root, 'runs'), PORTFOLIO_LOCAL_DATA_DIR: join(root, 'market'),
      }, windowsHide: true,
    })
    const stopped = once(child, 'close')
    try {
      const origin = await new Promise<string>((resolveServer, reject) => {
        let logs = ''
        const timeout = setTimeout(() => reject(new Error(`Import API startup timed out\n${logs}`)), 15_000)
        child.stderr.on('data', data => {
          logs += String(data)
          const match = logs.match(/Uvicorn running on (http:\/\/127\.0\.0\.1:\d+)/)
          if (match) { clearTimeout(timeout); resolveServer(match[1]) }
        })
        child.once('error', error => { clearTimeout(timeout); reject(error) })
        child.once('close', () => { clearTimeout(timeout); reject(new Error(logs)) })
      })
      await provideOrigin(origin)
    } finally {
      child.kill()
      await stopped
    }
  }, { scope: 'worker' }],
})

for (const [width, height] of [[1440, 900], [390, 844]]) {
  test(`upload, preview and register at ${width}px`, async ({ page, importApi }) => {
    await page.setViewportSize({ width, height })
    const errors: string[] = []
    const external: string[] = []
    page.on('pageerror', error => errors.push(error.message))
    page.on('console', message => { if (message.type() === 'error') errors.push(message.text()) })
    page.on('request', request => {
      if (new URL(request.url()).origin !== 'http://127.0.0.1:5173') external.push(request.url())
    })
    await page.route('**/api/**', async route => {
      const requestUrl = new URL(route.request().url())
      const response = await route.fetch({ url: `${importApi}${requestUrl.pathname}${requestUrl.search}` })
      await route.fulfill({ response })
    })
    mkdirSync(output, { recursive: true })
    await page.goto('/data')
    await page.getByRole('button', { name: '导入数据' }).click()
    const drawer = page.getByRole('dialog', { name: '导入数据' })
    const upload = drawer.locator('input[type=file]')
    const rows = [
      'trade_date,symbol,open,high,low,close,vol',
      ...Array.from({ length: 22 }, (_, i) => `202401${String(i + 2).padStart(2, '0')},000001.SZ,10,12,9,11,100`),
    ]
    await upload.setInputFiles({ name: `prices-${width}.csv`, mimeType: 'text/csv', buffer: Buffer.from(rows.join('\n')) })
    await expect(drawer).toContainText(`prices-${width}.csv`)
    const screenshot = async (step: string) => {
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
      expect(await drawer.evaluate(node => node.scrollWidth)).toBeLessThanOrEqual(width)
      await page.screenshot({ path: resolve(output, `import-${step}-${width}.png`) })
    }
    await screenshot('upload')
    await drawer.getByRole('button', { name: '上传并预览' }).click()
    const preview = drawer.getByRole('table', { name: '行情预览' })
    await expect(preview.locator('tbody tr')).toHaveCount(20)
    await expect(drawer).toContainText('2024-01-02 至 2024-01-23 · 22 行 · 1 标的')
    await expect(drawer).toContainText('质量 通过')
    await screenshot('preview')
    await drawer.getByRole('button', { name: '下一步' }).click()
    await expect(drawer.getByLabel('数据集 ID')).toHaveValue(`prices-${width}`)
    await drawer.getByLabel('显示名称').fill('本地行情导入样本')
    await drawer.getByLabel('许可说明').fill('本机研究测试')
    await drawer.getByRole('button', { name: '登记数据版本' }).click()
    await expect(drawer.getByRole('heading', { name: '版本已登记' })).toBeVisible()
    await expect(drawer).toContainText(`prices-${width} / v001`)
    await screenshot('success')
    await drawer.getByRole('button', { name: '查看数据' }).click()
    const card = page.getByRole('button', { name: new RegExp(`prices-${width}`) })
    await expect(card).toHaveAttribute('aria-pressed', 'true')
    await expect(card).toContainText('22 行 · 1 标的')
    const version = page.getByRole('region', { name: '登记版本' })
    await expect(version.getByRole('heading', { name: '本地行情导入样本' })).toBeVisible()
    await expect(version.getByLabel('数据版本')).toHaveValue('v001')
    await page.reload()
    await expect(version.getByRole('table', { name: '行情预览' }).locator('tbody tr')).toHaveCount(20)
    await page.unrouteAll({ behavior: 'wait' })
    expect(errors).toEqual([])
    expect(external).toEqual([])
  })
}
