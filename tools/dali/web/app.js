'use strict';
/* DALI Tool - interfejs okna. Rozmawia z dali_server.py przez /api/* (token w meta). */
const TOKEN = document.querySelector('meta[name=token]').content;
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));

const TL = {0: 'Standard', 1: 'Awaryjne (DT1)', 4: 'Żarówki (DT4)', 5: 'Konwertery DC (DT5)', 6: 'LED (DT6)', 8: 'Kolor / CCT (DT8)'};
const TYPE_ORDER = [1, 0, 6, 8, 4, 5];
const GROUP_ORDER = ['Testy i tryby', 'Zapytania', 'Sterowanie', 'Konfiguracja', 'Adresowanie i specjalne'];
const TAGS = {tx: 'TX', rx: 'RX', noresp: '—', bus: 'BUS', bus24: 'B24', busrx: 'BUS◂', info: 'i', err: '!'};
const MINE = new Set(['tx', 'rx', 'noresp', 'info', 'err']);

const S = {cat: [], byId: {}, dt: 1, q: '', target: {type: 'S', n: 0}, last: 0, rows: [], paused: false,
  filt: {mine: true, bus: true, b24: false}, stick: true, lq: '', clearedBefore: 0, selId: null, lastDevs: []};

const store = {
  get(k, d) { try { const v = localStorage.getItem('dali.' + k); return v === null ? d : JSON.parse(v); } catch (e) { return d; } },
  set(k, v) { try { localStorage.setItem('dali.' + k, JSON.stringify(v)); } catch (e) { /* brak storage */ } },
};

async function api(path, body) {
  const opt = body === undefined ? {headers: {'X-Token': TOKEN}}
    : {method: 'POST', headers: {'X-Token': TOKEN, 'Content-Type': 'application/json'}, body: JSON.stringify(body)};
  const r = await fetch(path, opt);
  let j = {};
  try { j = await r.json(); } catch (e) { /* puste */ }
  return {status: r.status, ...j};
}

let toastT;
function toast(msg, err) {
  const t = $('#toast');
  t.textContent = msg; t.className = 'toast' + (err ? ' err' : ''); t.hidden = false;
  clearTimeout(toastT); toastT = setTimeout(() => { t.hidden = true; }, err ? 5000 : 2500);
}

/* ---------- pomocnicze ---------- */
const hex2 = n => n.toString(16).toUpperCase().padStart(2, '0');
const cmdHex = c => (c.kind === 'dapc' || c.kind === 'dt8cct') ? '—' : hex2(c.code);
const timeStr = ms => { const d = new Date(ms); return d.toTimeString().slice(0, 8) + '.' + String(d.getMilliseconds()).padStart(3, '0'); };
function levelPct(v) {
  if (v === null || v === undefined) return '';
  if (v === 0) return '0%';
  if (v === 255) return 'MASK';
  const p = 10 ** ((v - 1) / (253 / 3) - 1);
  return (p >= 10 ? p.toFixed(0) : p.toFixed(1)) + '%';
}

/* ---------- cel ---------- */
function targetLabel() {
  const t = S.target;
  return t.type === 'B' ? 'Broadcast' : t.type === 'G' ? `Grupa ${t.n}` : `Adres ${t.n}`;
}
function renderTarget() {
  const t = S.target;
  $$('#tgt-type button').forEach(b => b.classList.toggle('on', b.dataset.t === t.type));
  $('#tgt-num').style.display = t.type === 'B' ? 'none' : '';
  const inp = $('#tgt-n');
  inp.max = t.type === 'G' ? 15 : 63;
  if (document.activeElement !== inp) inp.value = t.n;
  const byte = t.type === 'B' ? 'FF / FE' : t.type === 'G' ? `${hex2(0x81 | (t.n << 1))} / ${hex2(0x80 | (t.n << 1))}` : `${hex2((t.n << 1) | 1)} / ${hex2(t.n << 1)}`;
  $('#tgt-info').textContent = `bajt adresu ${byte}`;
  $('#tgt-hint').textContent = t.type === 'B'
    ? 'Broadcast trafia we WSZYSTKIE urządzenia na magistrali — komendy zmieniające stan poproszą o potwierdzenie.'
    : t.type === 'G' ? 'Grupa DALI 0–15.' : 'Pojedyncze urządzenie (short address 0–63).';
  $('#em-target').textContent = targetLabel();
  $$('.dev').forEach(d => d.classList.toggle('sel', t.type === 'S' && +d.dataset.n === t.n));
  store.set('target', t);
}
function setTarget(type, n) {
  S.target = {type, n: Math.max(0, Math.min(type === 'G' ? 15 : 63, n | 0))};
  renderTarget();
}

/* ---------- typy i lista poleceń ---------- */
function renderTypes() {
  $('#types').innerHTML = TYPE_ORDER.map(d => `<button class="chip ${S.dt === d ? 'on' : ''}" data-dt="${d}">${esc(TL[d])}</button>`).join('');
}
function matches(c, toks) {
  const h = `${c.label} ${cmdHex(c)} 0x${cmdHex(c)} dt${c.dt} ${TL[c.dt] || ''} ${c.group}`.toLowerCase();
  return toks.every(t => h.includes(t));
}
function visible() {
  const toks = S.q.toLowerCase().split(/\s+/).filter(Boolean);
  if (toks.length) return S.cat.filter(c => matches(c, toks));
  return S.cat.filter(c => c.dt === S.dt || (S.dt !== 0 && c.dt === 0));
}
function renderList() {
  const items = visible();
  const searching = S.q.trim() !== '';
  const blocks = new Map();
  for (const c of items) {
    const blk = searching ? TL[c.dt] : (c.dt === S.dt ? TL[S.dt] : 'Standardowe (każdy typ)');
    const key = blk + '\u0000' + c.group;
    if (!blocks.has(key)) blocks.set(key, {blk, group: c.group, items: [], dt: c.dt});
    blocks.get(key).items.push(c);
  }
  const keys = [...blocks.values()].sort((a, b) =>
    (searching ? a.dt - b.dt : (a.dt === S.dt ? 0 : 1) - (b.dt === S.dt ? 0 : 1)) ||
    GROUP_ORDER.indexOf(a.group) - GROUP_ORDER.indexOf(b.group));
  let html = '';
  for (const b of keys) {
    html += `<div class="grp">${esc(b.blk)} · ${esc(b.group)}</div>`;
    for (const c of b.items) {
      const p = c.param ? `<input type="number" min="${c.param.min}" max="${c.param.max}" placeholder="${esc(c.param.name)}" title="${esc(c.param.name)} ${c.param.min}–${c.param.max}">` : '';
      html += `<div class="cmd" data-id="${c.id}"><span class="badge b-${esc(c.cat)}">${esc(c.cat)}</span>` +
        `<span class="name" title="${esc(c.label)}">${esc(c.label)}</span>${searching ? `<span class="dtb">${c.dt ? 'DT' + c.dt : 'std'}</span>` : ''}` +
        `<span class="code">${cmdHex(c)}</span>${p}<button class="btn sm go">Wyślij</button></div>`;
    }
  }
  $('#list').innerHTML = html || '<div class="empty">Brak poleceń pasujących do „' + esc(S.q) + '”.</div>';
  $('#cmd-count').textContent = items.length + ' poleceń';
  S.selId = items.length ? items[0].id : null;
  markSel();
  $('#em-panel').hidden = S.dt !== 1;
}
function markSel() {
  $$('.cmd').forEach(r => r.classList.toggle('sel', r.dataset.id === S.selId));
}
function selectRow(id, scroll) {
  S.selId = id; markSel();
  if (scroll) { const r = $(`.cmd[data-id="${id}"]`); if (r) r.scrollIntoView({block: 'nearest'}); }
}

/* ---------- wysyłanie ---------- */
function ask(r) {
  return new Promise(res => {
    const m = $('#modal'), tak = r.level === '!';
    $('#m-title').textContent = r.level === 'T' ? 'Test / zmiana trybu oprawy' : 'Komenda konfiguracyjna';
    $('#m-msg').textContent = r.message;
    $('#m-frames').textContent = 'Ramki: ' + r.frames.join('  →  ');
    $('#m-tak').hidden = !tak; $('#m-in').value = '';
    m.hidden = false;
    const done = v => { m.hidden = true; $('#m-ok').onclick = $('#m-cancel').onclick = null; document.onkeydown = null; res(v); };
    $('#m-ok').onclick = () => {
      if (tak && $('#m-in').value.trim().toLowerCase() !== 'tak') { $('#m-in').focus(); return; }
      done(tak ? 'tak' : 'ok');
    };
    $('#m-cancel').onclick = () => done(null);
    document.onkeydown = e => {
      if (e.key === 'Escape') done(null);
      if (e.key === 'Enter') $('#m-ok').click();
    };
    (tak ? $('#m-in') : $('#m-ok')).focus();
  });
}

async function sendCmd(id, confirm) {
  const c = S.byId[id];
  let value;
  if (c.param) {
    const inp = $(`.cmd[data-id="${id}"] input`);
    const raw = inp ? inp.value.trim() : '';
    if (raw === '' || isNaN(+raw)) { toast(`Podaj ${c.param.name} (${c.param.min}–${c.param.max})`, true); if (inp) inp.focus(); return; }
    value = Math.round(+raw);
  }
  const readback = S.target.type === 'S' ? [S.target.n]
    : S.lastDevs.filter(d => d.types.includes(1)).map(d => d.short);
  const r = await api('/api/send', {cmd: id, target: S.target, value, confirm, readback});
  if (r.status === 409 && r.needs_confirm) {
    const ok = await ask(r);
    if (ok) sendCmd(id, ok);
    return;
  }
  if (r.error) { toast(r.error, true); return; }
  if (r.readback) showReadback(c, r.readback);
  else if (c.dt === 1 && c.cat === 'T') showReadback(c, []);
}

async function sendRaw(raw, confirm) {
  const r = await api('/api/raw', {raw, confirm});
  if (r.status === 409 && r.needs_confirm) {
    const ok = await ask(r);
    if (ok) sendRaw(raw, ok);
    return;
  }
  if (r.error) toast(r.error, true);
}

/* ---------- skan ---------- */
function renderDevices(devs) {
  S.lastDevs = devs;
  if (!devs.length) { $('#devices').innerHTML = '<p class="muted small">Nie znaleziono urządzeń na adresach 0–63.</p>'; return; }
  $('#devices').innerHTML = devs.map(d => {
    const tn = d.type_names.length ? d.type_names.join(', ') : 'typ nieznany';
    return `<button class="dev" data-n="${d.short}" data-types="${d.types.join(',')}"><span class="n">${d.short}</span><span class="t">${esc(tn)}</span>` +
      `<span class="l">${esc(levelPct(d.level))}</span><span class="s">${esc(d.status.text)}</span></button>`;
  }).join('');
  renderTarget();
}
async function doScan() {
  const b = $('#scan');
  b.disabled = true; b.textContent = 'Skanuję…';
  $('#devices').innerHTML = '<p class="muted small">Odpytuję adresy 0–63…</p>';
  try {
    const r = await api('/api/scan', {});
    if (r.error) toast(r.error, true); else renderDevices(r.devices);
  } finally { b.disabled = false; b.textContent = 'Skanuj'; }
}

/* ---------- odpowiedzi ---------- */
const chipsHtml = (chips, title) => {
  if (!chips) return '';
  if (title === 'Usterki' && !chips.some(c => c.on)) return '<div class="chips"><span class="tag on ok alone">Brak usterek</span></div>';
  return '<div class="chips">' + chips.map(c => `<span class="tag ${c.on ? 'on' : ''} ${c.kind}">${esc(c.label)}</span>`).join('') + '</div>';
};
const bitsHtml = v => {
  let h = '<div class="bits">';
  for (let i = 7; i >= 0; i--) h += `<div class="bit ${v >> i & 1 ? 'on' : ''}"><em>${i}</em><b>${v >> i & 1}</b></div>`;
  return h + '</div>';
};
function showResp(ev) {
  $('#resp-time').textContent = timeStr(ev.t);
  if (ev.kind === 'noresp') {
    $('#resp-body').innerHTML = `<div class="rt"><b>${esc(ev.to)}</b></div><div class="resp-none">⚠ Brak odpowiedzi <span class="muted small">(urządzenie nie odpowiedziało w oknie 22 ms)</span></div>`;
    return;
  }
  const r = ev.resp;
  $('#resp-body').innerHTML = `<div class="rt"><b>${esc(ev.to)}</b></div>` +
    `<div class="rmain"><div class="hexbig">${r.hex}</div>${bitsHtml(r.value)}<div class="dec">DEC ${r.dec}<br>BIN ${r.bin}</div></div>` +
    (r.title ? `<div class="rtitle">${esc(r.title)}</div>` : '') +
    (r.chips ? chipsHtml(r.chips, r.title) : (r.text ? `<p class="rtext">${esc(r.text)}</p>` : ''));
}

function showReadback(c, devs) {
  $('#resp-time').textContent = new Date().toTimeString().slice(0, 8);
  let h = `<div class="rt"><b>Potwierdzenie: ${esc(c.label)} → ${esc(targetLabel())}</b></div>`;
  if (!devs.length) {
    h += '<p class="muted small">Nie wiem, z którego urządzenia odczytać stan. Wybierz pojedynczy adres lub najpierw użyj „Skanuj”, a narzędzie pokaże, czy komenda zadziałała.</p>';
  }
  for (const d of devs) {
    h += `<div class="emsec"><h4>Short ${d.short}</h4>`;
    if (!d.state) { h += '<span class="tag on warn alone">brak odpowiedzi na odczyt stanu</span></div>'; continue; }
    const inh = d.state.chips[0].on;
    if (c.label === 'INHIBIT') h += inh ? '<span class="tag on ok alone">✔ Inhibit aktywny (15 min) — komenda zadziałała</span>' : '<span class="tag on bad alone">✖ Bit Inhibit nie jest ustawiony</span>';
    else if (c.label === 'RE LIGHT RESET INHIBIT') h += !inh ? '<span class="tag on ok alone">✔ Inhibit wyłączony</span>' : '<span class="tag on bad alone">✖ Inhibit nadal aktywny</span>';
    h += `<div class="rtitle">Stan</div>${chipsHtml(d.state.chips, d.state.title)}`;
    if (d.mode) h += `<div class="rtitle">Tryb pracy</div>${chipsHtml(d.mode.chips, d.mode.title)}`;
    h += '</div>';
  }
  $('#resp-body').innerHTML = h;
}

function renderEm(short, res) {
  const g = k => res[k];
  const bat = g('battery');
  let h = '';
  if (!g('mode') && !g('state')) {
    h += '<p class="resp-none">⚠ Brak odpowiedzi na zapytania DT1 — to urządzenie może nie być oprawą awaryjną.</p>';
  }
  h += `<div class="emsec"><h4>Short ${short} · ${esc(g('type') ? g('type').text : 'typ nieznany')}</h4>`;
  if (bat) {
    const pct = bat.value === 255 ? null : bat.value / 254 * 100;
    h += `<div class="meter" title="Naładowanie akumulatora"><i style="width:${pct === null ? 0 : pct}%"></i></div><div class="muted small" style="margin-top:4px">Akumulator: ${esc(bat.text)}</div>`;
  }
  const kv = [['Znamionowy czas pracy', 'rated'], ['Ostatni duration test', 'test_result'], ['Lampa na akumulatorze', 'lamp_emergency_h'],
    ['Łączny czas lampy', 'lamp_total'], ['Poziom awaryjny', 'emergency_level'], ['Poziom bieżący', 'level']]
    .filter(([, k]) => g(k)).map(([l, k]) => `<div><span>${l}</span><b>${esc(g(k).text)}</b></div>`).join('');
  if (kv) h += `<div class="kv">${kv}</div>`;
  h += '</div>';
  for (const [title, k] of [['Tryb pracy', 'mode'], ['Stan', 'state'], ['Usterki', 'failure'], ['Cechy', 'features'], ['Status oprawy', 'status']]) {
    if (g(k)) h += `<div class="emsec"><h4>${title}</h4>${chipsHtml(g(k).chips, g(k).title)}</div>`;
  }
  $('#em-body').innerHTML = h;
  $('#em-card').hidden = false;
}
async function emRead() {
  if (S.target.type !== 'S') { toast('Wybierz pojedynczy adres (Adres 0–63), nie broadcast ani grupę', true); return; }
  const b = $('#em-read');
  b.disabled = true; b.textContent = 'Odczytuję…';
  try {
    const r = await api('/api/emergency', {short: S.target.n});
    if (r.error) toast(r.error, true); else renderEm(r.short, r.result);
  } finally { b.disabled = false; b.textContent = 'Odczytaj stan'; }
}

/* ---------- dziennik ---------- */
function passes(ev) {
  if (ev.id <= S.clearedBefore) return false;
  const f = S.filt;
  const ok = MINE.has(ev.kind) ? f.mine : ev.kind === 'bus24' ? f.b24 : f.bus;
  if (!ok) return false;
  if (S.lq) return (ev.hex + ' ' + ev.text + ' ' + (ev.to || '')).toLowerCase().includes(S.lq);
  return true;
}
function rowHtml(ev) {
  return `<div class="row k-${ev.kind}"><span class="tm">${timeStr(ev.t)}</span><span class="tg">${TAGS[ev.kind] || ''}</span>` +
    `<div class="bd"><span class="hx">${esc(ev.hex)}</span><span class="tx">${esc(ev.text)}</span>${ev.bin ? `<div class="bn">${esc(ev.bin)}</div>` : ''}</div></div>`;
}
function rerenderLog() {
  const log = $('#log');
  const rows = S.rows.filter(passes).slice(-700);
  log.innerHTML = rows.length ? rows.map(rowHtml).join('') : '<div class="none">Brak zdarzeń dla wybranych filtrów.</div>';
  log.scrollTop = log.scrollHeight;
}
function appendRows(evs) {
  const log = $('#log');
  const html = evs.filter(passes).map(rowHtml).join('');
  if (!html) return;
  if (log.querySelector('.none')) log.innerHTML = '';
  log.insertAdjacentHTML('beforeend', html);
  while (log.children.length > 900) log.removeChild(log.firstChild);
  if (S.stick) log.scrollTop = log.scrollHeight;
}
async function exportLog() {
  const lines = S.rows.filter(passes).map(e => [timeStr(e.t), e.kind, e.hex, e.bin, e.text].join('\t'));
  const d = new Date();
  const name = `dali-log-${d.toISOString().slice(0, 19).replace(/[:T]/g, '-')}.txt`;
  const r = await api('/api/save', {name, text: lines.join('\n') + '\n'});   // zapis po stronie serwera (okno aplikacji nie pokazuje pobierania)
  if (r.path) toast('Zapisano: ' + r.path); else toast(r.error || 'Nie udało się zapisać', true);
}
function importLog(txt, name) {
  const base = new Date(); base.setHours(0, 0, 0, 0);
  const evs = []; let id = 1e9;
  for (const line of txt.split(/\r?\n/)) {
    const p = line.split('\t'); if (p.length < 5) continue;
    const m = /^(\d+):(\d+):(\d+)(?:\.(\d+))?$/.exec(p[0].trim()); if (!m) continue;
    const t = base.getTime() + ((+m[1] * 60 + +m[2]) * 60 + +m[3]) * 1000 + (m[4] ? +m[4].padEnd(3, '0').slice(0, 3) : 0);
    evs.push({id: id++, t, kind: p[1], hex: p[2], bin: p[3], text: p.slice(4).join('\t')});
  }
  if (!evs.length) { toast('Nie rozpoznano danych w pliku.', true); return; }
  S.rows = evs; S.last = S.last || 0; rerenderLog();
  toast(`Wczytano ${evs.length} zdarzeń z pliku „${name}”.`);
}
function pickLog(f) { if (!f) return; const r = new FileReader(); r.onload = () => importLog(String(r.result), f.name); r.readAsText(f); }

function setConn(device, err, offline) {
  const p = $('#conn');
  $('#nodev').hidden = device !== 'brak interfejsu';
  if (device === 'brak interfejsu') { p.className = 'pill bad'; p.lastElementChild.textContent = 'Brak interfejsu Lunatone DALI USB'; return; }
  if (offline) { p.className = 'pill bad'; p.lastElementChild.textContent = offline; return; }
  if (err) { p.className = 'pill bad'; p.lastElementChild.textContent = 'Błąd interfejsu: ' + err; return; }
  p.className = 'pill ok';
  p.lastElementChild.textContent = device === 'SIMULATOR' ? 'Symulator' : 'Lunatone DALI USB · ' + String(device).replace('/dev/', '');
}

async function poll() {
  try {
    const r = await api('/api/events?since=' + S.last);
    if (r.status === 401) { setConn(null, null, 'Sesja wygasła — uruchom aplikację ponownie'); return; }
    S.last = r.last;
    setConn(r.device, r.error);
    const evs = r.events || [];
    for (const ev of evs) if ((ev.kind === 'rx' || ev.kind === 'noresp') && !ev.batch) showResp(ev);
    S.rows.push(...evs);
    if (S.rows.length > 5000) S.rows.splice(0, S.rows.length - 5000);
    if (!S.paused) appendRows(evs);
  } catch (e) {
    setConn(null, null, 'Brak połączenia z serwerem');
  }
  setTimeout(poll, 250);
}

/* ---------- zdarzenia UI ---------- */
function bind() {
  $('#types').addEventListener('click', e => {
    const b = e.target.closest('[data-dt]'); if (!b) return;
    S.dt = +b.dataset.dt; store.set('dt', S.dt); renderTypes(); renderList();
  });
  $('#q').addEventListener('input', e => { S.q = e.target.value; renderList(); });
  $('#q').addEventListener('keydown', e => {
    const ids = $$('.cmd').map(r => r.dataset.id);
    const i = ids.indexOf(S.selId);
    if (e.key === 'ArrowDown') { e.preventDefault(); if (i < ids.length - 1) selectRow(ids[i + 1], true); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); if (i > 0) selectRow(ids[i - 1], true); }
    else if (e.key === 'Enter' && S.selId) {
      e.preventDefault();
      const c = S.byId[S.selId];
      if (c.param) { const inp = $(`.cmd[data-id="${S.selId}"] input`); if (inp && inp.value === '') { inp.focus(); return; } }
      sendCmd(S.selId);
    } else if (e.key === 'Escape') { e.target.value = ''; S.q = ''; renderList(); }
  });
  $('#list').addEventListener('click', e => {
    const row = e.target.closest('.cmd'); if (!row) return;
    selectRow(row.dataset.id);
    if (e.target.closest('.go')) sendCmd(row.dataset.id);
  });
  $('#list').addEventListener('dblclick', e => {
    const row = e.target.closest('.cmd');
    if (row && !e.target.closest('input')) sendCmd(row.dataset.id);
  });
  $('#list').addEventListener('keydown', e => {
    if (e.key === 'Enter' && e.target.matches('.cmd input')) sendCmd(e.target.closest('.cmd').dataset.id);
  });
  $('#tgt-type').addEventListener('click', e => {
    const b = e.target.closest('[data-t]'); if (b) setTarget(b.dataset.t, S.target.n);
  });
  $('#tgt-n').addEventListener('input', e => setTarget(S.target.type, parseInt(e.target.value || '0', 10)));
  $('#devices').addEventListener('click', e => {
    const d = e.target.closest('.dev'); if (!d) return;
    setTarget('S', +d.dataset.n);
    const types = d.dataset.types ? d.dataset.types.split(',').map(Number) : [];
    const t = types.includes(1) ? 1 : types.find(x => TL[x] !== undefined);
    if (t !== undefined && t !== S.dt) { S.dt = t; store.set('dt', t); renderTypes(); renderList(); }
  });
  $('#scan').addEventListener('click', doScan);
  $('#em-read').addEventListener('click', emRead);
  $('#em-close').addEventListener('click', () => { $('#em-card').hidden = true; });
  $$('[data-em]').forEach(b => b.addEventListener('click', () => {
    const c = S.cat.find(x => x.dt === 1 && x.label === b.dataset.em);
    if (c) sendCmd(c.id);
  }));
  $('#raw-form').addEventListener('submit', e => {
    e.preventDefault();
    const v = $('#raw').value.trim();
    if (v) sendRaw(v);
  });
  $$('.tools [data-f]').forEach(b => b.addEventListener('click', () => {
    S.filt[b.dataset.f] = !S.filt[b.dataset.f];
    b.classList.toggle('on', S.filt[b.dataset.f]);
    store.set('filt', S.filt); rerenderLog();
  }));
  $('#lq').addEventListener('input', e => { S.lq = e.target.value.toLowerCase(); rerenderLog(); });
  $('#pause').addEventListener('click', e => {
    S.paused = !S.paused;
    e.target.textContent = S.paused ? 'Wznów' : 'Pauza';
    if (!S.paused) rerenderLog();
  });
  $('#clear').addEventListener('click', () => { S.clearedBefore = S.last; rerenderLog(); });
  $('#export').addEventListener('click', exportLog);
  $('#import').addEventListener('click', () => $('#impfile').click());
  $('#impfile').addEventListener('change', e => { pickLog(e.target.files[0]); e.target.value = ''; });
  addEventListener('dragover', e => e.preventDefault());
  addEventListener('drop', e => { e.preventDefault(); pickLog(e.dataTransfer.files[0]); });
  const log = $('#log');
  log.addEventListener('scroll', () => { S.stick = log.scrollHeight - log.scrollTop - log.clientHeight < 40; });
  new ResizeObserver(() => { if (S.stick) log.scrollTop = log.scrollHeight; }).observe(log);
  document.addEventListener('keydown', e => {
    if (e.key === '/' && !/^(INPUT|TEXTAREA)$/.test(document.activeElement.tagName)) { e.preventDefault(); $('#q').focus(); $('#q').select(); }
  });
}

async function init() {
  S.dt = store.get('dt', 1);
  S.filt = Object.assign(S.filt, store.get('filt', {}));
  const t = store.get('target', null);
  if (t && ['S', 'G', 'B'].includes(t.type)) S.target = t;
  $$('.tools [data-f]').forEach(b => b.classList.toggle('on', S.filt[b.dataset.f]));
  const r = await api('/api/catalog');
  S.cat = r.commands || [];
  S.byId = Object.fromEntries(S.cat.map(c => [c.id, c]));
  bind(); renderTypes(); renderTarget(); renderList(); rerenderLog();
  poll();
}
init();
/* przycisk aktualizacji w naglowku narzedzia (widoczny tylko w pelnej paczce z hubem) */
(function(){
  const top=document.querySelector('header.top'); const TKN=(typeof TK!=='undefined')?TK:(typeof TOKEN!=='undefined'?TOKEN:null); if(!top||!TKN) return;
  const call=async p=>{const r=await fetch(p,{method:'POST',headers:{'X-Token':TKN,'Content-Type':'application/json'},body:'{}'});const j=await r.json().catch(()=>({}));if(!r.ok)throw new Error(j.error||r.status);return j;};
  const b=document.createElement('button'); b.className='btn'; b.textContent='⟳ Aktualizuj'; b.hidden=true; b.style.cssText='font-size:12px;padding:5px 12px';
  const v=document.createElement('span'); v.style.cssText='font:11px monospace;color:var(--muted)';
  const pill=top.querySelector('.pill'); const wrap=document.createElement('div'); wrap.style.cssText='display:flex;gap:10px;align-items:center';
  if(pill){ pill.replaceWith(wrap); wrap.append(b,v,pill); } else { top.append(wrap); wrap.append(b,v); }
  let has=false;
  async function check(manual){
    try{ const c=await call('/api/update/check'); if(c.unsupported||c.error&&!manual) return; b.hidden=false;
      if(c.error){ v.textContent=c.error; return; }
      v.textContent='wersja '+c.current; has=c.available;
      b.style.borderColor=has?'var(--orange)':''; b.style.color=has?'var(--orange)':''; b.textContent=has?'⟳ Nowa wersja – aktualizuj':'⟳ Aktualizuj';
      if(manual&&!has) v.textContent='wersja '+c.current+' – najnowsza';
    }catch(e){ if(manual) v.textContent=e.message; } }
  b.onclick=async()=>{ if(!has){ await check(true); if(!has) return; }
    b.disabled=true; b.textContent='Pobieram…';
    try{ const r=await call('/api/update/apply'); b.textContent='Zaktualizowano – zamknij i otwórz to narzędzie ponownie'; v.textContent='wersja '+(r.version||''); }
    catch(e){ b.disabled=false; b.textContent='⟳ Aktualizuj'; v.textContent='Błąd: '+e.message; } };
  check(false);
})();
