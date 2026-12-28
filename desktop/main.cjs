const {app, BrowserWindow, ipcMain, dialog, shell} = require('electron');
const {spawn, spawnSync} = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');

let win;
const repo = 'https://github.com/AaronGrace978/appendix-b-substrate';
if (process.platform === 'win32') app.setAppUserModelId('io.bostonai.appendix');
function pythonExecutable() {
  const bundled = path.join(process.resourcesPath, 'python', 'python.exe');
  return process.env.APPENDIX_B_PYTHON || (app.isPackaged && process.platform === 'win32' && fs.existsSync(bundled) ? bundled : (process.platform === 'win32' ? 'python' : 'python3'));
}

/* One long-lived Python substrate process, JSON lines with request ids.
   Requests run concurrently; chat replies stream as {id, delta} lines. */
const ACTIONS = ['models', 'run', 'chat', 'state', 'ping', 'project', 'check', 'load_check',
  'campaign_settings', 'format_run', 'recheck'];
const pending = new Map();
let child = null, buffer = '', nextId = 1;

function startBridge() {
  if (child) return child;
  const proc = spawn(pythonExecutable(), ['-u', path.join(__dirname, '..', 'desktop_bridge.py'), path.join(app.getPath('userData'), 'research'), '--serve'],
    {windowsHide: true, stdio: ['pipe', 'pipe', 'pipe']});
  child = proc; buffer = '';
  proc.stdout.setEncoding('utf8');
  proc.stdout.on('data', chunk => {
    buffer += chunk;
    let nl;
    while ((nl = buffer.indexOf('\n')) >= 0) {
      const line = buffer.slice(0, nl); buffer = buffer.slice(nl + 1);
      let msg; try { msg = JSON.parse(line); } catch { continue; }
      const p = pending.get(msg.id);
      if (!p) continue;
      if ('delta' in msg || 'thinking' in msg || 'tool' in msg) { if (win && !win.isDestroyed()) win.webContents.send('lab:delta', {id: msg.id, delta: msg.delta, thinking: msg.thinking, tool: msg.tool}); continue; }
      pending.delete(msg.id); clearTimeout(p.timer);
      msg.ok ? p.resolve(msg.value) : p.reject(Error(msg.error));
    }
    if (buffer.length > 16 * 1024 * 1024) proc.kill();
  });
  proc.stderr.resume();
  proc.stdin.on('error', () => {});
  const died = err => {
    if (child !== proc) return;
    child = null;
    for (const [id, p] of pending) { clearTimeout(p.timer); p.reject(err || Error(p.cancelled ? 'Cancelled' : 'Substrate process exited')); pending.delete(id); }
  };
  proc.on('error', died);
  proc.on('close', () => died());
  return proc;
}

function bridge(req, id = nextId++) {
  if (!req || !ACTIONS.includes(req.action)) return Promise.reject(Error('Invalid action'));
  return new Promise((resolve, reject) => {
    const proc = startBridge();
    // Keep the original provider allowance even at four rounds of three deep passes.
    const pythonSeconds = req.action === 'chat' && req.code ? 12 * Math.min(120, Number(req.deep_verify_timeout) || 90) : 0;
    const timer = setTimeout(() => cancel(id, true), (25 * 60 + pythonSeconds) * 1000);
    pending.set(id, {resolve, reject, timer, action: req.action});
    proc.stdin.write(JSON.stringify({...req, id}) + '\n');
  });
}

function cancel(id, hard = false) {
  const p = pending.get(id);
  if (!p) return;
  p.cancelled = true;
  if (p.action === 'chat' && !hard) {
    // Streaming chat stops cooperatively; the process keeps serving other requests.
    if (child) child.stdin.write(JSON.stringify({action: 'cancel', id: 'c' + id, target: id}) + '\n');
  } else if (child) {
    // Experiments are synchronous: restart the process (other pending requests fail).
    child.kill();
  }
}

app.whenReady().then(async () => {
  win = new BrowserWindow({width: 1320, height: 880, minWidth: 960, minHeight: 640, backgroundColor: '#080b10', title: 'Appendix B', autoHideMenuBar: true,
    icon: path.join(__dirname, 'icon.png'),
    webPreferences: {preload: path.join(__dirname, 'preload.cjs'), contextIsolation: true, nodeIntegration: false, sandbox: true}});
  win.webContents.setWindowOpenHandler(() => ({action: 'deny'}));
  win.webContents.on('will-navigate', e => e.preventDefault());
  const trusted = e => e.sender === win.webContents && e.senderFrame === win.webContents.mainFrame;
  ipcMain.handle('lab:about', async e => {
    if (!trusted(e)) return;
    const version = app.getVersion();
    const {response} = await dialog.showMessageBox(win, {
      type:'info', title:'About Appendix B', message:'Appendix B  ' + version,
      icon:path.join(__dirname, 'icon.png'), defaultId:0, cancelId:0,
      detail:'Computational research and independent verification\n\nAaron Grace · BostonAI.io\nGNU AGPL v3 · With credit to DinoClaw',
      buttons:['Close', 'Release notes', 'Source & license']
    });
    if (response === 1) await shell.openExternal(repo + '/releases/tag/v' + version);
    if (response === 2) await shell.openExternal(repo + '/tree/v' + version);
  });
  const filters = [{name:'Appendix B check or evidence report', extensions:['json']}];
  ipcMain.handle('lab:importCheck', async e => {
    if (!trusted(e)) throw Error('Invalid sender');
    const file = await dialog.showOpenDialog(win, {properties:['openFile'], filters});
    if (file.canceled) return null;
    const handle = await fs.promises.open(file.filePaths[0], 'r');
    try {
      const stat = await handle.stat();
      if (!stat.isFile() || stat.size > 2000000) throw Error('Choose a JSON file up to 2 MB.');
      const input = (await handle.readFile('utf8')).replace(/^\uFEFF/, '');
      return await bridge({action:'load_check', input});
    } finally { await handle.close(); }
  });
  ipcMain.handle('lab:saveCheck', async (e, doc) => {
    if (!trusted(e)) throw Error('Invalid sender');
    const input = JSON.stringify(doc, null, 2) + '\n';
    if (Buffer.byteLength(input) > 65536) throw Error('Maximum size is 64 KiB.');
    await bridge({action:'load_check', input});
    const name = doc.schema === 'appendix-b/report/v1' ? 'report' : 'check';
    const file = await dialog.showSaveDialog(win, {defaultPath:'Appendix-B-' + name + '.json', filters});
    if (file.canceled) return false;
    await fs.promises.writeFile(file.filePath, input, 'utf8');
    return true;
  });
  ipcMain.handle('lab:request', (e, req, id) => { if (!trusted(e)) throw Error('Invalid sender'); return bridge(req, Number.isInteger(id) ? id : undefined); });
  ipcMain.handle('lab:exportRun', async (e, question, result) => {
    if (!trusted(e) || !/^[0-9a-f]{32}$/.test(result?.run_id)) throw Error('Invalid run');
    const out = await dialog.showOpenDialog(win, {title:'Save JSON and Markdown evidence', properties:['openDirectory', 'createDirectory']});
    if (out.canceled) return false;
    const files = await bridge({action:'format_run', question, result});
    const base = path.join(out.filePaths[0], 'Appendix-B-' + result.run_id);
    for (const ext of ['json','md']) await fs.promises.writeFile(base+'.'+ext, files[ext], {encoding:'utf8', flag:'wx'});
    return true;
  });
  ipcMain.handle('lab:export', async (e, project, format) => {
    if (!trusted(e) || !['md','json'].includes(format)) throw Error('Invalid export');
    const out = await dialog.showSaveDialog(win, {defaultPath:'Appendix-B.' + format,
      filters:[{name:'Research report',extensions:[format]}]});
    if (out.canceled) return false;
    const report = await bridge({action:'project', op:'export', project, format});
    await fs.promises.writeFile(out.filePath, report, 'utf8');
    return true;
  });
  ipcMain.handle('lab:newId', e => { if (trusted(e)) return nextId++; });
  ipcMain.handle('lab:cancel', (e, id) => { if (!trusted(e)) return; if (Number.isInteger(id)) cancel(id); else for (const k of [...pending.keys()]) cancel(k); });
  await win.loadFile(path.join(__dirname, 'index.html'));
  if (process.argv.includes('--smoke-test')) {
    const ui = await win.webContents.executeJavaScript("document.title.includes('Appendix B') && !!window.lab && document.querySelector('.brand img').naturalWidth > 0 && !!document.getElementById('run') && !!document.getElementById('compute').onclick && !!document.getElementById('loadCheck').onclick");
    const py = spawnSync(pythonExecutable(), ['-c', 'import sqlite3, ssl; print("ready")'], {windowsHide: true, timeout: 10000, encoding: 'utf8'});
    let served = false;
    try { served = await Promise.race([Promise.all([bridge({action:'ping'}),bridge({action:'project',op:'list'}),
      bridge({action:'check',engine:'python',input:'91 is prime'}),
      bridge({action:'check',engine:'property',input:JSON.stringify({schema:'appendix-b/check/v1',
        claim:'prime(n*n+n+41)',lower:0,upper:100,negative_control:'prime(n*n+n+40)',
        expected:'refuted',assumptions:'',require_lean:false})})])
      .then(([v,projects,result,check]) => v === 'pong' && Array.isArray(projects) &&
        result.checks[0].verdict === 'refuted' && check.report.counterexample.n === 40 &&
        check.report.versions.appendix_b === app.getVersion()), new Promise(r => setTimeout(() => r(false), 20000))]); } catch { served = false; }
    app.exit(ui && py.status === 0 && py.stdout.trim() === 'ready' && served ? 0 : 1);
  }
}).catch(err => { console.error(err); app.exit(1); });
app.on('window-all-closed', () => app.quit());
app.on('before-quit', () => { if (child) child.kill(); });
