import { expect, test } from '@playwright/test'
import type { Locator } from '@playwright/test'

async function visibleFocus(element: Locator) {
  await expect(element).toBeFocused()
  await expect(element).toHaveCSS('outline-style', 'solid')
  await expect(element).toHaveCSS('outline-width', '2px')
}

async function touchTarget(element: Locator) {
  const box = await element.boundingBox()
  expect(box?.height).toBeGreaterThanOrEqual(44)
  expect(box?.width).toBeGreaterThanOrEqual(44)
}

test('keyboard reaches navigation, result KPI, and returns from Escape', async ({page}) => {
  await page.goto('/runs/run-full-demo')
  const nav = page.getByRole('navigation', {name:'主导航'})
  const metric = page.getByRole('button', {name:'区间收益溯源'})
  await expect(metric).toBeVisible()
  await page.keyboard.press('Tab')
  const skip = page.getByRole('link', {name:'跳到主内容'})
  await visibleFocus(skip)
  await page.keyboard.press('Enter')
  await expect(page.getByRole('main')).toBeFocused()
  expect(await page.evaluate(() => {
    const header = document.querySelector('header')!
    return ['nav[aria-label="主导航"]', 'main'].every(selector =>
      Boolean(header.compareDocumentPosition(document.querySelector(selector)!) & Node.DOCUMENT_POSITION_FOLLOWING))
  })).toBe(true)
  await page.getByRole('button', {name:'切换到深色主题'}).focus()
  await page.keyboard.press('Tab')
  await visibleFocus(nav.getByRole('link', {name:'总控台'}))
  const sidebar = nav.getByRole('button', {name:'折叠侧栏'})
  await sidebar.focus()
  await page.keyboard.press('Tab')
  await expect(page.getByRole('link', {name:'run-full-demo',exact:true})).toBeFocused()
  await page.keyboard.press('Tab')
  await visibleFocus(metric)
  await page.keyboard.press('Enter')
  const drawer = page.getByRole('dialog')
  const close = drawer.getByRole('button', {name:'关闭'})
  await expect(close).toBeFocused()
  await page.keyboard.press('Escape')
  await expect(drawer).toBeHidden()
  await visibleFocus(metric)
})

test('strategy tabs, table row and drawer close work from the keyboard', async ({page}) => {
  await page.goto('/runs/run-full-demo')
  const trades = page.getByRole('tab', {name:'买卖事件'})
  const positions = page.getByRole('tab', {name:'持仓'})
  await trades.focus()
  await page.keyboard.press('ArrowRight')
  await expect(positions).toBeFocused()
  await expect(positions).toHaveAttribute('aria-selected','true')
  await page.keyboard.press('ArrowLeft')
  const row = page.getByRole('tabpanel').locator('tbody tr').first()
  await row.focus()
  await visibleFocus(row)
  await page.keyboard.press('Enter')
  const close = page.getByRole('dialog').getByRole('button', {name:'关闭'})
  await expect(close).toBeFocused()
  await page.keyboard.press('Space')
  await expect(page.getByRole('dialog')).toBeHidden()
  await visibleFocus(row)
})

test('mobile navigation and watch controls meet touch size and restore keyboard focus', async ({page}) => {
  await page.setViewportSize({width:390,height:844})
  await page.goto('/watch')
  const menu = page.getByRole('button', {name:'打开导航'})
  await touchTarget(menu)
  await menu.press('Enter')
  const nav = page.getByRole('navigation', {name:'主导航'})
  for (const link of await nav.getByRole('link').all()) await touchTarget(link)
  await nav.getByRole('link', {name:'看盘'}).press('Enter')
  const toolbar = page.getByRole('group', {name:'图表工具'})
  const inspector = toolbar.getByRole('button', {name:'检查器'})
  await expect(inspector).toBeVisible()
  for (const button of await toolbar.getByRole('button').all()) await touchTarget(button)
  await inspector.press('Enter')
  const dialog = page.getByRole('dialog', {name:'行情检查器'})
  const close = dialog.getByRole('button', {name:'关闭'})
  await expect(close).toBeFocused()
  await touchTarget(close)
  await page.keyboard.press('Escape')
  await visibleFocus(inspector)
  const event = page.getByRole('region',{name:'最近 20 条事件'}).getByRole('button').first()
  await touchTarget(event)
  await event.press('Enter')
  await expect(page.getByRole('dialog',{name:'成交事件'})).toBeVisible()
  await page.keyboard.press('Escape')
  await visibleFocus(event)
  await expect(page.getByLabel('涨跌')).toContainText('−')
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390)
})

test('reduced motion and computed text contrast', async ({page}) => {
  await page.emulateMedia({reducedMotion:'reduce'})
  await page.goto('/runs/run-factor-demo')
  const metric = page.getByRole('region',{name:'结论指标'}).locator('[data-sample-limited="true"]').first()
  await expect(metric).toBeVisible()
  const ratios = await metric.evaluate(card => {
    const rgb = (value: string) => value.match(/\d+/g)!.slice(0,3).map(Number)
    const light = (values: number[]) => values.map(v => v / 255)
      .map(v => v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4)
      .reduce((sum,v,i) => sum + v * [.2126,.7152,.0722][i], 0)
    const contrast = (a: string, b: string, opacity = 1) => {
      const bg = rgb(b)
      const fg = rgb(a).map((v,i) => v * opacity + bg[i] * (1-opacity))
      const l = [light(fg),light(bg)]
      return (Math.max(...l) + .05) / (Math.min(...l) + .05)
    }
    const text = getComputedStyle(document.body)
    const weak = getComputedStyle(card.querySelector('[class*="_metricSub_"]')!)
    const bg = getComputedStyle(card).backgroundColor
    const surface = getComputedStyle(document.querySelector('header')!).backgroundColor
    const brand = getComputedStyle(document.querySelector('header span')!)
    return {
      body: contrast(text.color, getComputedStyle(document.documentElement).backgroundColor),
      muted: contrast(weak.color, bg, Number(weak.opacity)),
      brand: contrast(brand.color, surface),
    }
  })
  for (const ratio of Object.values(ratios)) expect(ratio).toBeGreaterThanOrEqual(4.5)
  await metric.evaluate(element => {
    element.setAttribute('style','transition: opacity 2s; animation: pulse 3s; scroll-behavior: smooth')
  })
  await expect(metric).toHaveCSS('transition-duration','0s')
  await expect(metric).toHaveCSS('animation-name','none')
  await expect(metric).toHaveCSS('scroll-behavior','auto')
  console.log('contrast ratios', Object.fromEntries(Object.entries(ratios).map(([k,v]) => [k,v.toFixed(2)])))
})
