/* Wspolny pasek aplikacji KraWWR Tools: strzalka powrotu do Tools + ustawienia (jezyk, motyw, wersje).
   Ladowany przez shared.js, DALI i Battery; rozmawia z /api/ui oraz /api/app/* (tools/appapi.py). */
(function(){
const HUB=!!window.APPMENU_HUB; const top=document.querySelector('header.top'); if(!top||top.querySelector('.backhub')) return;
const tk=()=>document.documentElement.dataset.token||(document.querySelector('meta[name=token]')||{}).content||(typeof TK!=='undefined'?TK:'');
const call=async(path,body)=>{ const r=await fetch(path,{method:body===undefined?'GET':'POST',headers:{'X-Token':tk(),'Content-Type':'application/json'},body:body===undefined?undefined:JSON.stringify(body)});
  const j=await r.json().catch(()=>({})); if(!r.ok) throw new Error(j.error||('HTTP '+r.status)); return j; };
const T={pl:{back:'Wróć do Tools',set:'Ustawienia',lang:'Język',theme:'Motyw',accent:'Kolor akcentu',a_orange:'Pomarańczowy',a_blue:'Błękitny',a_green:'Jasnozielony',a_yellow:'Żółty',a_white:'Biały',acc_tbl:'Tabela kolorów',acc_own:'Własny kolor',dark:'Ciemny',light:'Jasny',ver:'Wersja',loading:'Sprawdzam wersje…',
  conf0:'nikt jeszcze nie potwierdził',confN:n=>'potwierdzona przez '+n+(n===1?' osobę':n<5?' osoby':' osób'),ok:'✓ Sprawdzone – działa',okd:'Dziękuję, zapisano',
  roll:'Wróć do starszej wersji',none:'Brak starszych wersji potwierdzonych przez użytkowników.',restore:'Przywróć',dev:'Kopia deweloperska – wersje i powrót niedostępne.',
  tok:'Token GitHub (do potwierdzania)',tokh:'Potrzebny tylko do przycisku „Sprawdzone”. Wygeneruj w GitHub → Settings → Developer settings → Fine-grained tokens, repozytorium KraWWR/Tools, uprawnienie Issues: Read and write.',
  save:'Zapisz',tokok:'Token zapisany',tokno:'brak tokenu',rst:'Przywróć wersję ',rstq:'Przywrócić wersję ',rstd:'Przywrócono wersję ',rstn:'. Zamknij tę aplikację i uruchom ją ponownie z menu Tools.',
  lc:'Zmiana języka odświeży okno. Kontynuować?',hist:'Historia zmian',histsub:'Każde wydanie KraWWR Tools: wersja, data i godzina, co się zmieniło. Od najnowszych.',search:'Szukaj w historii…',cnt:(n,m)=>n+' z '+m+' wydań',close:'Zamknij',all:'Wszystkie',err:'Błąd: ',cur:'(bieżąca)',changed:'Okno zostanie odświeżone.'},
 en:{back:'Back to Tools',set:'Settings',lang:'Language',theme:'Theme',accent:'Accent colour',a_orange:'Orange',a_blue:'Sky blue',a_green:'Light green',a_yellow:'Yellow',a_white:'White',acc_tbl:'Colour table',acc_own:'Custom colour',dark:'Dark',light:'Light',ver:'Version',loading:'Checking versions…',
  conf0:'nobody has confirmed it yet',confN:n=>'confirmed by '+n+(n===1?' person':' people'),ok:'✓ Verified – works',okd:'Thanks, saved',
  roll:'Go back to an older version',none:'No older versions confirmed by users.',restore:'Restore',dev:'Developer copy – versions and rollback unavailable.',
  tok:'GitHub token (for confirming)',tokh:'Only needed for the “Verified” button. Create it in GitHub → Settings → Developer settings → Fine-grained tokens, repository KraWWR/Tools, permission Issues: Read and write.',
  save:'Save',tokok:'Token saved',tokno:'no token',rst:'Restore version ',rstq:'Restore version ',rstd:'Restored version ',rstn:'. Close this app and start it again from the Tools menu.',
  lc:'Changing the language will refresh the window. Continue?',hist:'Change history',histsub:'Every KraWWR Tools release: version, date and time, what changed. Newest first.',search:'Search the history…',cnt:(n,m)=>n+' of '+m+' releases',close:'Close',all:'All',err:'Error: ',cur:'(current)',changed:'The window will refresh.'}};
let UI={lang:'pl',theme:'dark',accent:'orange'}; const ACC=['orange','blue','green','yellow','white']; const L=k=>(T[UI.lang]||T.pl)[k];
const st=document.createElement('style');
st.textContent='.ahub-b{flex:0 0 auto;width:34px;height:34px;border-radius:8px;border:1px solid var(--line,#333);background:var(--panel2,#262a38);color:var(--text,#fbfbfc);font-size:17px;line-height:1;cursor:pointer;padding:0}.ahub-b:hover{border-color:var(--orange,#fa9549)}'+
'.ahub-pop{position:fixed;top:56px;right:14px;z-index:9999;width:340px;max-height:calc(100vh - 72px);overflow:auto;background:var(--panel,#1e212c);color:var(--text,#fbfbfc);border:1px solid var(--line2,var(--line,#444));border-radius:12px;box-shadow:0 12px 36px rgba(0,0,0,.45);padding:14px;font:13px/1.4 system-ui,sans-serif}'+
'.ahub-pop h4{margin:12px 0 6px;font-size:11px;letter-spacing:.07em;text-transform:uppercase;color:var(--muted,#9aa0b4)}.ahub-pop h4:first-child{margin-top:0}'+
'.ahub-pop .sg{display:flex;gap:6px}.ahub-pop button.o{flex:1;padding:6px 8px;border-radius:7px;border:1px solid var(--line,#444);background:var(--panel2,#262a38);color:inherit;cursor:pointer}.ahub-pop button.o.on{background:var(--orange,#fa9549);border-color:var(--orange,#fa9549);color:var(--on-accent,#1b1206);font-weight:600}.ahub-pop .sw{display:flex;gap:10px;flex-wrap:wrap}.ahub-pop .sw i{width:28px;height:28px;border-radius:50%;cursor:pointer;border:2px solid transparent;box-shadow:0 0 0 1px var(--line2,#444);padding:0}.ahub-pop .sw i.on{border-color:var(--panel,#1e212c);box-shadow:0 0 0 2px var(--text,#fff)}.ahub-pop .pal{display:grid;grid-template-columns:repeat(14,1fr);gap:2px;margin-top:8px}.ahub-pop .pal i{aspect-ratio:1;border-radius:3px;cursor:pointer;outline:1px solid var(--line2,#444);outline-offset:-1px}.ahub-pop .pal i:hover{transform:scale(1.35);z-index:1;position:relative}.ahub-pop .pal i.on{outline:2px solid var(--text,#fff);outline-offset:1px;position:relative;z-index:1}.ahub-pop button.o:disabled{opacity:.5;cursor:default}'+
'.ahub-pop .rw{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:6px 0;border-top:1px solid var(--line,#333)}.ahub-pop small,.ahub-pop .m{color:var(--muted,#9aa0b4);font-size:12px}'+
'.ahub-pop input{width:100%;box-sizing:border-box;padding:6px 8px;border-radius:7px;border:1px solid var(--line,#444);background:var(--panel2,#262a38);color:inherit;margin:4px 0}.ahub-pop .er{color:var(--red,#ff7b72);font-size:12px}.ahub-pop .go{color:var(--green,#4cc38a);font-size:12px}';
st.textContent+='.ahub-cl{position:fixed;inset:0;z-index:10000;background:rgba(0,0,0,.55);display:flex;align-items:flex-start;justify-content:center;padding:4vh 16px}.ahub-cl>div{background:var(--panel,#1e212c);color:var(--text,#fbfbfc);border:1px solid var(--line2,#444);border-radius:14px;width:min(820px,100%);max-height:92vh;display:flex;flex-direction:column;font:13px/1.45 system-ui,sans-serif}'+
'.ahub-cl header{display:flex;align-items:center;gap:10px;padding:14px 18px;border-bottom:1px solid var(--line,#333)}.ahub-cl header b{font-size:16px}.ahub-cl .fl{display:flex;gap:8px;flex-wrap:wrap;align-items:center;padding:10px 18px;border-bottom:1px solid var(--line,#333)}'+
'.ahub-cl .fl input{border:1px solid var(--line,#444);border-radius:6px;padding:5px 9px;background:var(--panel2,#262a38);color:inherit;min-width:200px;font:inherit}.ahub-cl .chip{border:1px solid var(--line,#444);border-radius:12px;padding:2px 10px;background:var(--panel2,#262a38);color:var(--muted,#9aa0b4);cursor:pointer;font:inherit;font-size:12px}.ahub-cl .chip.on{background:var(--orange,#fa9549);border-color:var(--orange,#fa9549);color:var(--on-accent,#1b1206);font-weight:600}'+
'.ahub-cl .lst{overflow:auto;padding:0 18px}.ahub-cl .en{padding:12px 0;border-bottom:1px solid var(--line,#333)}.ahub-cl .en:last-child{border:0}.ahub-cl .en[hidden]{display:none}.ahub-cl .hd{display:flex;align-items:center;gap:8px;flex-wrap:wrap}'+
'.ahub-cl .vb{font-size:12px;font-weight:700;padding:1px 8px;border-radius:10px;background:color-mix(in srgb,var(--orange,#fa9549) 18%,transparent);color:var(--orange,#fa9549)}.ahub-cl .tg{font-size:12px;font-weight:600;padding:1px 8px;border-radius:10px;border:1px solid var(--line,#444);color:var(--muted,#9aa0b4)}.ahub-cl .tt{font-weight:600;margin-top:4px}.ahub-cl ul{margin:6px 0 0 18px;color:var(--muted,#9aa0b4);font-size:13px}.ahub-cl .m{color:var(--muted,#9aa0b4);font-size:12px}';
document.head.appendChild(st);
const back=document.createElement('button'); back.className='ahub-b backhub'; back.type='button'; back.innerHTML='&#8592;';
back.onclick=async()=>{ try{ await call('/api/back',{}); }catch(e){} setTimeout(()=>window.close(),150); };
const gear=document.createElement('button'); gear.className='ahub-b gearhub'; gear.type='button'; gear.innerHTML='&#9881;'; gear.style.marginLeft='8px';
const brand=top.querySelector('.brand');
if(!HUB){ if(brand){ brand.style.display='flex'; brand.style.alignItems='center'; brand.style.gap='10px'; brand.insertBefore(back,brand.firstChild); } else top.insertBefore(back,top.firstChild);
top.appendChild(gear); }
const pop=document.createElement('div'); pop.className='ahub-pop'; pop.hidden=true; document.body.appendChild(pop);
const tr=()=>{ back.title=back.ariaLabel=L('back'); gear.title=gear.ariaLabel=L('set'); }; 
let V=null,msg={t:'',c:''},CL=null,CLV='';
call('/api/app/changelog').then(j=>{ CL=j.entries; CLV=CL[0]?CL[0].version:''; }).catch(()=>{});
async function openHist(){
  if(!CL){ try{ CL=(await call('/api/app/changelog')).entries; CLV=CL[0]?CL[0].version:''; }catch(e){ alert(L('err')+e.message); return; } }
  const l=UI.lang==='en'?'en':'pl', areas=[...new Set(CL.flatMap(e=>e.areas))]; let q='',a='';
  const ov=document.createElement('div'); ov.className='ahub-cl';
  ov.innerHTML=`<div><header><span>📜</span><b>${L('hist')}</b><span class="vb">v${E(CLV)}</span><span style="flex:1"></span><button class="o" style="flex:0 0 auto;padding:4px 12px;border-radius:7px;border:1px solid var(--line,#444);background:var(--panel2,#262a38);color:inherit;cursor:pointer" id="cl-x">✕ ${L('close')}</button></header>`+
   `<div class="m" style="padding:8px 18px 0">${L('histsub')}</div><div class="fl"><input type="search" id="cl-q" placeholder="${E(L('search'))}">${areas.map(x=>`<button class="chip" data-a="${E(x)}">${E(x)}</button>`).join('')}<span class="m" id="cl-n" style="margin-left:auto"></span></div>`+
   `<div class="lst">${CL.map(e=>`<div class="en" data-a="${E(e.areas.join('|'))}"><div class="hd"><span class="vb">v${E(e.version)}</span><b>${E(e.date)}</b><span class="m">${E(e.time||'')}</span>${e.areas.map(x=>`<span class="tg">${E(x)}</span>`).join('')}</div><div class="tt">${E(e.title[l]||e.title.en)}</div><ul>${e.changes.map(c=>`<li>${E(c[l]||c.en)}</li>`).join('')}</ul></div>`).join('')}</div></div>`;
  document.body.appendChild(ov);
  const apply=()=>{ let n=0; ov.querySelectorAll('.en').forEach(x=>{ const ok=(!a||x.dataset.a.split('|').includes(a))&&(!q||x.textContent.toLowerCase().includes(q)); x.hidden=!ok; if(ok) n++; });
    ov.querySelector('#cl-n').textContent=L('cnt')(n,CL.length); ov.querySelectorAll('.chip').forEach(c=>c.classList.toggle('on',c.dataset.a===a)); };
  const close=()=>{ ov.remove(); document.removeEventListener('keydown',kd); }; const kd=e=>{ if(e.key==='Escape') close(); };
  document.addEventListener('keydown',kd); ov.onclick=e=>{ if(e.target===ov) close(); }; ov.querySelector('#cl-x').onclick=close;
  ov.querySelector('#cl-q').oninput=e=>{ q=e.target.value.toLowerCase(); apply(); }; ov.querySelectorAll('.chip').forEach(c=>c.onclick=()=>{ a=a===c.dataset.a?'':c.dataset.a; apply(); }); apply();
}
const PAL=(()=>{const h2x=(h,s,l)=>{s/=100;l/=100;const k=n=>(n+h/30)%12,a=s*Math.min(l,1-l),f=n=>l-a*Math.max(-1,Math.min(k(n)-3,Math.min(9-k(n),1)));return '#'+[f(0),f(8),f(4)].map(v=>Math.round(v*255).toString(16).padStart(2,'0')).join('');};
  const o=[];[28,42,56,70,84].forEach(l=>[0,20,38,52,70,100,140,170,190,210,240,270,300,330].forEach(h=>o.push(h2x(h,l>80?85:78,l))));
  for(let i=0;i<14;i++)o.push(h2x(0,0,12+i*6));return o;})();
const SW={orange:'#fa9549',blue:'#67d4e8',green:'#a6d87a',yellow:'#f2d479',white:'#f1f3f8'};
const E=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
function render(){
  tr();
  let h=HUB?'<h4>'+L('ver')+'</h4>':`<h4>${L('lang')}</h4><div class="sg"><button class="o ${UI.lang==='pl'?'on':''}" data-l="pl">Polski</button><button class="o ${UI.lang==='en'?'on':''}" data-l="en">English</button></div>`+
   `<h4>${L('theme')}</h4><div class="sg"><button class="o ${UI.theme==='dark'?'on':''}" data-t="dark">${L('dark')}</button><button class="o ${UI.theme==='light'?'on':''}" data-t="light">${L('light')}</button></div><h4>${L('accent')}</h4><div class="sw">${ACC.map(a=>`<i data-a="${a}" title="${L('a_'+a)}" class="${UI.accent===a?'on':''}" style="background:${SW[a]}"></i>`).join('')}</div><div class="pal" title="${L('acc_tbl')}">${PAL.map(c=>`<i data-c="${c}" title="${c}" class="${UI.accent===c?'on':''}" style="background:${c}"></i>`).join('')}</div><div class="rw" style="border:0;padding:6px 0 0"><span>${L('acc_own')}</span><input type="color" id="ahub-col" value="${/^#/.test(UI.accent)?UI.accent:SW[UI.accent]||'#fa9549'}" style="width:48px;height:28px;padding:0;margin:0;cursor:pointer"></div><h4>${L('ver')}</h4>`;
  h+=`<button class="o" id="ahub-hist" style="width:100%;margin:2px 0 6px;text-align:left">📜 ${L('hist')}${CLV?' <span class="m">v'+E(CLV)+'</span>':''}</button>`;
  if(!V) h+=`<div class="m">${L('loading')}</div>`;
  else{
    const dev=!/^[0-9a-f]{6,64}$/.test(V.current);
    h+=`<div><b>${E(V.current)}</b> <span class="m">${dev?'':'– '+(V.current_confirmed?L('confN')(V.current_confirmed):L('conf0'))}</span></div>`;
    if(dev) h+=`<div class="m">${L('dev')}</div>`;
    else{
      h+=`<div style="margin:6px 0"><button class="o" id="ahub-ok" style="width:100%" ${V.token?'':'disabled'}>${L('ok')}</button></div>`;
      h+=`<h4>${L('roll')}</h4>`;
      const rb=(V.rollback||[]).map(v=>V.releases.find(r=>r.version===v)).filter(Boolean);
      h+=rb.length?rb.map(r=>`<div class="rw"><div><b>${E(r.version)}</b><br><small>${E(r.built||'')} · ${L('confN')(r.confirmed)}</small></div><button class="o" style="flex:0 0 auto" data-r="${E(r.version)}" ${V.supported?'':'disabled'}>${L('restore')}</button></div>`).join(''):`<div class="m">${L('none')}</div>`;
      h+=`<h4>${L('tok')}</h4><input id="ahub-tok" type="password" autocomplete="off" placeholder="github_pat_…"><div style="display:flex;gap:6px;align-items:center"><button class="o" id="ahub-sv" style="flex:0 0 auto">${L('save')}</button><span class="m">${V.token?L('tokok'):L('tokno')}</span></div><div class="m" style="margin-top:4px">${L('tokh')}</div>`;
    }
    (V.errors||[]).forEach(e=>h+=`<div class="er">${E(e)}</div>`);
  }
  if(msg.t) h+=`<div class="${msg.c}" style="margin-top:8px">${E(msg.t)}</div>`;
  pop.innerHTML=h;
  pop.querySelectorAll('[data-l]').forEach(b=>b.onclick=async()=>{ if(b.dataset.l===UI.lang) return; if(!confirm(T[b.dataset.l].lc)) return; await call('/api/ui',{lang:b.dataset.l,theme:UI.theme,accent:UI.accent}).catch(()=>{}); location.reload(); });
  pop.querySelectorAll('[data-t]').forEach(b=>b.onclick=async()=>{ UI.theme=b.dataset.t; document.documentElement.dataset.theme=UI.theme; window.UI_THEME=UI.theme; window.dispatchEvent(new Event('uitheme')); await call('/api/ui',{lang:UI.lang,theme:UI.theme,accent:UI.accent}).catch(()=>{}); render(); });
  pop.querySelector('#ahub-hist').onclick=()=>{ pop.hidden=true; openHist(); };
  const setAcc=async v=>{ UI.accent=v; window.krwApplyAccent(v); window.dispatchEvent(new Event('uitheme')); await call('/api/ui',{lang:UI.lang,theme:UI.theme,accent:v}).catch(()=>{}); render(); };
  pop.querySelectorAll('[data-a]').forEach(b=>b.onclick=()=>setAcc(b.dataset.a));
  pop.querySelectorAll('[data-c]').forEach(b=>b.onclick=()=>setAcc(b.dataset.c));
  const col=pop.querySelector('#ahub-col'); if(col) col.onchange=()=>setAcc(col.value);
  const ok=pop.querySelector('#ahub-ok'); if(ok) ok.onclick=async()=>{ ok.disabled=true; try{ const r=await call('/api/app/confirm',{}); msg={t:L('okd')+' ('+L('confN')(r.confirmed)+')',c:'go'}; V=await call('/api/app/versions?force=1'); }catch(e){ msg={t:L('err')+e.message,c:'er'}; } render(); };
  const sv=pop.querySelector('#ahub-sv'); if(sv) sv.onclick=async()=>{ try{ await call('/api/app/token',{token:pop.querySelector('#ahub-tok').value}); msg={t:L('tokok'),c:'go'}; V=await call('/api/app/versions?force=1'); }catch(e){ msg={t:L('err')+e.message,c:'er'}; } render(); };
  pop.querySelectorAll('[data-r]').forEach(b=>b.onclick=async()=>{ const v=b.dataset.r; if(!confirm(L('rstq')+v+'?')) return; b.disabled=true; b.textContent='…';
    try{ await call('/api/app/rollback',{version:v}); msg={t:L('rstd')+v+L('rstn'),c:'go'}; V=await call('/api/app/versions?force=1'); }catch(e){ msg={t:L('err')+e.message,c:'er'}; } render(); });
}
gear.onclick=async e=>{ e.stopPropagation(); pop.hidden=!pop.hidden; if(pop.hidden) return; msg={t:'',c:''}; render();
  try{ V=await call('/api/app/versions'); }catch(er){ V={current:'dev',errors:[er.message],releases:[],rollback:[]}; } render(); };
document.addEventListener('click',e=>{ if(!pop.hidden&&!e.target.closest('.ahub-pop')) pop.hidden=true; });
call('/api/ui',{}).then(u=>{ UI=u; tr(); }).catch(tr); tr();
window.AppMenu={history:openHist,toggle:()=>gear.onclick({stopPropagation(){}})};
})();
