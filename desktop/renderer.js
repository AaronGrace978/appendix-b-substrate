'use strict';
const $ = id => document.getElementById(id);
const PROVIDERS = [['openai','OpenAI'],['anthropic','Anthropic'],['openrouter','OpenRouter'],['ollama-cloud','Ollama Cloud'],['ollama-local','Ollama Local']];
const CUSTOM = '__custom__';
const PHASE_COLORS = {DECOMPOSE:'var(--teal)', ATTACK:'var(--amber)', VERIFY:'var(--green)', CONCLUDE:'var(--violet)'};

const store = {
  get(k){ try { return localStorage.getItem('appendixb.'+k); } catch { return null; } },
  set(k,v){ try { localStorage.setItem('appendixb.'+k, v); } catch {} }
};

for (const [value,label] of PROVIDERS) { $('provider').add(new Option(label,value)); $('reviewProvider').add(new Option(label,value)); }
$('reviewProvider').add(new Option('No reviewer',''),0); $('reviewProvider').value='';
$('provider').value = store.get('provider') || 'openai';
$('about').onclick = () => window.lab.about();
$('fallbackModel').value = store.get('fallbackModel') || '';
$('fallbackModel').onchange = () => store.set('fallbackModel', $('fallbackModel').value.trim());
function updateFallback() {
  const on = $('useFallback').checked;
  $('fallbackModel').disabled = !on;
  const targets = [$('cloudFallback').value.trim() && 'cloud', on && 'local'].filter(Boolean);
  $('fallbackSummary').textContent = 'Fallback · ' + (targets.join(' → ') || 'off');
}
function routing(p) {
  const enabled = $('useFallback').checked && p.name !== 'ollama-local';
  return {fallback_models:$('cloudFallback').value.trim(), enable_local_fallback:enabled,
    fallback_model:enabled ? $('fallbackModel').value.trim() : null};
}
$('cloudFallback').oninput = updateFallback;
$('useFallback').onchange = () => {
  updateFallback();
  if ($('useFallback').checked) $('fallbackModel').focus();
};

/* ── status ───────────────────────────── */
function status(text, state='') { $('status').textContent = text; $('status').title = text; $('dot').className = 'dot ' + state; }

/* ── busy flags: the substrate process serves requests concurrently ── */
let chatId = null, labId = null, loading = false, cancelled = false, labCancelled = false;
function setChatBusy(on) {
  const send = $('send');
  if (on) { send.classList.add('stop'); send.innerHTML = 'Stop'; }
  else { send.classList.remove('stop'); send.innerHTML = 'Send <span class="mono" style="opacity:.6">↵</span>'; }
}
function setLabBusy(on) { $('run').disabled = on; $('cancel').disabled = !on; }
function setLoading(on) { loading = on; $('discover').disabled = on; $('reviewDiscover').disabled = on; }

/* ── model dropdowns ──────────────────── */
function modelValue(selectId, inputId) {
  return $(selectId).value === CUSTOM ? $(inputId).value.trim() : $(selectId).value;
}
function fillModels(selectId, inputId, models, keep) {
  const sel = $(selectId);
  const opts = models.map(m => new Option(m, m));
  opts.push(new Option('Custom model ID…', CUSTOM));
  sel.replaceChildren(...opts);
  if (keep && models.includes(keep)) sel.value = keep;
  else if (keep) { sel.value = CUSTOM; $(inputId).value = keep; }
  $(inputId).hidden = sel.value !== CUSTOM;
}
for (const [s,i] of [['modelSelect','model'],['reviewModelSelect','reviewModel']]) {
  $(s).onchange = () => { $(i).hidden = $(s).value !== CUSTOM; if (!$(i).hidden) $(i).focus(); if (s === 'modelSelect') saveModel(); };
}
$('model').onchange = saveModel;
function saveModel(){ const m = modelValue('modelSelect','model'); if (m) store.set('model.'+$('provider').value, m); updateReady(); loadState(); }

function config(review=false) {
  return review
    ? {name:$('reviewProvider').value, key:$('reviewKey').value, model:modelValue('reviewModelSelect','reviewModel')}
    : {name:$('provider').value, key:$('key').value, model:modelValue('modelSelect','model')};
}

async function discover(review=false, quiet=false) {
  if (loading) return;
  const p = config(review);
  if (!p.name) { status('Choose a reviewer provider first.', 'err'); return; }
  const btn = review ? $('reviewDiscover') : $('discover');
  setLoading(true); btn.classList.add('spin'); status('Loading models from '+labelOf(p.name)+'…', 'busy');
  try {
    const models = await window.lab.request({action:'models', provider:p});
    const keep = review ? p.model : (p.model || store.get('model.'+p.name));
    fillModels(review ? 'reviewModelSelect' : 'modelSelect', review ? 'reviewModel' : 'model', models, keep);
    status(models.length + ' models from ' + labelOf(p.name) + '.', 'ok');
    if (!review) saveModel();
  } catch (e) {
    fillModels(review ? 'reviewModelSelect' : 'modelSelect', review ? 'reviewModel' : 'model', [], p.model);
    status(quiet && /key required/i.test(e.message) ? 'Enter a '+labelOf(p.name)+' key, then refresh models.' : clean(e.message), 'err');
  } finally { setLoading(false); btn.classList.remove('spin'); }
}
const labelOf = v => (PROVIDERS.find(p => p[0] === v) || [,v])[1];
const clean = m => String(m).replace(/^Error invoking remote method '[^']+': (Error: )?/, '').replace(/^\w+Error: /, '');
$('discover').onclick = () => discover(false);
$('reviewDiscover').onclick = () => discover(true);
// Keys are remembered per provider for this session only (memory, never disk).
const sessionKeys = {};
let lastProvider = $('provider').value;
$('provider').onchange = () => {
  sessionKeys[lastProvider] = $('key').value;
  lastProvider = $('provider').value;
  $('key').value = sessionKeys[lastProvider] || '';
  store.set('provider', lastProvider);
  discover(false, true);
};
$('key').addEventListener('input', () => { sessionKeys[$('provider').value] = $('key').value; });
$('key').addEventListener('keydown', e => { if (e.key === 'Enter') discover(false); });
function updateReady(){ const m = modelValue('modelSelect','model'); if (!chatId && !labId && m) status(labelOf($('provider').value)+' · '+m, 'ok'); }
async function loadState() {
  const p = config(); if (!p.model) return;
  try { gauges(await window.lab.request({action:'state', provider:{name:p.name, model:p.model}}), p.model); } catch {}
}

/* ── tabs ─────────────────────────────── */
for (const tab of document.querySelectorAll('nav button')) tab.onclick = () => {
  for (const t of document.querySelectorAll('nav button')) t.setAttribute('aria-selected', t === tab);
  for (const v of document.querySelectorAll('.view')) v.classList.toggle('active', v.id === tab.dataset.view);
  if (tab.dataset.view === 'chatView') $('prompt').focus();
};

/* ── chat ─────────────────────────────── */
let history = [], projectId = '', journal = [], scratch = [], scratchHistory = [];
$('adaptive').checked = store.get('adaptive') === '1';
$('adaptive').onchange = () => {
  if ($('adaptive').checked) { $('protocol').checked = true; store.set('protocol','1'); }
  store.set('adaptive',$('adaptive').checked ? '1' : '0');
};
$('protocol').checked = store.get('protocol') === '1';
$('codeTool').checked = store.get('code') !== '0';
$('codeTool').onchange = () => store.set('code', $('codeTool').checked ? '1' : '0');
$('protocol').onchange = () => {
  if (!$('protocol').checked) { $('adaptive').checked = false; store.set('adaptive','0'); }
  store.set('protocol', $('protocol').checked ? '1' : '0');
};

function el(tag, cls, text, parent) { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; if (parent) parent.append(e); return e; }

/* ── light LaTeX → Unicode, for models that ignore the "no LaTeX" instruction ── */
const MATH_MARK = '⁣';
const TEX_SYM = {mapsto:'↦', to:'→', rightarrow:'→', Rightarrow:'⇒', leftarrow:'←', iff:'⇔', implies:'⇒', le:'≤', leq:'≤', ge:'≥', geq:'≥',
  neq:'≠', ne:'≠', times:'×', cdot:'·', cdots:'⋯', ldots:'…', dots:'…', infty:'∞', pm:'±', approx:'≈', equiv:'≡', in:'∈', notin:'∉',
  subset:'⊂', subseteq:'⊆', cup:'∪', cap:'∩', forall:'∀', exists:'∃', sum:'Σ', prod:'Π', mid:'|', lfloor:'⌊', rfloor:'⌋', lceil:'⌈',
  rceil:'⌉', alpha:'α', beta:'β', gamma:'γ', delta:'δ', epsilon:'ε', theta:'θ', lambda:'λ', mu:'μ', pi:'π', sigma:'σ', phi:'φ',
  omega:'ω', Delta:'Δ', Sigma:'Σ', Omega:'Ω', bmod:'mod', log:'log', ln:'ln', max:'max', min:'min', gcd:'gcd', lim:'lim', sin:'sin', cos:'cos'};
const SUP = {'0':'⁰','1':'¹','2':'²','3':'³','4':'⁴','5':'⁵','6':'⁶','7':'⁷','8':'⁸','9':'⁹','+':'⁺','-':'⁻','n':'ⁿ','(':'⁽',')':'⁾'};
function texToText(t) {
  let s = t;
  s = s.replace(/\\begin\{cases\}([\s\S]*?)\\end\{cases\}/g, (_, body) => body.split(/\\\\(?:\[[^\]]*\])?/).map(r => r.trim()).filter(Boolean)
    .map(r => { const [a, b] = r.split('&'); return (a || '').replace(/,\s*$/, '').trim() + (b ? ' if ' + b.trim().replace(/[,.]\s*$/, '') : ''); }).join(';  '));
  s = s.replace(/\\\\(?:\[[^\]]*\])?/g, ' ');
  s = s.replace(/\{,\}/g, ',').replace(/\\[,;!:]/g, ' ').replace(/\\q?quad/g, '  ');
  for (let i = 0; i < 3; i++) {
    s = s.replace(/\\(?:boxed)\{([^{}]*)\}/g, '**$1**')
         .replace(/\\(?:text|mathrm|mathbf|mathit|operatorname|textbf|mathbb)\{([^{}]*)\}/g, '$1')
         .replace(/\\frac\{([^{}]*)\}\{([^{}]*)\}/g, '($1)/($2)')
         .replace(/\\sqrt\{([^{}]*)\}/g, '√($1)')
         .replace(/\\pmod\{([^{}]*)\}/g, '(mod $1)');
  }
  s = s.replace(/\^\{([0-9+\-n()]+)\}|\^([0-9n])/g, (m, a, b) => [...(a || b)].map(c => SUP[c] || c).join(''));
  s = s.replace(/\^\{([^{}]*)\}/g, '^($1)').replace(/_\{([^{}]*)\}/g, '_$1');
  s = s.replace(/\\left|\\right|\\big|\\Big|\\displaystyle/g, '');
  s = s.replace(/\\([A-Za-z]+)/g, (m, w) => TEX_SYM[w] ?? w);
  s = s.replace(/\\([{}%$#&_])/g, '$1').replace(/[{}]/g, '');
  return s.replace(/[ \t]{3,}/g, '  ').trim();
}
function cleanTex(text) {
  // Leave fenced code alone; convert display and inline math elsewhere.
  return String(text).split(/(```[\s\S]*?(?:```|$))/).map((part, i) => i % 2 ? part : part
    .replace(/\\\[([\s\S]*?)\\\]|\$\$([\s\S]*?)\$\$/g, (_, a, b) => '\n' + MATH_MARK + texToText(a ?? b).replace(/\n+/g, ' ') + '\n')
    .replace(/\\\(([\s\S]*?)\\\)/g, (_, a) => texToText(a))).join('');
}

const PHASE_NUM = {DECOMPOSE:'01', ATTACK:'02', VERIFY:'03', CONCLUDE:'04'};
function phaseOf(line) {
  const m = line.match(/^\s*(?:#{1,4}\s*)?\**\s*([A-Za-z]+)\s*\**\s*:?\s*\**\s*(.*)$/);
  if (!m) return null;
  let word = m[1].toUpperCase(); if (word === 'CONCLUSION') word = 'CONCLUDE';
  if (!PHASE_NUM[word]) return null;
  // Uppercase heading word, or the word alone on its line; avoids "Attack this claim…" prose.
  if (m[1] !== m[1].toUpperCase() && m[2].trim()) return null;
  return {key: word, rest: m[2].trim()};
}

function inline(text, target) {
  for (const seg of text.split(/(`[^`]+`|\*\*[^*]+\*\*|__[^_]+__|\*[^*\s][^*]*?\*|_[^_\s][^_]*?_(?!\w))/)) {
    if (!seg) continue;
    if (/^`[^`]+`$/.test(seg)) el('code', '', seg.slice(1, -1), target);
    else if (/^(\*\*|__).+\1$/.test(seg)) inline(seg.slice(2, -2), el('strong', '', null, target));
    else if (/^[*_].+[*_]$/.test(seg) && seg.length > 2) el('em', '', seg.slice(1, -1), target);
    else target.append(seg);
  }
}

function renderBody(text, target, seen) {
  target.replaceChildren(); target.classList.remove('streaming');
  const lines = cleanTex(String(text).replace(/\r/g, '')).split('\n');
  let box = target, para = [], list = null, listKind = '';
  const flush = () => {
    if (para.length) { const p = el('p', '', null, box); para.forEach((l, i) => { if (i) p.append(el('br')); inline(l, p); }); para = []; }
  };
  const endList = () => { list = null; listKind = ''; };
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const fence = line.match(/^\s*```/);
    if (fence) {
      flush(); endList();
      const code = [];
      while (++i < lines.length && !/^\s*```/.test(lines[i])) code.push(lines[i]);
      el('code', '', code.join('\n'), el('pre', '', null, box));
      continue;
    }
    const ph = phaseOf(line);
    if (ph) {
      flush(); endList();
      box = el('section', 'sec', null, target);
      box.style.setProperty('--c', PHASE_COLORS[ph.key]);
      const h = el('div', 'sec-h', null, box); el('i', '', PHASE_NUM[ph.key], h); h.append(ph.key);
      if (seen) { if (seen.has(ph.key)) el('small', 'cont', 'continued', h); seen.add(ph.key); }
      if (ph.rest) para.push(ph.rest);
      continue;
    }
    if (!line.trim()) { flush(); endList(); continue; }
    if (line.startsWith(MATH_MARK)) { flush(); endList(); inline(line.slice(1), el('div', 'math', null, box)); continue; }
    if (/^\s*(-{3,}|\*{3,}|_{3,})\s*$/.test(line)) { flush(); endList(); el('hr', '', null, box); continue; }
    const hd = line.match(/^\s*#{1,4}\s+(.*)$/);
    if (hd) { flush(); endList(); inline(hd[1].replace(/\*\*/g, ''), el('h3', '', null, box)); continue; }
    const li = line.match(/^\s*([-*•+]|\d+[.)])\s+(.*)$/);
    if (li) {
      flush();
      const kind = /\d/.test(li[1]) ? 'ol' : 'ul';
      if (!list || listKind !== kind) { list = el(kind, '', null, box); listKind = kind; if (kind === 'ol') list.start = parseInt(li[1], 10) || 1; }
      inline(li[2], el('li', '', null, list));
      continue;
    }
    if (list && /^\s{2,}\S/.test(line)) { const last = list.lastElementChild; last.append(' '); inline(line.trim(), last); continue; }
    endList(); para.push(line.trim());
  }
  flush();
}

function nearBottom() { const log = $('log'); return log.scrollHeight - log.scrollTop - log.clientHeight < 140; }
function toBottom() { const log = $('log'); log.scrollTop = log.scrollHeight; $('jump').hidden = true; }

function addMessage(role, text, meta='') {
  $('empty')?.remove();
  const stick = nearBottom();
  const row = el('div', 'msg ' + role, null, $('thread'));
  if (role === 'user') { el('div', 'bubble', text, row); if (stick || true) toBottom(); return row; }
  el('div', 'av', role === 'error' ? '!' : 'B', row);
  const col = el('div', '', null, row);
  const who = el('div', 'who', null, col);
  who.append(role === 'error' ? 'Error' : 'Model');
  el('em', 'meta', meta, who);
  if (role === 'assistant') {
    const copy = el('button', 'copy', 'Copy', who); copy.type = 'button';
    copy.onclick = async () => { try { await navigator.clipboard.writeText(row.dataset.raw || ''); copy.textContent = 'Copied'; setTimeout(() => copy.textContent = 'Copy', 1200); } catch {} };
  }
  row.dataset.raw = text;
  const body = el('div', 'body', null, col);
  if (role === 'assistant') renderBody(text, body); else body.textContent = text;
  if (stick) toBottom();
  return row;
}
$('log').addEventListener('scroll', () => { if (nearBottom()) $('jump').hidden = true; });
$('jump').onclick = toBottom;

function renderChecks(checks, col) {
  if (!checks || !checks.length) return;
  const box = el('div', 'checks', null, col);
  el('div', 'label', 'Independent checks · computed in Python', box);
  for (const c of checks) {
    const chip = el('div', 'check ' + c.verdict, null, box);
    el('b', '', c.verdict === 'supported' ? '✓' : '✗', chip);
    el('span', '', c.claim, chip);
    el('em', '', c.detail, chip);
    chip.title = c.kind;
  }
}

const RUN_RE = /```[ \t]*(?:python|py)[ \t]+run[ \t]*\n[\s\S]*?(?:```|$)/gi;
const proseOf = text => String(text || '').replace(/^\[ran code\]$/gim,'[Unconfirmed model text]').replace(RUN_RE, '').replace(/\n{3,}/g, '\n\n').trim();

function runCard(r, pending = false) {
  const card = document.createElement('div');
  card.className = 'run ' + (pending ? 'pending' : r.ok && !r.verification_error ? 'ok' : 'fail');
  const h = el('div', 'run-h', null, card);
  el('span', 'tag', r.tier === 'deep_verify' ? 'DEEP VERIFY' : r.tier === 'fast_probe' ? 'FAST PROBE' : 'PYTHON', h);
  el('span', '', pending ? 'running…' : 'ran in ' + r.seconds + 's', h);
  el('span', 'st', pending ? '●' : r.timed_out ? (r.stdout ? 'timed out · partial output' : 'timed out') : r.verification_error && r.ok ? '✗ check failed' : r.ok ? '✓ exit 0' : '✗ exit ' + r.exit, h);
  const d = el('details', '', null, card); el('summary', '', 'code', d);
  el('pre', '', (r.code || '').replace(/\n$/, ''), d);
  if (r.stdout_sha256) el('pre', '', 'Stdout SHA-256\n'+r.stdout_sha256, d);
  if (r.verification_error) el('p','notice',r.verification_error,card);
  if (!pending) {
    el('pre', 'out', r.stdout || '(no output)', card);
    if (r.stderr && r.stderr.trim()) el('pre', 'err', r.stderr.trim(), card);
  }
  const reuse = el('button','ghost','Reuse script',d);
  reuse.onclick = () => {
    $('tabChat').click();
    $('prompt').value += '\nReview this Python script:\n```python\n'+r.code+'\n```'; grow(); $('prompt').focus();
  };
  return card;
}

function offerRepair(col, task, r) {
  const script = r.segments?.filter(s => s.type === 'run').at(-1);
  if (!r.run_id || r.verdict !== 'inconclusive' || !script?.assertions?.some(a => a.failed)) return;
  const button = el('button','secondary repair-link','Repair in new run',col);
  button.onclick = () => openRepair({schema:'appendix-b/campaign-run/v1', task, verdict:r.verdict,
    run_id:r.run_id, scripts:[script]});
}
function openRepair(doc) {
  if (chatId || switching) return status('Wait for the current run to finish.', 'err');
  const script = doc.scripts.at(-1), failure = script.assertions.find(a => a.failed);
  const dialog = $('repairDialog'), source = $('repairSource'), model = config().model;
  $('repairTitle').textContent = 'Repair assertion at line ' + failure.line + ' · ' + failure.passed + ' passed, ' + failure.failed + ' failed';
  $('repairTask').textContent = doc.task;
  $('repairError').textContent = script.stderr || script.verification_error || 'Assertion failed.';
  source.value = script.code;
  const canAsk = !!model && $('codeTool').checked && !$('prompt').value.trim();
  $('repairProvider').textContent = canAsk
    ? 'Ask model sends the original task, source, error and conversation to ' + model +
      ' and configured backups. Charges may apply. Test edits locally first.'
    : 'To ask a model, select it, turn on Code and clear any unsent draft.';
  $('askRepair').disabled = !canAsk;
  source.oninput = () => { $('askRepair').disabled = !canAsk || source.value !== script.code; };
  $('closeRepair').onclick = () => dialog.close();
  $('askRepair').onclick = () => {
    dialog.close();
    $('tabChat').click();
    $('prompt').value = doc.task;
    send(false, doc);
  };
  $('localRepair').onclick = async () => {
    if (switching || chatId || !source.value.trim()) return;
    if (!$('deepSeconds').checkValidity() || !$('deepSeconds').value) {
      dialog.close();
      $('deepSeconds').closest('details').open = true;
      $('deepSeconds').focus();
      return status('Choose a Deep Verify limit of 60–120 seconds.', 'err');
    }
    const python = source.value;
    dialog.close();
    switching = true;
    $('send').disabled = true;
    status('Testing the repair locally…', 'busy');
    try {
      const result = await window.lab.request({action:'recheck', project:projectId, repair:doc, python,
        deep_verify_timeout:$('deepSeconds').valueAsNumber});
      journal.push({question:doc.task, result, status:'complete'});
      $('tabChat').click();
      renderJournal(); drawLedger();
      status(result.reason, result.segments.at(-1)?.verification_error ? 'err' : 'ok');
    } catch (e) {
      errorStatus(e);
      $('repairError').textContent = clean(e.message);
      dialog.showModal();
    } finally { switching = false; $('send').disabled = false; }
  };
  dialog.showModal();
  const start = source.value.split('\n').slice(0,failure.line-1).reduce((n,line)=>n+line.length+1,0);
  source.focus();
  source.setSelectionRange(start, start + source.value.slice(start).split('\n')[0].length);
  source.scrollTop = (failure.line-1)*parseFloat(getComputedStyle(source).lineHeight) - source.clientHeight/2;
}

function offerContinuation(col, r) {
  if (!r.incomplete || !r.runs || projectId) return;
  const button = el('button','secondary','Draft follow-up from results',col);
  button.onclick = () => {
    if (chatId || projectId) return;
    if ($('prompt').value.trim()) return status('Save or send your draft first.', 'err');
    $('prompt').value = 'Continue from the recorded Python results. Focus on unfinished checks. Use a cheaper method for any computation that timed out.';
    grow();
    $('prompt').focus();
  };
}
async function send(resume = false, repair = null) {
  if(switching) return;
  if (chatId) { cancelled = true; window.lab.cancel(chatId); return; }
  const text = $('prompt').value.trim();
  if (!text) return;
  const p = config();
  if ($('codeTool').checked && (!$('deepSeconds').checkValidity() || !$('deepSeconds').value)) {
    $('deepSeconds').closest('details').open = true;
    $('deepSeconds').focus();
    return status('Choose a Deep Verify limit of 60–120 seconds.', 'err');
  }
  const route = routing(p);
  if (route.fallback_model === '') {
    $('fallbackSettings').open = true;
    $('fallbackModel').focus();
    return status('Enter a local fallback model or switch fallback off.', 'err');
  }
  if (!p.model) { status('Choose a model first — refresh the list or pick Custom model ID.', 'err'); $('modelSelect').focus(); return; }
  for (const old of document.querySelectorAll('#thread .msg.error')) old.remove();
  history.push({role:'user', content:text});
  addMessage('user', text);
  $('prompt').value = ''; grow();
  const row = addMessage('assistant', '');
  const col = row.querySelector('.body').parentElement;
  let body = row.querySelector('.body');
  const typing = () => { body.innerHTML = '<span class="typing"><span></span><span></span><span></span></span>'; body.classList.add('streaming'); };
  typing();
  cancelled = false;
  const id = await window.lab.newId(); chatId = id; setChatBusy(true);
  const useCode = $('codeTool').checked;
  status('Streaming · ' + p.model, 'busy');
  if ($('protocol').checked) scanPipeline(true);
  let streamed = '', seg = '', fresh = true, runs = 0;
  let thinkBox = null, thinkText = null, thought = '';
  const ensureThink = () => {
    if (thinkBox) return;
    thinkBox = document.createElement('details'); thinkBox.className = 'think'; thinkBox.open = true;
    const sum = el('summary', '', null, thinkBox); el('span', 'pulse', null, sum); el('span', 'lbl', 'Reasoning…', sum);
    thinkText = el('div', 'think-text', null, thinkBox);
    col.querySelector('.body').before(thinkBox);
  };
  const off = window.lab.onDelta(m => {
    if (m.id !== id) return;
    const stick = nearBottom();
    if (m.thinking) {
      ensureThink(); thought += m.thinking; thinkText.textContent = thought;
      thinkText.scrollTop = thinkText.scrollHeight;
      thinkBox.open = true; thinkBox.classList.remove('done'); thinkBox.querySelector('.lbl').textContent = 'Reasoning…';
    }
    if (m.delta) {
      if (fresh) { body.textContent = ''; fresh = false; if (thinkBox) { thinkBox.open = false; thinkBox.querySelector('.lbl').textContent = 'Reasoning'; thinkBox.classList.add('done'); } }
      seg += m.delta; streamed += m.delta; body.textContent = proseOf(seg) || seg;
    }
    if (m.tool) {
      // Close the current text segment, show the run, open a new segment for the model's follow-up.
      runs++;
      body.classList.remove('streaming'); renderBody(proseOf(seg), body); if (!proseOf(seg)) body.remove();
      col.append(runCard(m.tool));
      body = el('div', 'body', null, col); typing(); seg = ''; fresh = true;
      status('Ran code (' + runs + ') · ' + p.model + ' continuing…', 'busy');
    }
    if (stick) $('log').scrollTop = $('log').scrollHeight; else $('jump').hidden = false;
  });
  try {
    const r = await window.lab.request({action:'chat', stream:true, provider:p, ...route, ...(repair ? {repair} : {}),
      deep_verify_timeout:$('deepSeconds').valueAsNumber,
      messages:projectId ? [history.at(-1)] : history, project:projectId, resume:resume===true,
      adaptive:$('adaptive').checked, protocol:$('protocol').checked, code:useCode}, id);
    if (thinkBox) { thinkBox.classList.add('done'); thinkBox.querySelector('.lbl').textContent = 'Reasoning · ' + (r.thinking || thought).length.toLocaleString() + ' chars'; if (r.text) thinkBox.open = false; }
    const reply = r.text || streamed;
    if (!reply.trim() && (r.thinking || thought)) {
      body.classList.remove('streaming'); body.replaceChildren();
      el('p', 'notice', 'No final answer: ' + (r.notice || 'the model only returned reasoning.'), body);
      history.pop(); $('prompt').value = text; grow();
      row.querySelector('.who .meta').textContent = r.model + ' · ' + r.seconds.toFixed(1) + 's · reasoning only';
      status('Reasoning only, no answer. Your prompt is back in the box to retry.', 'err');
      return;
    }
    if (!reply.trim()) throw Error(r.cancelled ? 'Stopped before any text arrived.' : 'Empty reply');
    for (const t of (r.turns && r.turns.length ? r.turns : [{role:'assistant', content:reply}])) history.push(t);
    const stick = nearBottom();
    row.dataset.raw = reply;
    // Rebuild the reply from its segments: text, code runs, notices.
    for (const old of col.querySelectorAll(':scope > .body, :scope > .run')) old.remove();
    const seenPhases = new Set();
    for (const s of (r.segments && r.segments.length ? r.segments : [{type:'text', text:reply}])) {
      if (s.type === 'run') col.append(runCard(s));
      else if (s.type === 'notice') el('p', 'notice', s.text, el('div', 'body', null, col));
      else { const prose = proseOf(s.text); if (prose) renderBody(prose, el('div', 'body', null, col), seenPhases); }
    }
    body = col.querySelector(':scope > .body') || el('div', 'body', null, col);
    const u = r.usage || {};
    const tokens = (u.output_tokens ?? u.completion_tokens ?? u.eval_count);
    row.querySelector('.who .meta').textContent = r.model + ' · ' + r.seconds.toFixed(1) + 's' + (tokens != null ? ' · ' + tokens + ' tok' : '') + (r.runs ? ' · ' + r.runs + ' code run' + (r.runs > 1 ? 's' : '') : '') + (r.cancelled ? ' · stopped' : '') + (r.truncated ? ' · cut off at output limit' : '');
    renderChecks(r.checks, col);
    el('p','muted', r.strategy.replaceAll("_"," ") + ' · ' + (r.inconclusive ? 'Inconclusive' : 'Individual checks only') + ' · See Evidence',col);
    offerRepair(col, text, r);
    if (!projectId) { journal.push({question:text,result:r,status:'complete'}); drawLedger(); offerContinuation(col,r); }
    if (stick) toBottom();
    if (r.state) gauges(r.state, r.model);
    $('usage').textContent = history.filter(t => t.role === 'user' && !t.content.startsWith('Results from running your code')).length + ' turns' + (r.checks && r.checks.length ? ' · ' + r.checks.length + ' claims checked' : '');
    status(labelOf(r.provider) + ' · ' + r.model, 'ok');
    const phases = ['decompose','attack','verify','conclude'].filter(ph => new RegExp('\\b' + ph, 'i').test(reply));
    const ran = r.runs || r.checks?.length;
    if ($('protocol').checked || phases.length >= 3)
      lightPipeline(phases.filter(ph => (ph !== 'verify' || ran) && (ph !== 'conclude' || !r.inconclusive)));
  } catch (e) {
    history.pop(); row.remove();
    if (!streamed) { $('thread').lastChild?.remove(); $('prompt').value = text; grow(); }
    else { history.push({role:'user', content:text}, {role:'assistant', content:streamed}); addMessage('assistant', proseOf(streamed) || streamed, 'partial'); }
    if (cancelled) status('Stopped.', ''); else { addMessage('error', clean(e.message)); status(clean(e.message), 'err'); }
  } finally {
    off();
    if (projectId) {
      try { await displayProject(projectId, true); } catch(e) { status(clean(e.message),'err'); }
    }
    chatId = null; setChatBusy(false); scanPipeline(false); $('prompt').focus(); }
}

$('send').onclick = send;
$('prompt').addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(); } });
function grow(){ const t = $('prompt'); t.style.height = 'auto'; t.style.height = Math.min(t.scrollHeight, 240) + 'px'; }
$('prompt').addEventListener('input', grow);
$('clear').onclick = () => { if (chatId) return;
  if (projectId) { displayProject('').catch(errorStatus); return; }
  journal = []; drawLedger(); history = []; $('thread').replaceChildren(); $('usage').textContent=''; lightPipeline([]); $('prompt').focus(); };
for (const chip of document.querySelectorAll('.chip')) chip.onclick = () => { $('prompt').value = chip.textContent; grow(); $('prompt').focus(); };

/* ── protocol rail ────────────────────── */
function scanPipeline(on) { for (const ph of document.querySelectorAll('.phase')) { ph.classList.toggle('scan', on); if (on) ph.classList.remove('on'); } }
function lightPipeline(names) {
  document.querySelectorAll('.phase').forEach((ph, i) => setTimeout(() => ph.classList.toggle('on', names.includes(ph.dataset.phase)), i * 140));
}
function gauges(state, model) {
  const box = $('gauges'); box.replaceChildren();
  if (model) el('div', 'muted mono', model, box).style.fontSize = '11px';
  for (const [name, value] of Object.entries(state)) {
    if (typeof value !== 'number') continue;
    const g = el('div', 'gauge', null, box);
    el('span', '', name.replace(/_/g, ' '), g); el('span', '', value.toFixed(2), g);
    const bar = el('div', 'bar', null, g); const fill = el('span', '', null, bar);
    requestAnimationFrame(() => fill.style.width = Math.max(0, Math.min(1, value)) * 100 + '%');
  }
}

/* ── experiment ───────────────────────── */
$('mode').onchange = () => { $('letters').hidden = $('mode').value !== 'letters'; $('research').hidden = !$('letters').hidden; };
$('cancel').onclick = () => { if (labId) { labCancelled = true; window.lab.cancel(labId); } };

function renderRun(x) {
  const r = x.result, card = el('div', 'result', null, $('results'));
  const head = el('header', '', null, card);
  el('span', 'verdict v-' + String(r.verdict).toLowerCase(), String(r.verdict).toUpperCase(), head);
  el('b', '', x.adaptive ? 'Adaptive' : 'Fixed', head);
  el('span', 'meta', x.provider + ' / ' + x.model + ' · ' + x.calls + ' calls · ' + x.seconds.toFixed(1) + 's', head);
  const inner = el('div', 'inner', null, card);
  el('div', 'muted', r.reason, inner);
  const metrics = el('div', 'metrics', null, inner);
  for (const [name, value] of Object.entries(x.state)) {
    if (typeof value !== 'number') continue;
    const g = el('div', 'gauge', null, metrics); el('span', '', name.replace(/_/g,' '), g); el('span', '', value.toFixed(2), g);
    const bar = el('div', 'bar', null, g); el('span', '', null, bar).style.width = Math.max(0, Math.min(1, value)) * 100 + '%';
  }
  for (const c of r.candidates) {
    const d = el('div', 'cand', null, inner);
    d.style.borderLeftColor = c.verdict === 'supported' ? 'var(--green)' : c.verdict === 'refuted' ? 'var(--red)' : 'var(--amber)';
    el('div', 'label', c.strategy + ' · ' + c.verdict, d); el('pre', '', c.claim, d);
    for (const ev of c.evidence) el('p', '', ev.source + ': ' + ev.detail, d);
  }
  const det = el('details', '', null, inner); el('summary', '', 'Observable trace and token usage', det);
  el('pre', '', JSON.stringify({trace:x.trace, events:x.events, usage:x.usage}, null, 2), det);
  saveRunButton(inner, r.task, x);
  gauges(x.state);
}

$('run').onclick = async () => {
  if (labId) return;
  labCancelled = false; setLabBusy(true); $('results').replaceChildren(); scanPipeline(true);
  try {
    const p = config(), r = config(true), condition = $('condition').value;
    if (!p.model) throw Error('Choose a proposer model in the top bar');
    if (r.name && !r.model) throw Error('Choose a reviewer model');
    const req = {action:'run', project:projectId, provider:p, ...routing(p), reviewer:r.name ? r : null, mode:$('mode').value, task:$('task').value,
      word:$('word').value, letter:$('letter').value, budget:Number($('budget').value), fresh:condition === 'compare'};
    for (const adaptive of condition === 'compare' ? [false, true] : [condition === 'adaptive']) {
      if (labCancelled) break;
      status('Running ' + (adaptive ? 'adaptive' : 'fixed') + ' condition…', 'busy');
      labId = await window.lab.newId();
      renderRun(await window.lab.request({...req, adaptive}, labId));
    }
    lightPipeline(['decompose','attack','verify','conclude']);
    if(projectId && projectId===req.project) { journal=(await projectOp('open')).items; drawLedger(); }
    status(labCancelled ? 'Cancelled.' : 'Experiment finished. Open research results are not proof.', labCancelled ? '' : 'ok');
  } catch (e) { status(labCancelled ? 'Cancelled.' : clean(e.message), labCancelled ? '' : 'err'); }
  finally { labId = null; setLabBusy(false); scanPipeline(false); }
};

/* ── projects and the evidence ledger ── */
const projectOp = (op, fields={}) => window.lab.request({action:'project', op, project:projectId, ...fields});
const errorStatus = e => status(clean(e.message),'err');
function saveRunButton(parent, question, run) {
  el('button','secondary','Save run · JSON + Markdown',parent).onclick = async () => {
    try {
      const {thinking, reports, ...result} = run;
      if (await window.lab.exportRun(question, result)) status('Saved both evidence reports.', 'ok');
    } catch(e) { errorStatus(e); }
  };
}
let switching = false;
function drawLedger() {
  const list = $('ledger'); list.replaceChildren();
  el('h3','', 'Evidence ledger',list);
  if (!journal.length) {
    const start = el('div','card',null,list);
    el('strong','','Is n² + n + 41 always prime?',start);
    el('div','muted','Try two independent methods on the integers from 0 to 100. This check runs offline.',start);
    el('button','secondary','Load example',start).onclick = () => {
      $('engine').value = 'property';
      $('engine').onchange();
      controls.scrollTop = 0;
      $('mathInput').focus();
    };
  }
  for (const item of journal.slice().reverse()) {
    const r = item.result, card = el('div','result',null,list);
    el('strong','',item.question,card);
    el('div','muted',[r.model,r.strategy?.replaceAll("_"," "),item.status].filter(Boolean).join(' · '),card);
    if (r.trace && r.verdict) {
      el('p','muted',r.verdict.toUpperCase()+' · '+r.reason,card);
      offerRepair(card,item.question,r);
      const detail = el('details','details',null,card);
      el('summary','','Run trace',detail);
      el('pre','',JSON.stringify(r.trace,null,2),detail);
      saveRunButton(card, item.question, r);
    }
    for (const row of r.ledger || []) {
      const entry = el('div','entry',null,card);
      const kind = {'independently verified':'good','formally proven':'good',refuted:'bad',executed:'ran'}[row.status] || '';
      el('small',kind,row.status.toUpperCase()+' · '+row.source,entry).title = row.id;
      if (!r.report || row.claim !== item.question) el('div','',row.claim,entry);
      el('p','',r.report?.counterexample ? row.detail.split('\n')[0] : row.detail,entry);
      const first = r.report?.counterexample;
      if (first) {
        const box = el('div','witness',null,entry);
        el('span','label','First counterexample',box);
        const values = 'value' in first ? 'value = '+first.value : 'left = '+first.left+'   ·   right = '+first.right;
        el('b','','n = '+first.n+'   ·   '+values,box);
      }
    }
    for (const run of (r.segments || []).filter(s => s.type === 'run')) card.append(runCard(run));
    if (r.report) {
      const {report, comparison} = r;
      const {check, evidence} = report;
      const matched = report.matches_expected ? 'Matched expectation' : 'Expected ' + check.expected;
      el('div','outcome'+(report.matches_expected?'':' warn'),matched,card);
      if (comparison) {
        const changes = comparison.changed.length ? ' · Changed fields: ' + comparison.changed.join(', ') : '';
        el('div','outcome'+(comparison.reproduced?'':' warn'),
          (comparison.reproduced?'Replay matched':'Replay did not reproduce the saved result') + changes,card);
      }
      const detail = el('details','details',null,card);
      el('summary','','Inputs, controls and engine results',detail);
      el('pre','',JSON.stringify({check,evidence,proof:report.proof,versions:report.versions},null,2),detail);
      const actions = el('div','reportActions',null,card);
      for (const [title,action] of [
        ['Reuse', () => editCheck(check)],
        ['Replay', () => runCheck(report)],
        ['Save check', () => saveCheck(check)],
        ['Export report', () => saveCheck(report)]
      ]) el('button','secondary',title,actions).onclick = action;
    } else if (r.engine && Object.hasOwn(examples,r.engine)) {
      el('button','secondary','Reuse input',card).onclick = () => {
        $('engine').value = r.engine;
        $('engine').onchange();
        $('mathInput').value = item.question;
        $('mathInput').focus();
      };
    }
  }
}
function renderJournal(){
  $('thread').replaceChildren();
  for (const item of journal) {
    addMessage('user',item.question);
    const r = item.result;
    const row = addMessage('assistant','',[r.model,r.strategy?.replaceAll("_"," "),item.status].filter(Boolean).join(' · '));
    row.dataset.raw=r.text || '';
    const col=row.querySelector('.body').parentElement;
    col.querySelector('.body').remove();
    const seen=new Set();
    for (const s of r.segments?.length ? r.segments : [{type:'text',text:r.text || r.notice || ''}]) {
      if (s.type==='run') col.append(runCard(s));
      else if (s.type==='notice') el('p','notice',s.text,col);
      else if (proseOf(s.text)) renderBody(proseOf(s.text),el('div','body',null,col),seen);
    }
    renderChecks(r.checks,col);
    if (r.verdict) el('p','muted',r.verdict.toUpperCase()+' · '+r.reason,col);
    offerRepair(col,item.question,r);
    offerContinuation(col,r);
    if (item.status==='paused'){
      const b=el('button','secondary','Resume from checkpoint',col);
      b.onclick=()=>{ if(chatId)return; $('prompt').value=item.question;send(true); };
    }
  }
  $('usage').textContent=journal.length+' entries'; toBottom();
}
async function displayProject(id, afterRequest=false){
  if ((chatId && !afterRequest) || switching) { $('projects').value=projectId; return; }
  switching=true;
  try {
    const data = id ? await projectOp('open',{project:id}) : null;
    if (!projectId) { scratch=journal; scratchHistory=history; }
    projectId=id; journal=data?.items || scratch;
    history=id ? [] : scratchHistory;
    $('projects').value=id; store.set('project',id);
    $('fork').disabled=!id;
    $('deleteProject').hidden=$('projectActions').hidden=!id;
    $('clear').textContent=id?'Leave':'Clear';
    if(!afterRequest || journal.some(i=>i.status==='paused') || journal.length!==$('thread').querySelectorAll('.msg.user').length)
      renderJournal();
    drawLedger();
  } finally {switching=false;}
}
async function projectList(id){
  const projects=await projectOp('list');
  $('projects').replaceChildren(new Option('Unsaved chat',''),...projects.map(p=>new Option(p.name,p.id)));
  if(id && projects.some(p=>p.id===id)) await displayProject(id);
  else if(projectId) await displayProject('');
}
$('projects').onchange=()=>displayProject($('projects').value).catch(errorStatus);
for(const [button,op] of [['newProject','create'],['fork','fork']]) $(button).onclick=()=>{
  if (chatId || switching) return;
  const dialog=$('projectDialog');
  $('projectTitle').textContent=op==='create'?'New project':'Branch current project';
  $('projectName').value='';dialog.returnValue='';
  dialog.onclose=async()=>{
    if(dialog.returnValue!=='ok') return;
    try{const p=await projectOp(op,{name:$('projectName').value});await projectList(p.id);$('tabChat').click();}
    catch(e){errorStatus(e);}
  };
  dialog.showModal(); $('projectName').focus();
};
$('deleteProject').onclick=async()=>{
  if(!chatId && projectId && confirm('Delete this project and its saved runs on this device?')){
    try{await projectOp('delete');await projectList('');}catch(e){errorStatus(e);}
  }
};
for (const format of ['md','json']) $(format).onclick=async()=>{
  try {if(await window.lab.exportReport(projectId,format)) status('Report saved.','ok');}catch(e){errorStatus(e);}
};
const examples = {
  python:['91 is prime. 7 × 8 = 56.','Enter arithmetic or number theory claims.'],
  property:['prime(n*n + n + 41)','Test an integer comparison or prime(expression) using Python and SQLite. Both bounds are included.'],
  sympy:['[1,0,-1]','Integer coefficients, highest degree first.'],
  spectrum:['[[0,1],[1,0]]','Enter a real symmetric integer matrix. Results are numerical.'],
  networkx:['[[1,2],[2,3],[3,1]]','Enter a list of undirected edges.'],
  z3:['[3,7,1]','Solve ax + by = c for integer x and y. Enter [a,b,c].'],
  lean:['n * (n + 1) = n * n + n','Use a natural-number comparison. With n, Lean attempts a proof for every natural number. Requires a separate Lean 4 installation.']
};
let loadedReport = null;
function edited() {
  loadedReport = null;
  $('compute').textContent = 'Check locally';
  $('engineInfo').textContent = '';
}
const controls = document.querySelector('#evidenceView .controls');
controls.addEventListener('input', edited);
$('engine').onchange = () => {
  edited();
  const property = $('engine').value === 'property';
  controls.classList.toggle('property',property);
  $('propertyFields').hidden = !property;
  const ex = examples[$('engine').value];
  $('mathInput').value = ex[0];
  $('engineNote').textContent = ex[1];
  if (property) {
    $('lower').value = '0'; $('upper').value = '100';
    $('negativeControl').value = 'prime(n*n + n + 40)';
    $('expected').value = 'refuted';
    $('assumptions').value = '';
    $('requireLean').checked = false;
  }
};
$('engine').onchange();
function editCheck(doc) {
  $('engine').value = 'property';
  $('engine').onchange();
  const spec = doc.check || doc;
  $('mathInput').value = spec.claim;
  for (const name of ['lower','upper','expected','assumptions']) $(name).value = spec[name];
  $('negativeControl').value = spec.negative_control;
  $('requireLean').checked = spec.require_lean;
  if (doc.check) {
    loadedReport = doc;
    $('compute').textContent = 'Replay report';
  }
  controls.scrollTop = 0;
  $('mathInput').focus();
}
function info(message, warn=false) {
  $('engineInfo').textContent = message;
  $('engineInfo').classList.toggle('warn', warn);
}
$('loadCheck').onclick = async () => {
  try {
    const doc = await window.lab.importCheck();
    if (doc?.schema === 'appendix-b/campaign-run/v1') openRepair(doc);
    else if (doc) editCheck(doc);
  } catch(e) {info(clean(e.message),true);}
};
async function saveCheck(doc) {
  try {
    if (await window.lab.saveCheck(doc)) info(doc.check?'Evidence report saved.':'Check saved.');
  } catch(e) {info(clean(e.message),true);}
}
async function runCheck(replay) {
  if ($('compute').disabled) return;
  const id = projectId, engine = replay ? 'property' : $('engine').value;
  let input = $('mathInput').value;
  if (engine === 'property') input = JSON.stringify(replay || {
    schema:'appendix-b/check/v1', claim:input, lower:$('lower').valueAsNumber, upper:$('upper').valueAsNumber,
    negative_control:$('negativeControl').value, expected:$('expected').value,
    assumptions:$('assumptions').value, require_lean:$('requireLean').checked
  });
  $('compute').disabled = true;
  info('Checking locally…');
  try {
    const result = await window.lab.request({action:'check',engine,input,project:id});
    const question = result.report ? result.ledger[0].claim : input;
    if (id === projectId) {
      journal.push({question,result,status:'complete'});
      drawLedger(); $('ledger').scrollTop = 0;
    }
    info('Check complete · '+(id?'saved locally':'unsaved'));
  } catch(e) {info(clean(e.message),true);}
  finally {$('compute').disabled=false;}
}
$('compute').onclick = () => runCheck(loadedReport);
drawLedger();projectList(store.get('project')).catch(errorStatus);

/* ── boot ─────────────────────────────── */
async function startChat() {
  try {
    const settings = await window.lab.request({action:'campaign_settings'});
    if (settings.primary) {
      lastProvider = $('provider').value = settings.primary.name;
      fillModels('modelSelect','model',[],settings.primary.model);
    }
    $('cloudFallback').value = settings.cloud;
    $('useFallback').checked = !!settings.local;
    if (settings.local) $('fallbackModel').value = settings.local;
    $('deepSeconds').value = settings.seconds;
    updateFallback();
    await discover(false, true);
  } catch(e) { errorStatus(e); }
}
startChat();
$('prompt').focus();
