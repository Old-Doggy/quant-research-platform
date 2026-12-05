(function () {
  'use strict';
  const frame = document.getElementById('chart-frame');
  let rendered = null, parentOrigin = null;
  function send(type, body) {
    window.parent.postMessage({isStreamlitMessage: true, type, ...body}, parentOrigin || '*');
  }
  window.addEventListener('message', event => {
    if (event.source === window.parent && event.data?.type === 'streamlit:render') {
      parentOrigin = event.origin;
      const args = event.data.args;
      if (rendered !== args.html) {
        rendered = args.html;
        frame.srcdoc = args.html;
      }
      send('streamlit:setFrameHeight', {height: 520});
    } else if (event.source === frame.contentWindow && event.data?.type === 'probe:selection') {
      send('streamlit:setComponentValue', {value: event.data.value, dataType: 'json'});
    }
  });
  send('streamlit:componentReady', {apiVersion: 1});
})();
