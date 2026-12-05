(function () {
  'use strict';
  const state = window.__SHOWCASE_STATE__, content = document.querySelector('#showcase-content'), title = document.querySelector('#showcase-title');
  const selected = () => state.projects.find(item => item.model_id === state.selected_project);
  const labels = {open_overview: '项目总览', open_detail: '项目详情', open_work: '研究工作量', open_evidence: '证据状态', open_limits: '限制边界'};
  const send = (action) => window.parent.postMessage({type: 'probe:showcase-action', value: {schema: 1, context_id: state.context_id, action}}, '*');
  const list = values => '<ul>' + values.map(item => '<li>' + item + '</li>').join('') + '</ul>';
  function projectButtons() { return '<div class="project-list">' + state.projects.map(item => '<button class="' + (item.model_id === state.selected_project ? 'active' : '') + '" data-project="' + item.model_id + '"><span><strong>' + item.model_id + '</strong> · ' + item.title + '</span><span>' + item.status_label + '</span></button>').join('') + '</div>'; }
  function layers(project) { return project.evidence_layers.map(layer => '<div class="layer" data-layer-key="' + layer.key + '"><strong>' + layer.label + '</strong><br><span class="hint">' + layer.status_label + ' · ' + layer.period + '</span>' + (Object.keys(layer.metrics).length ? '<br><span class="hint">' + Object.entries(layer.metrics).map(([key, value]) => key + ': ' + Number(value).toFixed(3)).join(' · ') + '</span>' : '<br><span class="hint" data-runtime-note="true">无绩效指标；运行状态不等同历史表现</span>') + '</div>').join(''); }
  function render(action) {
    const project = selected();
    document.querySelectorAll('#showcase-nav button').forEach(button => button.classList.toggle('selected', button.dataset.action === action));
    title.textContent = labels[action] || '作品工作区';
    if (action === 'open_overview') content.innerHTML = '<section class="card"><h3>七个研究项目</h3><p class="hint">先看研究问题、工作量和证据状态，再查看经过脱敏的聚合结果。页面不按收益排序。</p>' + projectButtons() + '</section>';
    else if (action === 'open_detail') content.innerHTML = '<section class="card"><h3>' + project.title + '</h3><span class="tag">' + project.category + '</span><span class="tag ' + (project.status === 'review_required' ? 'review' : '') + '">' + project.status_label + '</span><p class="hint">' + project.summary + '</p><h3>研究问题</h3><p class="hint">' + project.research_question + '</p></section>';
    else if (action === 'open_work') content.innerHTML = '<div class="grid"><section class="card"><h3>已完成工作</h3>' + list(project.work_completed) + '</section><section class="card"><h3>方法与工程类别</h3>' + list(project.methods) + '</section></div>';
    else if (action === 'open_evidence') content.innerHTML = '<section class="card"><h3>证据层</h3><p class="hint">来源：curated research summary · disclosure: public_redacted</p>' + layers(project) + '</section>';
    else content.innerHTML = '<section class="card"><h3>限制与研究边界</h3>' + list(project.limitations) + '<p class="hint">当前仅展示脱敏摘要；精确参数、模型权重、目标持仓、账户信息和私有路径不会进入此页面。</p></section>';
    document.querySelectorAll('[data-project]').forEach(button => button.addEventListener('click', () => { window.__SHOWCASE_PROBE__.selectedProject = button.dataset.project; window.parent.postMessage({type: 'probe:showcase-project', project: button.dataset.project}, '*'); }));
    window.__SHOWCASE_PROBE__ = {selected: action, selectedProject: state.selected_project};
  }
  document.querySelectorAll('#showcase-nav button').forEach(button => button.addEventListener('click', () => { render(button.dataset.action); send(button.dataset.action); }));
  render(state.selected_action || 'open_overview');
})();
