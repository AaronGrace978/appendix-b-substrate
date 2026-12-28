const {contextBridge, ipcRenderer} = require('electron');
contextBridge.exposeInMainWorld('lab', {
  request: (req, id) => ipcRenderer.invoke('lab:request', req, id),
  exportReport: (project, format) => ipcRenderer.invoke('lab:export', project, format),
  exportRun: (question, result) => ipcRenderer.invoke('lab:exportRun', question, result),
  about: () => ipcRenderer.invoke('lab:about'),
  importCheck: () => ipcRenderer.invoke('lab:importCheck'),
  saveCheck: doc => ipcRenderer.invoke('lab:saveCheck', doc),
  newId: () => ipcRenderer.invoke('lab:newId'),
  cancel: id => ipcRenderer.invoke('lab:cancel', id),
  onDelta: fn => { const h = (_e, m) => fn(m); ipcRenderer.on('lab:delta', h); return () => ipcRenderer.removeListener('lab:delta', h); }
});
