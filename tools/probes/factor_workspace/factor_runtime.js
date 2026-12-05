(function () {
  'use strict';
  const state = window.__FACTOR_STATE__, content = document.querySelector('#factor-content'), title = document.querySelector('#factor-title');
  const labels = {open_catalog: '因子目录', open_config: '因子配置', open_preflight: '运行前预检', open_result: '描述性结果', open_draft: '研究草案'};
  const send = (action) => window.parent.postMessage({type: 'probe:factor-action', value: {schema: 1, context_id: state.context_id, action}}, '*');
  function card(label, value, hint) { return '<section class="card"><h3>' + label + '</h3><div class="metric">' + value + '</div><p class="hint">' + hint + '</p></section>'; }
  function render(action) {
    document.querySelectorAll('#factor-nav button').forEach((button) => button.classList.toggle('selected', button.dataset.action === action));
    title.textContent = labels[action] || '因子工作区';
    if (action === 'open_catalog') {
      content.innerHTML = '<section class="card"><h3>可用 seeded 因子</h3>' + state.factor_catalog.map((item) => '<div class="card"><strong>' + item.label + '</strong><p class="hint">' + item.description + '</p></div>').join('') + '</section>';
    } else if (action === 'open_config') {
      content.innerHTML = '<div class="summary">' + card('当前因子', state.factor_key, state.factor_description) + card('预测周期', state.forward_return_label, '由当前配置生成') + card('横截面分组', state.quantiles + ' quantiles', '固定分组用于描述') + '</div><section class="card"><h3>配置状态</h3><p class="hint">修改配置会创建新的 context_id；旧结果不会混入当前页面。</p><code>' + state.context_id + '</code></section>';
    } else if (action === 'open_preflight') {
      const checks = state.preflight.checks;
      content.innerHTML = '<div class="summary">' + card('样本资产', state.assets.length, 'seeded demo assets') + card('因子日期', state.factor_dates.length, '观察到的交易日') + card('预检状态', state.preflight.passed ? 'PASS' : 'REVIEW', 'PIT 仍需正式数据门禁') + '</div><section class="card"><h3>预检清单</h3><ul>' + Object.entries(checks).map(([key, value]) => '<li>' + key + ': ' + value + '</li>').join('') + '</ul></section>';
    } else if (action === 'open_result') {
      const metrics = state.metrics, rows = Object.entries(state.quantile_returns).map(([key, value]) => '<div class="bar-row"><span>Q' + key + '</span><span class="bar"><i style="width:' + Math.min(100, Math.max(6, Math.abs(value) * 1000)) + '%"></i></span><strong>' + Number(value).toFixed(4) + '</strong></div>').join('');
      content.innerHTML = '<div class="metric-grid">' + card('Rank IC', metrics.ic === null ? '--' : Number(metrics.ic).toFixed(4), metrics.ic_observations + ' daily observations') + card('Top quantile turnover', metrics.top_quantile_turnover === null ? '--' : Number(metrics.top_quantile_turnover).toFixed(4), 'descriptive only') + card('Sample rows', metrics.sample_rows, 'after factor/return availability filter') + '</div><section class="card"><h3>分位数组合 forward return</h3>' + rows + '</section><section class="card"><h3>解释边界</h3><ul>' + state.limitations.map((item) => '<li>' + item + '</li>').join('') + '</ul></section>';
    } else {
      content.innerHTML = '<section class="card"><h3>研究草案</h3><p class="hint">假设：' + state.factor_description + '。当前仅保存演示状态，不发布为生产因子。</p><p class="hint">Context: ' + state.context_id + '</p></section>';
    }
    window.__FACTOR_PROBE__ = {selected: action, researchRuns: state.research_runs};
  }
  document.querySelectorAll('#factor-nav button').forEach((button) => button.addEventListener('click', () => { render(button.dataset.action); send(button.dataset.action); }));
  render(state.selected_action || 'open_catalog');
})();
