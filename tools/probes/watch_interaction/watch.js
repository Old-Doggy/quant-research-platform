(function () {
  'use strict';
  const frame = document.createElement('iframe');
  frame.title = 'Seeded OHLC watch chart';
  frame.style.cssText = 'border:0;display:block;width:100%;height:720px;';
  document.body.style.cssText = 'margin:0;width:100%;height:720px;overflow:hidden;';
  document.body.appendChild(frame);
  let rendered = null;
  let parentOrigin = null;
  function send(type, body) {
    window.parent.postMessage({isStreamlitMessage: true, type, ...body}, parentOrigin || '*');
  }
  window.addEventListener('message', (event) => {
    if (event.source === window.parent && event.data?.type === 'streamlit:render') {
      parentOrigin = event.origin;
      const html = event.data.args?.html || '';
      if (html !== rendered) { rendered = html; frame.srcdoc = html; }
      send('streamlit:setFrameHeight', {height: 720});
    } else if (event.source === frame.contentWindow && event.data?.type === 'probe:selection') {
      send('streamlit:setComponentValue', {value: event.data.value, dataType: 'json'});
    }
  });
  send('streamlit:componentReady', {apiVersion: 1});
})();
