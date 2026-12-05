(function () {
  'use strict';
  const state = window.__M0_STATE__;
  const title = document.querySelector('#m0-title');
  const eyebrow = document.querySelector('#m0-eyebrow');
  const summary = document.querySelector('#m0-summary');
  const headline = document.querySelector('#m0-headline');
  const list = document.querySelector('#m0-list');
  const status = document.querySelector('#m0-status-label');
  const mobile = document.querySelector('#m0-mobile-select');
  function render(page) {
    const content = state.pages.find(item => item.id === page) ? state.content : state.content;
    state.active_page = page;
    const body = {watch: {eyebrow:'历史行情 / Historical market data',title:'看盘',summary:'个股行情、K线、指标和数据质量',headline:'先看清楚数据，再开始研究',items:['DEMO · 日线 · seeded demo','K线与成交量','指标面板：默认一副图','数据质量：READY / DATA_BLOCKED'],status:'READY'},research:{eyebrow:'因子诊断 / Factor research',title:'因子研究',summary:'因子目录、样本、IC和分层诊断',headline:'从样本和可用时点开始',items:['因子目录与输入字段','预检：样本量、缺失和PIT','Rank IC、分层收益、换手','结果：因子诊断，不等同成交回测'],status:'SEEDED DEMO'},strategy:{eyebrow:'离线回测 / Offline simulation',title:'策略与组合',summary:'买卖规则、离线回测、组合资金和风险',headline:'买卖规则和资金账本分开看',items:['公开模板 / 因子草案 / 历史证据','买入、退出、仓位和成本','模拟订单、成交、现金和持仓','失败、拒单和限制保留'],status:'OFFLINE ONLY'},showcase:{eyebrow:'公开作品 / Public-redacted work',title:'作品',summary:'七个研究项目的公开脱敏成果',headline:'用研究问题和工作量讲清楚成果',items:['七个项目统一详情结构','工作量、方法、验证和限制','model2/model6复核状态保留','model7三层证据分开显示'],status:'PUBLIC REDACTED'}}[page];
    eyebrow.textContent=body.eyebrow; title.textContent=body.title; summary.textContent=body.summary; headline.textContent=body.headline; status.textContent=body.status; list.innerHTML=body.items.map(item=>'<li>'+item+'</li>').join(''); document.querySelectorAll('#m0-nav button').forEach(button=>button.classList.toggle('active',button.dataset.page===page)); mobile.value=page; window.__M0_PROBE__={selectedPage:page};
  }
  document.querySelectorAll('#m0-nav button').forEach(button=>button.addEventListener('click',()=>render(button.dataset.page)));
  mobile.addEventListener('change',event=>render(event.target.value));
  render(state.active_page || 'watch');
})();
