'use strict';
let response = '';
function start(code) {
  const worker = new Worker('runner.js');
  function finish(r) {
    worker.terminate();
    response = JSON.stringify(r);
  }
  worker.onmessage = e => finish(e.data);
  worker.onerror = e => finish({ok:false, stderr:e.message || 'Could not start the offline Python worker.'});
  worker.postMessage(code);
  setTimeout(() => {
    if (!response) finish({ok:false, timed_out:true, stderr:'Time limit exceeded (15 seconds, including Python startup).'});
  }, 15000);
}
