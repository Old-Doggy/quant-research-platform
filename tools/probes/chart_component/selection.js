(function () {
  'use strict';
  const api = window.__QUANT_CHART__, config = window.__PROBE_CONFIG__;
  if (!api) return;
  const chart = api.charts[0], root = document.getElementById('chart');
  const key = 'quant-probe-v1:' + config.chart_id + ':' + config.context_id;
  let stored = null;
  try { stored = JSON.parse(sessionStorage.getItem(key)); } catch (_) { /* Storage may be unavailable in a sandbox. */ }
  const valid = range => range && [range.from, range.to].every(Number.isFinite)
    && range.from >= 0 && range.to >= range.from && range.to <= api.lastBar;
  let preferred = valid(stored?.range) ? stored.range : chart.timeScale().getVisibleLogicalRange();
  const markers = window.__QUANT_CHART_PAYLOAD__.markers;
  const restoredSelection = stored?.selection;
  const validSelection = restoredSelection && window.__QUANT_CHART_PAYLOAD__.bars.some(bar => bar.time === restoredSelection.time)
    && (restoredSelection.event_id === null || markers.some(marker => marker.id === restoredSelection.event_id && marker.time === restoredSelection.time));
  let selection = validSelection ? restoredSelection : null;
  let sequence = Number.isSafeInteger(stored?.sequence) && stored.sequence >= 0 ? stored.sequence : 0;
  let resizing = true, dragging = false, intentUntil = 0, resizeToken = 0;
  function save() {
    try { sessionStorage.setItem(key, JSON.stringify({range: preferred, selection, sequence})); } catch (_) { /* No cross-session persistence guarantee. */ }
  }
  function userIntent() { intentUntil = performance.now() + 400; }
  for (const event of ['pointerdown', 'wheel', 'keydown']) root.addEventListener(event, userIntent, {capture: true, passive: true});
  root.addEventListener('pointerdown', () => { dragging = true; }, {capture: true});
  for (const event of ['pointerup', 'pointercancel', 'blur']) window.addEventListener(event, () => { dragging = false; userIntent(); });
  chart.timeScale().subscribeVisibleLogicalRangeChange(() => {
    if (resizing || (!dragging && performance.now() > intentUntil)) return;
    const actual = chart.timeScale().getVisibleLogicalRange();
    if (valid(actual)) { preferred = {...actual}; save(); }
  });
  function restore() {
    resizing = true;
    const token = ++resizeToken;
    requestAnimationFrame(() => requestAnimationFrame(() => {
      if (token !== resizeToken) return;
      if (valid(preferred)) api.clampRange(preferred);
      requestAnimationFrame(() => { if (token === resizeToken) resizing = false; });
    }));
  }
  new ResizeObserver(restore).observe(root);
  chart.subscribeClick(event => {
    if (typeof event.time !== 'string' || !window.__QUANT_CHART_PAYLOAD__.bars.some(bar => bar.time === event.time)) return;
    const marker = window.__QUANT_CHART_PAYLOAD__.markers.find(item => item.id === event.hoveredObjectId && item.time === event.time);
    selection = {time: event.time, event_id: marker?.id || null};
    sequence++;
    save();
    window.parent.postMessage({type: 'probe:selection', value: {
      schema: 1, context_id: config.context_id, sequence, selection,
      visible_range: chart.timeScale().getVisibleLogicalRange(),
    }}, '*');
  });
  // Diagnostics observe real chart events; they do not synthesize selections.
  window.__CHART_PROBE__ = {
    get preferredRange() { return preferred; }, get selection() { return selection; },
    get sequence() { return sequence; }, get resizing() { return resizing; },
  };
  restore();
})();
