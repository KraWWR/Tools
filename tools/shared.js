const TK = document.documentElement.dataset.token;
async function api(path, body){
  const r = await fetch(path, {method: body ? 'POST' : 'GET', headers: {'X-Token': TK, 'Content-Type': 'application/json'}, body: body ? JSON.stringify(body) : undefined});
  const j = await r.json().catch(() => ({}));
  if(!r.ok) throw new Error(j.error || r.status);
  return j;
}
const $ = s => document.querySelector(s);
const esc = s => String(s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const fmtSize = n => n > 1e9 ? (n/1e9).toFixed(2)+' GB' : n > 1e6 ? (n/1e6).toFixed(1)+' MB' : (n/1e3).toFixed(0)+' kB';
// Okno wyboru pliku/folderu po stronie serwera. opts: {title, exts:['.img'], dirs:true, start}
function pick(opts){
  return new Promise(res => {
    const m = document.createElement('div'); m.className = 'modal';
    m.innerHTML = '<div><div class="card-h"><h2></h2><button class="btn sm" data-x>Anuluj</button></div><div class="path" data-p></div><div class="ents" data-e></div><div class="row" data-b></div></div>';
    m.querySelector('h2').textContent = opts.title; document.body.appendChild(m);
    const done = v => { m.remove(); res(v); };
    m.querySelector('[data-x]').onclick = () => done(null);
    async function go(p){
      let j; try { j = await api('/api/ls?path=' + encodeURIComponent(p || '') + (opts.exts ? '&exts=' + opts.exts.join(',') : '') + (opts.dirs ? '&dirs=1' : '')); } catch(e){ return; }
      m.querySelector('[data-p]').textContent = j.path;
      const box = m.querySelector('[data-e]'); box.innerHTML = '';
      const add = (label, size, fn) => { const d = document.createElement('div'); d.innerHTML = '<span></span><small></small>'; d.firstChild.textContent = label; d.lastChild.textContent = size || ''; d.onclick = fn; box.appendChild(d); };
      if(j.parent) add('⬆ ..', '', () => go(j.parent));
      j.entries.forEach(e => e.dir ? add('📁 ' + e.name, '', () => go(j.path + '/' + e.name)) : add(e.name, fmtSize(e.size), () => done(j.path + '/' + e.name)));
      const b = m.querySelector('[data-b]'); b.innerHTML = '';
      if(opts.dirs){ const u = document.createElement('button'); u.className = 'btn p'; u.textContent = 'Wybierz ten folder'; u.onclick = () => done(j.path); b.appendChild(u); }
    }
    go(opts.start);
  });
}
