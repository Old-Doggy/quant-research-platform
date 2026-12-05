(function () {
  'use strict';
  const send = (eventId) => window.parent.postMessage({type: 'probe:selection', value: {schema: 1, context_id: window.__WATCH_CONFIG__.context_id, selection: {event_id: eventId}}}, '*');
  const payload = window.__QUANT_CHART_PAYLOAD__, api = window.__QUANT_CHART__;
  const priceLabel = document.querySelector('.pane-price .pane-label strong');
  if (priceLabel && window.__WATCH_CONFIG__) priceLabel.textContent = payload.symbol + ' · ' + window.__WATCH_CONFIG__.period_label;
  const panel = document.querySelector('#watch-events'), detail = document.querySelector('#watch-detail');
  const styles = document.createElement('style');
  styles.textContent = "#watch-layout{display:grid;grid-template-columns:minmax(0,1fr) 250px;gap:10px;height:100%;background:#f5f7fa}#chart{height:100%;min-width:0}#watch-panel{background:#fff;border:1px solid #d9e1e5;border-radius:4px;padding:12px;overflow:auto;color:#24343c;font:12px Arial,'Microsoft YaHei',sans-serif}#watch-panel h2{font-size:14px;margin:0 0 12px}.watch-event{display:flex;justify-content:space-between;width:100%;margin:0 0 6px;padding:8px;border:1px solid #e0e7ea;border-radius:4px;background:#fff;text-align:left;cursor:pointer}.watch-event:hover,.watch-event.selected{background:#eef6f2;border-color:#2a9d8f}.watch-detail{margin-top:12px;padding-top:12px;border-top:1px solid #e0e7ea;line-height:1.7}@media(max-width:700px){html,body{height:780px}#watch-layout{display:flex;flex-direction:column;gap:0}#watch-layout>#chart{height:600px;flex:0 0 600px}#watch-panel{height:180px;flex:0 0 180px;box-sizing:border-box}.watch-event{display:none}.watch-detail{margin-top:0;border-top:0}}";
  document.head.append(styles);
  const markerById = new Map(payload.markers.map((item) => [item.id, item]));
  let selected = null;
  function show(eventId) {
    const item = markerById.get(eventId); if (!item) return;
    selected = eventId;
    detail.innerHTML = "<div class='watch-detail'><strong>Selected event</strong><br>event_id: " + item.id + "<br>date: " + item.time + "<br>side: " + (item.position === 'belowBar' ? 'BUY' : 'SELL') + "<br>reason: " + (item.reason_code || '--') + "<br>" + (item.reason_text_public || '') + '</div>';
    panel.querySelectorAll('.watch-event').forEach((row) => row.classList.toggle('selected', row.dataset.id === eventId));
    send(eventId);
  }
  payload.markers.forEach((item) => {
    const row = document.createElement('button'); row.className = 'watch-event'; row.dataset.id = item.id; row.innerHTML = "<span>" + (item.position === 'belowBar' ? 'BUY' : 'SELL') + "<br><small>" + item.time + "</small></span><span>" + (item.reason_code || 'EVENT') + '</span>';
    row.addEventListener('click', () => { const index = payload.bars.findIndex((bar) => bar.time === item.time); api.clampRange({from: Math.max(0, index - 40), to: Math.min(api.lastBar, index + 40)}); show(item.id); }); panel.append(row);
  });
  api.charts[0].subscribeClick((event) => { const eventId = event.hoveredObjectId; if (typeof eventId === 'string' && markerById.has(eventId)) show(eventId); });
  window.__WATCH_PROBE__ = {get selected() { return selected; }, researchRuns: 0, markerCount: payload.markers.length};
})();
