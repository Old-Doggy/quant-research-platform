import {expect, test} from '@playwright/test'
import type { Page } from '@playwright/test'
import {mkdirSync} from 'node:fs'
import {resolve} from 'node:path'
const out=resolve('../docs/visual/assets/step-m2');mkdirSync(out,{recursive:true})
for(const width of [1440,390]) test(`strategy ${width}`,async({page})=>{await page.setViewportSize({width,height:width===390?844:900});const errors:string[]=[];page.on('pageerror',e=>errors.push(e.message));page.on('console',m=>{if(m.type()==='error')errors.push(m.text())});await page.route('**/*',r=>{const u=new URL(r.request().url());return u.hostname==='127.0.0.1'||u.hostname==='localhost'?r.continue():r.abort()});await page.goto('/strategy');await expect(page.getByText('run-full-demo',{exact:true})).toBeVisible();await page.getByText('run-full-demo',{exact:true}).click();await expect(page.getByRole('heading',{name:'趋势跟踪'})).toBeVisible();await expect(page.getByLabel('结论指标').locator('button')).toHaveCount(6);await expect(page.getByText('交易事件未提供已实现盈亏')).toHaveCount(1);await expect(page.getByRole('heading',{name:'月度收益'})).toBeVisible();await expect(page.getByRole('heading',{name:'收益分布'})).toBeVisible();await expect(page.getByRole('heading',{name:'敏感性'})).toBeVisible();await expect(page.getByRole('heading',{name:'成本拆解'})).toBeVisible();expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy();await page.screenshot({path:resolve(out,`strategy-${width}.png`),fullPage:true});await page.getByRole('button',{name:'区间收益溯源'}).click();await expect(page.getByRole('dialog')).toBeVisible();await page.getByRole('button',{name:'关闭'}).click();await page.getByRole('region', {name:'策略明细'}).locator('tbody tr').first().click();await expect(page.getByRole('dialog')).toBeVisible();expect(errors).toEqual([])})
test('overview screenshot',async({page})=>{await page.setViewportSize({width:1440,height:900});await page.goto('/overview');await page.screenshot({path:resolve(out,'overview-1440.png')})})

test('figure labels and cost units', async ({page}) => {
  await page.setViewportSize({width:1440,height:900}); await page.goto('/runs/run-full-demo');
  const chartRegion = page.getByRole('region', {name: '月度收益图'});
  const plot = chartRegion.locator('.js-plotly-plot');
  const xTicks = plot.locator('.xtick text');
  const years = plot.locator('.ytick text');
  await expect(xTicks).toHaveText([...Array.from({length: 12}, (_, i) => String(i + 1)), '全年']);
  await expect(years).toHaveText(['2023', '2024']);
  await expect(plot.getByText('2023', {exact: true})).toBeVisible();
  await expect(plot.getByText('2024', {exact: true})).toBeVisible();
  await expect(plot.getByText('全年', {exact: true})).toBeVisible();
  const desktop = await chartRegion.evaluate(el => {
    const bounds = el.getBoundingClientRect();
    return {
      overflow: el.scrollWidth - el.clientWidth,
      allTicksFit: Array.from(el.querySelectorAll('.xtick text, .ytick text')).every(tick => {
        const rect = tick.getBoundingClientRect();
        return rect.left >= bounds.left && rect.right <= bounds.right;
      }),
    };
  });
  expect(desktop).toEqual({overflow: 0, allTicksFit: true});
  const cost=page.locator('section').filter({has:page.getByRole('heading',{name:'成本拆解'})});
  await expect(cost.locator('.ytick text').first()).toContainText('%');
  console.log('monthly xtick textContent', await xTicks.allTextContents());
  console.log('monthly ytick textContent', await years.allTextContents());
  console.log('cost ticks',await cost.locator('.ytick text').allTextContents());
})

test('mobile monthly chart labels and horizontal scrolling', async ({page}) => {
  await page.setViewportSize({width:390,height:844});
  await page.goto('/runs/run-full-demo');
  await expect(page.getByText('左右滑动查看其余月份和全年 →')).toBeVisible();
  const chartRegion = page.getByRole('region', {name: '月度收益图'});
  const years = chartRegion.locator('.ytick text');
  await expect(years).toHaveText(['2023', '2024']);
  const startsWithYears = await chartRegion.evaluate(el => {
    const bounds = el.getBoundingClientRect();
    const firstMonth = el.querySelector('.xtick text')!.getBoundingClientRect();
    return Array.from(el.querySelectorAll('.ytick text')).every(tick => {
      const rect = tick.getBoundingClientRect();
      return rect.left >= bounds.left && rect.right < firstMonth.left;
    });
  });
  expect(startsWithYears).toBe(true);
  const scroll = await chartRegion.evaluate(el => {
    el.scrollLeft = el.scrollWidth;
    const bounds = el.getBoundingClientRect();
    const annual = Array.from(el.querySelectorAll('.xtick text')).at(-1)!.getBoundingClientRect();
    return {left: el.scrollLeft, annualFits: annual.left >= bounds.left && annual.right <= bounds.right};
  });
  expect(scroll.left).toBeGreaterThan(0);
  expect(scroll.annualFits).toBe(true);
  console.log('mobile monthly chart', {startsWithYears, ...scroll});
});


test('drawdown and trade selections update the chart and table', async ({page}) => {
  await page.setViewportSize({width:1440,height:900})
  const m9 = resolve('../docs/visual/assets/step-m9')
  mkdirSync(m9, {recursive:true})
  await page.goto('/runs/run-full-demo')
  const top = page.getByRole('region', {name:'回撤 Top5'})
  const rows = top.locator('tbody tr')
  await expect(rows).toHaveCount(5)
  await expect(rows.first()).toContainText('-6.77%')
  await expect(rows.nth(1)).toContainText('未恢复')
  const plot = page.getByRole('region', {name:'策略主图'}).locator('.js-plotly-plot')
  const shapes = plot.locator('.shape-group path')
  const period = rows.nth(1).getByRole('button')
  await period.click()
  await expect(period).toHaveAttribute('aria-pressed', 'true')
  await expect(shapes).toHaveCount(2)
  await expect(shapes.last()).toHaveAttribute('d', /Z$/)
  await page.screenshot({path:resolve(m9,'strategy-top5-1440.png')})
  await period.click()
  await expect(period).toHaveAttribute('aria-pressed', 'false')
  await expect(shapes).toHaveCount(1)
  const trades = page.getByRole('region', {name:'策略明细'}).locator('tbody tr')
  await trades.first().press('Enter')
  const drawer = page.getByRole('dialog', {name:'详细信息'})
  await expect(drawer).toContainText('2023-02-21')
  await drawer.getByRole('button', {name:'关闭'}).click()
  await expect(trades.first()).toHaveAttribute('data-highlighted','true')
  await expect(shapes).toHaveCount(2)
  await expect(shapes.last()).not.toHaveAttribute('d', /Z$/)
  await page.getByRole('region', {name:'策略主图'}).scrollIntoViewIfNeeded()
  await page.screenshot({path:resolve(m9,'strategy-link-1440.png')})
  await plot.locator('.scatterlayer .trace .points path.point').last().click({force:true})
  await expect(trades.last()).toHaveAttribute('data-highlighted','true')
  await expect(trades.last()).toBeInViewport()
})

test('desktop navigation collapses, persists, and keeps mobile labels', async ({page}) => {
  await page.setViewportSize({width:1440,height:900})
  await page.goto('/runs/run-full-demo')
  const nav = page.getByRole('navigation', {name:'主导航'})
  await expect(nav).toHaveCSS('width','224px')
  await nav.getByRole('button', {name:'折叠侧栏'}).click()
  await expect(nav).toHaveCSS('width','64px')
  const strategy = nav.getByRole('link', {name:'策略',exact:true})
  await expect(strategy.locator('svg')).toBeVisible()
  await strategy.focus()
  await expect(page.getByRole('tooltip').filter({hasText:'策略'})).toBeVisible()
  await expect(page.getByRole('heading',{name:'趋势跟踪'})).toBeVisible()
  const m9 = resolve('../docs/visual/assets/step-m9')
  mkdirSync(m9, {recursive:true})
  await page.screenshot({path:resolve(m9,'nav-collapsed-1440.png')})
  await page.reload()
  await expect(nav).toHaveCSS('width','64px')
  await page.setViewportSize({width:768,height:844})
  await expect(nav).toBeVisible()
  await expect(nav).toHaveCSS('width','64px')
  await page.setViewportSize({width:767,height:844})
  await expect(nav).toBeHidden()
  await page.getByRole('button',{name:'打开导航'}).click()
  await expect(nav.getByText('策略',{exact:true})).toBeVisible()
  await expect(nav).toHaveCSS('width','224px')
})

const feV3 = resolve('../docs/visual/assets/step-fe-v3')

async function measurePrimary(page: Page) {
  const plot = page.getByRole('region', { name: '策略主图' }).locator('.js-plotly-plot')
  await expect(plot).toBeVisible()
  await expect(plot.locator('.main-svg').first()).toBeVisible()
  return plot.evaluate(node => {
    const graph = node as HTMLElement & {
      _fullLayout: { yaxis: { _length: number }; yaxis2: { _length: number } }
    }
    const ticks = (selector: string) => Array.from(node.querySelectorAll(selector)).map(label => ({
      text: label.textContent ?? '',
      top: Math.round(label.getBoundingClientRect().top),
    }))
    const gap = (items: { top: number }[]) => items.length < 2 ? 0
      : Math.min(...items.slice(1).map((item, index) => Math.abs(item.top - items[index].top)))
    const nav = ticks('g.ytick text')
    const drawdown = ticks('g.y2tick text')
    const legendRows = new Set(Array.from(node.querySelectorAll('g.legend g.traces'))
      .map(item => Math.round(item.getBoundingClientRect().top))).size
    const legendBox = node.querySelector('g.legend')?.getBoundingClientRect()
    const legendTexts = Array.from(node.querySelectorAll('g.legend text'))
      .map(label => label.getBoundingClientRect().right)
    const legendClearance = legendBox && legendTexts.length
      ? Math.round(legendBox.right - Math.max(...legendTexts))
      : 0
    const xTicks = Array.from(node.querySelectorAll('g.xtick text'))
      .map(label => label.getBoundingClientRect())
    const xMinGap = xTicks.length > 1
      ? Math.round(Math.min(...xTicks.slice(1).map((rect, index) => rect.left - xTicks[index].right)))
      : 0
    return {
      height: Math.round(node.getBoundingClientRect().height),
      navLabels: nav.map(item => item.text),
      navGap: gap(nav),
      drawdownCount: drawdown.length,
      drawdownGap: gap(drawdown),
      legendRows,
      legendClearance,
      xLabels: xTicks.length,
      xMinGap,
      navPlotArea: Math.round(graph._fullLayout.yaxis._length),
    }
  })
}

test('FE-V3 策略主图 380 与五刻度', async ({ page }) => {
  mkdirSync(feV3, { recursive: true })
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.goto('/runs/run-full-demo')
  // 首帧宽度未知，等 ResizeObserver 稳定后再断言
  await expect.poll(async () => (await measurePrimary(page)).navPlotArea, { timeout: 5000 })
    .toBeGreaterThanOrEqual(195)
  const measured = await measurePrimary(page)
  console.log('FE-V3 desktop', JSON.stringify(measured))
  expect(measured.height).toBe(380)
  expect(measured.navLabels).toEqual(['0.90', '1.00', '1.10', '1.20', '1.30'])
  expect(measured.navGap).toBeGreaterThanOrEqual(24)
  expect(measured.drawdownCount).toBe(3)
  expect(measured.drawdownGap).toBeGreaterThanOrEqual(24)
  expect(measured.legendRows).toBeLessThanOrEqual(2)
  expect(measured.legendClearance).toBeGreaterThanOrEqual(4)
  expect(measured.xLabels).toBeGreaterThanOrEqual(3)
  expect(measured.xMinGap).toBeGreaterThanOrEqual(12)
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0)
  await page.getByRole('region', { name: '策略主图' }).screenshot({ path: resolve(feV3, 'strategy-primary-1440.png') })
})

test('FE-V3 策略主图移动端几何', async ({ page }) => {
  mkdirSync(feV3, { recursive: true })
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/runs/run-full-demo')
  await expect.poll(async () => (await measurePrimary(page)).navPlotArea, { timeout: 5000 })
    .toBeGreaterThanOrEqual(170)
  const measured = await measurePrimary(page)
  console.log('FE-V3 mobile', JSON.stringify(measured))
  expect(measured.height).toBe(380)
  expect(measured.navLabels).toHaveLength(5)
  expect(measured.navGap).toBeGreaterThanOrEqual(20)
  expect(measured.drawdownCount).toBe(3)
  expect(measured.legendRows).toBeLessThanOrEqual(3)
  expect(measured.legendClearance).toBeGreaterThanOrEqual(2)
  expect(measured.xLabels).toBeGreaterThanOrEqual(3)
  expect(measured.xMinGap).toBeGreaterThanOrEqual(4)
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0)
  await page.getByRole('region', { name: '策略主图' }).screenshot({ path: resolve(feV3, 'strategy-primary-390.png') })
  await page.screenshot({ path: resolve(feV3, 'strategy-page-390.png'), fullPage: true })
})

test('FE-V3 策略主图深色对比度', async ({ page }) => {
  mkdirSync(feV3, { recursive: true })
  await page.addInitScript(() => {
    if (localStorage.getItem('quant.theme') === null) localStorage.setItem('quant.theme', 'dark')
  })
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.goto('/runs/run-full-demo')
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  const measured = await measurePrimary(page)
  const plot = page.getByRole('region', { name: '策略主图' }).locator('.js-plotly-plot')
  const colors = await plot.evaluate(node => {
    const surface = getComputedStyle(node.querySelector('.main-svg') as Element).backgroundColor
    const fill = (selector: string) => {
      const element = node.querySelector(selector)
      return element ? getComputedStyle(element).fill : ''
    }
    return { surface, tick: fill('g.ytick text'), legend: fill('g.legend text') }
  })
  const contrast = (foreground: string, background: string) => {
    const parse = (value: string) => (value.match(/[\d.]+/g) ?? []).map(Number).slice(0, 3)
    const channel = (value: number) => {
      const scaled = value / 255
      return scaled <= 0.03928 ? scaled / 12.92 : ((scaled + 0.055) / 1.055) ** 2.4
    }
    const luminance = (rgb: number[]) => 0.2126 * channel(rgb[0]) + 0.7152 * channel(rgb[1]) + 0.0722 * channel(rgb[2])
    const [a, b] = [luminance(parse(foreground)), luminance(parse(background))]
    return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05)
  }
  const tickContrast = contrast(colors.tick, colors.surface)
  const legendContrast = contrast(colors.legend, colors.surface)
  console.log('FE-V3 dark', JSON.stringify({
    ...measured, ...colors,
    tickContrast: Math.round(tickContrast * 10) / 10,
    legendContrast: Math.round(legendContrast * 10) / 10,
  }))
  expect(colors.surface).toBe('rgb(17, 27, 42)')
  expect(tickContrast).toBeGreaterThanOrEqual(4.5)
  expect(legendContrast).toBeGreaterThanOrEqual(4.5)
  expect(measured.height).toBe(380)
  expect(measured.navLabels).toHaveLength(5)
  expect(measured.legendRows).toBeLessThanOrEqual(2)
  await page.screenshot({ path: resolve(feV3, 'strategy-dark-1440.png'), fullPage: true })

  await page.setViewportSize({ width: 390, height: 844 })
  await expect(plot.locator('g.xtick text').first()).toHaveCSS('font-size', '11px')
  const mobile = await measurePrimary(page)
  console.log('FE-V3 dark mobile', JSON.stringify(mobile))
  expect(mobile.height).toBe(380)
  expect(mobile.legendRows).toBeLessThanOrEqual(3)
  expect(mobile.xMinGap).toBeGreaterThanOrEqual(4)
  await page.screenshot({ path: resolve(feV3, 'strategy-dark-390.png'), fullPage: true })
})
