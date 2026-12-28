'use strict';
let response = '';
function start(code, seconds = 15) {
  const worker = new Worker('runner.js');
  const output = {stdout:'', stderr:''};
  function finish(r) {
    if (response) return;
    worker.terminate();
    response = JSON.stringify({ok:r.ok === true, timed_out:!!r.timed_out,
      assertions:r.assertions || [], truncated:!!r.truncated,
      stdout:output.stdout, stderr:(output.stderr + (r.stderr || '')).slice(0,20000)});
  }
  worker.onmessage = ({data}) => {
    if (data.stream === 'stdout' || data.stream === 'stderr') {
      const name = data.stream;
      output[name] += String(data.text).slice(0, 20000-output[name].length);
    } else finish(data);
  };
  worker.onerror = e => finish({ok:false, stderr:e.message || 'Could not start the offline Python worker.'});
  worker.postMessage(code);
  setTimeout(() => {
    if (!response) finish({ok:false, timed_out:true, stderr:'Time limit exceeded ('+seconds+' seconds, including Python startup).'});
  }, seconds * 1000);
}
