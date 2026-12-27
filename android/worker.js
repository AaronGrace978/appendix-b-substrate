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
  function line(stream, s) {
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
    py.runPython("exec(compile(_source, 'snippet.py', 'exec'), {'__name__':'__main__'})");
    postMessage({ok:true});
  } catch (e) {
    line('stderr', String(e));
    postMessage({ok:false});
  }
};
