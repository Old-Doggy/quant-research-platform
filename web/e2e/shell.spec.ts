import {test, expect} from '@playwright/test'
const pages = [['overview','总控台'],['watch','看盘'],['factors','因子'],['strategy','策略'],['portfolio','组合'],['data','数据'],['experiments','实验'],['showcase','作品']]
for (const width of [1440,390]) test(`shell ${width}`, async ({page})=>{ await page.setViewportSize({width,height:900}); const errors:string[]=[]; page.on('pageerror',e=>errors.push(e.message)); page.on('console',m=>{if(m.type()==='error') errors.push(m.text())}); await page.route('**/*',route=>{const url=new URL(route.request().url());return url.hostname==='127.0.0.1'||url.hostname==='localhost'?route.continue():route.abort()}); for(const [path,title] of pages){await page.goto('/'+path); await expect(page.getByRole('heading',{name:title})).toBeVisible(); expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy()} expect(errors).toEqual([]) })

test('navigation responds to viewport', async ({page}) => {
  await page.setViewportSize({width:1440,height:900}); await page.goto('/overview');
  expect(await page.evaluate(() => innerWidth)).toBe(1440);
  const nav=page.getByRole('navigation'); await expect(nav).toBeVisible();
  const menu = page.getByRole('button', {name: '打开导航', includeHidden: true});
  await expect(menu).toHaveCount(1);
  console.log('desktop menu display', await menu.evaluate(el => getComputedStyle(el).display));
  await expect(menu).toBeHidden();
  await expect(menu).toHaveCSS('display', 'none');
  console.log('desktop navigation', await nav.evaluate(el => {const r=el.getBoundingClientRect(); return {innerWidth,devicePixelRatio,left:r.left,width:r.width}}));
  await page.setViewportSize({width:390,height:844}); await expect(nav).toBeHidden();
  console.log('mobile menu display', await menu.evaluate(el => getComputedStyle(el).display));
  await expect(menu).toBeVisible();
  await expect(menu).toHaveCSS('display', 'block');
  await menu.click(); await expect(nav).toBeVisible();
})
