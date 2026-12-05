async (page) => {
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  const text = () => page.locator('body').innerText();
  const errors = [];
  page.on('pageerror', error => errors.push(String(error)));
  const workspace = () => page.getByRole('combobox', {name: '工作区 / Workspace'});
  const choose = async (label) => {
    await workspace().click();
    await page.getByRole('option', {name: label, exact: true}).click();
  };
  const noOverflow = async (label) => {
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `${label} overflows horizontally`);
  };

  await page.goto('http://127.0.0.1:8774/');
  await page.getByRole('heading', {name: '个股与组合研究', exact: true}).waitFor();
  await workspace().waitFor();
  assert((await text()).includes('工作区 / Workspace'), 'context status is missing');

  await choose('策略 / Strategy');
  await page.getByRole('heading', {name: '策略研究', exact: true}).waitFor();
  assert((await text()).includes('DRAFT · 尚未运行'), 'strategy did not start in draft');
  await page.getByRole('button', {name: '运行研究', exact: true}).click();
  await page.getByText(/RESULT · 当前草案已有结果/).waitFor();
  assert((await text()).includes('当前运行结果'), 'strategy result is missing');

  await choose('看盘 / Watch');
  await page.getByRole('heading', {name: '个股与组合研究', exact: true}).waitFor();
  await choose('策略 / Strategy');
  await page.getByRole('heading', {name: '策略研究', exact: true}).waitFor();
  assert((await text()).includes('RESULT · 当前草案已有结果'), 'workspace return lost the successful result');
  await page.reload();
  await page.getByRole('heading', {name: '策略研究', exact: true}).waitFor();
  await page.getByText('DRAFT · 尚未运行', {exact: true}).waitFor();
  assert((await text()).includes('DRAFT · 尚未运行'), 'reload did not restore a safe strategy draft');
  assert(!(await text()).includes('当前运行结果'), 'new browser session reused an unrelated result');

  await choose('因子 / Factors');
  await page.getByRole('heading', {name: '因子研究', exact: true}).waitFor();
  assert((await text()).includes('状态：PENDING'), 'factor pending recovery state is missing');

  await page.goto('http://127.0.0.1:8774/?workspace=watch&dataset_id=../private-data&as_of=2026-02-27');
  await page.getByRole('heading', {name: '个股与组合研究', exact: true}).waitFor();
  assert((await text()).includes('已忽略无效工作区链接'), 'invalid route did not show recovery message');

  await page.setViewportSize({width: 390, height: 844});
  await page.waitForTimeout(250);
  await noOverflow('mobile recovery page');
  await page.screenshot({path: 'output/playwright/stage22-08-recovery-mobile.png', fullPage: true});
  assert(errors.length === 0, `browser application errors: ${errors.join('; ')}`);
  return {status: 'passed', errors};
}
