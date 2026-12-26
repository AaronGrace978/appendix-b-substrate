'use strict';
importScripts('pyodide.js');
onmessage = async ({data}) => {
  let stdout = '', stderr = '', ok = false;
  try {
    const py = await loadPyodide({
      indexURL: new URL('.', self.location.href).href,
      stdout: s => { if (stdout.length < 20000) stdout += s.slice(0, 20000) + '\n'; },
      stderr: s => { if (stderr.length < 20000) stderr += s.slice(0, 20000) + '\n'; }
    });
    py.globals.set('_source', data);
    py.runPython("exec(compile(_source, 'snippet.py', 'exec'), {'__name__':'__main__'})");
    ok = true;
  } catch (e) { stderr += String(e); }
  postMessage({ok, stdout:stdout.slice(0,20000), stderr:stderr.slice(0,20000)});
};
