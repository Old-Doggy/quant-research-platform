(function () {
  'use strict';
  const frame = document.querySelector('iframe');
  let rendered = null;
  let parentOrigin = null;
  function send(type, body) { window.parent.postMessage({isStreamlitMessage: true, type, ...body}, parentOrigin || '*'); }
  window.addEventListener('message', (event) => {
    if (event.source === window.parent && event.data?.type === 'streamlit:render') {
      parentOrigin = event.origin;
      const html = event.data.args?.html || '';
      if (html !== rendered) { rendered = html; frame.srcdoc = html; }
      send('streamlit:setFrameHeight', {height: 740});
    } else if (event.source === frame.contentWindow && event.data?.type === 'probe:strategy-action') {
      send('streamlit:setComponentValue', {value: event.data.value, dataType: 'json'});
    }
  });
  send('streamlit:componentReady', {apiVersion: 1});
})();
