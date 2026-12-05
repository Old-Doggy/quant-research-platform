(function () {
  'use strict';
  const state = window.__STATE_WORKSPACE_STATE__;
  const content = document.querySelector('#state-content');
  const title = document.querySelector('#state-title');
  const dialog = document.querySelector('#state-dialog');
  const panel = document.querySelector('#state-dialog-panel');
  const dialogTitle = document.querySelector('#state-dialog-title');
  const dialogContent = document.querySelector('#state-dialog-content');
  const close = document.querySelector('#state-dialog-close');
  const send = (action, stateKey = state.selected_state) => window.parent.postMessage({type: 'probe:state-workspace-action', value: {schema: 1, context_id: state.context_id, action, state_key: stateKey}}, '*');
  const escapeHtml = value => String(value).replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
  function detail(item) { return '<p class="badge">状态码：<span class="key">' + escapeHtml(item.key) + '</span> · ' + item.status_label + '</p><p><strong>发生了什么</strong><br>' + escapeHtml(item.message) + '</p><p><strong>影响</strong><br>' + escapeHtml(item.impact) + '</p><p><strong>下一步</strong><br>' + escapeHtml(item.next_action) + '</p>'; }
  function openDetail(item) { dialogTitle.textContent = item.title; dialogContent.innerHTML = detail(item); dialog.hidden = false; panel.focus(); window.__STATE_WORKSPACE_PROBE__ = {view: 'detail', selectedState: item.key}; }
  function closeDetail() { dialog.hidden = true; window.__STATE_WORKSPACE_PROBE__ = {view: 'overview', selectedState: state.selected_state}; }
  function renderOverview() {
    title.textContent = '状态总览';
    content.innerHTML = '<p class="hint">页面把不可用状态说清楚，并给出可以继续研究的动作。选择状态查看具体原因。</p><div class="grid">' + state.catalog.map(item => '<section class="card state-card ' + item.tone + '" data-state-card="' + item.key + '"><h3>' + escapeHtml(item.title) + '<small>' + escapeHtml(item.status_label) + '</small></h3><p>' + escapeHtml(item.message) + '</p><p class="hint"><strong>下一步：</strong>' + escapeHtml(item.next_action) + '</p><button type="button" data-open-state="' + item.key + '">' + escapeHtml(item.next_action_label) + '</button></section>').join('') + '</div>';
    document.querySelectorAll('[data-open-state]').forEach(button => button.addEventListener('click', () => { const item = state.catalog.find(entry => entry.key === button.dataset.openState); openDetail(item); send('open_detail', item.key); }));
    window.__STATE_WORKSPACE_PROBE__ = {view: 'overview', selectedState: state.selected_state};
  }
  document.querySelector('[data-action="overview"]').addEventListener('click', () => { closeDetail(); renderOverview(); });
  document.querySelectorAll('[data-action="back_overview"]').forEach(button => button.addEventListener('click', () => { closeDetail(); renderOverview(); }));
  close.addEventListener('click', () => { closeDetail(); });
  document.addEventListener('keydown', event => { if (event.key === 'Escape' && !dialog.hidden) { closeDetail(); } });
  renderOverview();
  if (state.view === 'detail') {
    openDetail(state.selected_item);
  }
})();
