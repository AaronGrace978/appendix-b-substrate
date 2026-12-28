'use strict';
self.fetch = async url => {
  const file = new URL(url, self.location.href).pathname.slice(1);
  if (!Object.hasOwn(files,file)) throw Error('Offline Python worker');
  const bytes = Uint8Array.from(atob(files[file]), c => c.charCodeAt(0));
  return new Response(bytes,{headers:{'content-type':file.endsWith('.wasm')?'application/wasm':'application/octet-stream'}});
};
onmessage = async ({data}) => {
  // Ship complete output lines to the shell while Python is running.
  // A terminated worker cannot deliver a final buffer.
  const left = {stdout: 20000, stderr: 20000};
  let truncated = false;
  function line(stream, s) {
    if (stream === 'stdout' && s.length + 1 > left.stdout) truncated = true;
    if (!left[stream]) return;
    const text = (s + '\n').slice(0, left[stream]);
    left[stream] -= text.length;
    postMessage({stream, text});
  }
  try {
    const py = await loadPyodide({
      indexURL: new URL('.', self.location.href).href,
      stdout: s => line('stdout', s),
      stderr: s => line('stderr', s)
    });
    py.runPython("import sys\nsys.stdout.reconfigure(line_buffering=True)\nsys.stderr.reconfigure(line_buffering=True)");
    py.globals.set('_source', data);
    let ok = true;
    try {
      py.runPython("scope = {'__name__':'__main__'}\nexec(compile(_source, 'snippet.py', 'exec'), scope)");
    } catch (e) {
      line('stderr', String(e));
      ok = false;
    }
    const assertions = JSON.parse(py.runPython("import json\njson.dumps([c for c in scope.get('checks', []) if c['passed'] or c['failed']])"));
    postMessage({ok, assertions, truncated});
  } catch (e) {
    line('stderr', String(e));
    postMessage({ok:false});
  }
};
