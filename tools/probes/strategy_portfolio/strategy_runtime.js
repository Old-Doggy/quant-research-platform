(function () {
  'use strict';
  const state = window.__STRATEGY_STATE__, content = document.querySelector('#strategy-content'), title = document.querySelector('#strategy-title');
  const labels = {open_strategy: '策略配置', run_demo: '运行样例回测', open_result: '绩效结果', open_portfolio: '组合权重', open_trades: '成交 / 资金'};
  const send = (action) => window.parent.postMessage({type: 'probe:strategy-action', value: {schema: 1, context_id: state.context_id, action}}, '*');
  function card(label, value, hint) { return '<section class="card"><h3>' + label + '</h3><div class="metric">' + value + '</div><p class="hint">' + hint + '</p></section>'; }
  function weights() { return '<div class="table-wrap"><table class="weights"><thead><tr><th>标的</th><th>目标权重</th></tr></thead><tbody>' + state.portfolio_weights.map(item => '<tr><td>' + item.asset + '</td><td>' + (item.target_weight * 100).toFixed(1) + '%</td></tr>').join('') + '</tbody><tfoot><tr><td>合计</td><td>100.0%</td></tr></tfoot></table></div>'; }
  function render(action) {
    document.querySelectorAll('#strategy-nav button').forEach((button) => button.classList.toggle('selected', button.dataset.action === action));
    title.textContent = labels[action] || '策略工作区';
    const result = state.result;
    if (action === 'open_strategy') {
      content.innerHTML = '<div class="summary">' + card('策略模板', state.strategy_label, state.strategy_description) + card('初始资金', Number(state.initial_cash).toLocaleString(), 'seeded demo currency') + card('费用假设', state.fee_bps + ' bps', '研究假设，非实时费率') + '</div><section class="card"><h3>草案状态</h3><p class="hint">修改配置会创建新的 context_id，并清空当前结果。只有明确点击“运行样例回测”才会生成结果。</p><span class="tag">DRAFT</span><span class="tag">' + state.data_mode + '</span></section><button id="run-demo" type="button">运行样例回测</button>';
    } else if (action === 'run_demo') {
      content.innerHTML = '<section class="card"><h3>运行前确认</h3><p class="hint">本操作只运行确定性的 seeded demo 账本，不读取本地数据，也不连接私人策略。</p><button id="run-demo" type="button">运行样例回测</button></section>';
    } else if (action === 'open_result') {
      if (!result) { content.innerHTML = '<section class="card"><h3>暂无结果</h3><p class="hint">当前是草案，请先运行样例回测。</p></section>'; }
      else { content.innerHTML = '<div class="metric-grid">' + card('Ending NAV', Number(result.ending_nav).toLocaleString(undefined, {maximumFractionDigits: 2}), result.run_id) + card('Gross return', (result.gross_return * 100).toFixed(2) + '%', 'seeded demo descriptive result') + card('Fees', Number(result.fees).toFixed(2), result.fills.length + ' filled events') + '</div><section class="card"><h3>结果边界</h3><ul>' + state.limitations.map(item => '<li>' + item + '</li>').join('') + '</ul></section>'; }
    } else if (action === 'open_portfolio') {
      content.innerHTML = '<section class="card"><h3>组合权重</h3>' + weights() + '<p class="hint">目标权重总和由原型状态固定为100%；实际权重只在结果中由成交后账本展示。</p></section>';
    } else {
      if (!result) { content.innerHTML = '<section class="card"><h3>暂无成交</h3><p class="hint">草案没有成交记录。运行样例后，买入、卖出、费用和资金变化会按同一 event_id 展示。</p></section>'; }
      else { content.innerHTML = '<section class="card"><h3>成交 / 资金</h3><p class="hint">Run: ' + result.run_id + ' · ending cash: ' + Number(result.final_cash).toFixed(2) + ' · ending NAV: ' + Number(result.ending_nav).toFixed(2) + '</p>' + result.fills.slice(0, 12).map(fill => '<div class="trade"><strong>' + fill.side + ' · ' + fill.asset + '</strong><br><span class="hint">' + fill.date + ' · qty ' + Number(fill.quantity).toFixed(2) + ' · price ' + Number(fill.price).toFixed(2) + ' · fee ' + Number(fill.fee).toFixed(2) + '</span><br><span class="hint">' + fill.reason + ' · ' + fill.status + '</span></div>').join('') + '</section>'; }
    }
    const runButton = document.querySelector('#run-demo');
    if (runButton) runButton.addEventListener('click', () => { render('run_demo'); send('run_demo'); });
    window.__STRATEGY_PROBE__ = {selected: action, result: Boolean(result), researchRuns: state.research_runs};
  }
  document.querySelectorAll('#strategy-nav button').forEach((button) => button.addEventListener('click', () => { render(button.dataset.action); send(button.dataset.action); }));
  render(state.selected_action || 'open_strategy');
})();
