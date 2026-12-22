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
    m.innerHTML = '<div><div class="card-h"><h2></h2><button class="btn sm" data-x>Anuluj</button></div><div class="row"><input type="text" data-pi placeholder="Wklej ścieżkę i naciśnij Enter" style="flex:1" spellcheck="false" autocomplete="off"><button class="btn sm" data-go>Przejdź</button></div><div class="small" data-pe style="color:var(--red);min-height:16px"></div><div class="ents" data-e></div><div class="row" data-b></div></div>';
    m.querySelector('h2').textContent = opts.title; document.body.appendChild(m);
    const done = v => { m.remove(); res(v); };
    m.querySelector('[data-x]').onclick = () => done(null);
    async function go(p){
      let j; try { j = await api('/api/ls?path=' + encodeURIComponent(p || '') + (opts.exts ? '&exts=' + opts.exts.join(',') : '') + (opts.dirs ? '&dirs=1' : '')); } catch(e){ return; }
      if(j.missing){ m.querySelector('[data-pe]').textContent = 'Nie ma takiej ścieżki: ' + p; return; }
      if(j.file){ if(!opts.dirs && (!opts.exts || opts.exts.some(x => j.file.toLowerCase().endsWith(x)))) return done(j.path + '/' + j.file); m.querySelector('[data-pe]').textContent = opts.dirs ? 'To plik – wybrano jego folder.' : 'Ten plik ma niewłaściwe rozszerzenie.'; }
      else m.querySelector('[data-pe]').textContent = '';
      m.querySelector('[data-pi]').value = j.path;
      const box = m.querySelector('[data-e]'); box.innerHTML = '';
      const add = (label, size, fn) => { const d = document.createElement('div'); d.innerHTML = '<span></span><small></small>'; d.firstChild.textContent = label; d.lastChild.textContent = size || ''; d.onclick = fn; box.appendChild(d); };
      if(j.parent) add('⬆ ..', '', () => go(j.parent));
      j.entries.forEach(e => e.dir ? add('📁 ' + e.name, '', () => go(j.path + '/' + e.name)) : add(e.name, fmtSize(e.size), () => done(j.path + '/' + e.name)));
      const b = m.querySelector('[data-b]'); b.innerHTML = '';
      if(opts.dirs){ const u = document.createElement('button'); u.className = 'btn p'; u.textContent = 'Wybierz ten folder'; u.onclick = () => done(j.path); b.appendChild(u); }
    }
    const pi = m.querySelector('[data-pi]'), jump = () => { const v = pi.value.trim(); if(v) go(v); };
    m.querySelector('[data-go]').onclick = jump; pi.onkeydown = e => { if(e.key === 'Enter') jump(); };
    go(opts.start); pi.focus(); pi.select();
  });
}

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
(function(){ const s=document.createElement('script'); s.src='/appmenu.js'; document.head.appendChild(s); })(); // strzalka powrotu + ustawienia
