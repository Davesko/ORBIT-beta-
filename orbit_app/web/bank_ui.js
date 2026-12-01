/* Bankfigyelő (owner, 30 Nov): the "Számlák" tab on the Autopilóta page and the warning card in the main chat.
   Paid invoices are crossed out, unpaid overdue ones are warned about, unsure pairings wait for the owner's yes.
   Keys are typed here and sent to the backend once; no response ever carries them back. */
(()=>{
const css=`.bank-steps{display:grid;gap:10px}.bank-step{display:grid;gap:6px;padding:10px 12px;border:1px solid var(--atelier-line,#303044);border-radius:9px}
.bank-step.done{opacity:.75}.bank-step h4{margin:0;font-size:14px}.bank-step p{margin:0}.bank-step ol{margin:0;padding-left:18px;display:grid;gap:3px;font-size:13px}
.bank-form{display:flex;gap:6px;flex-wrap:wrap;align-items:center}.bank-form input,.bank-form textarea{flex:1 1 220px;min-width:0;font:inherit;font-size:13px;padding:6px 8px;border-radius:7px;border:1px solid var(--atelier-line,#3a3a52);background:var(--theme-surface,#1d1d2b);color:inherit}
.bank-form textarea{min-height:64px;font-family:ui-monospace,monospace;font-size:11.5px}.bank-code{font-family:ui-monospace,monospace;font-size:12.5px;padding:2px 6px;border-radius:5px;background:var(--theme-surface,#262636);user-select:all;overflow-wrap:anywhere}
.bank-sum{display:flex;gap:10px;flex-wrap:wrap}.bank-sum div{flex:1 1 140px;padding:10px 12px;border-radius:9px;border:1px solid var(--atelier-line,#303044);display:grid;gap:2px}.bank-sum strong{font-size:18px}.bank-sum .warn strong{color:#f0a37a}
.bank-row{display:flex;gap:10px;align-items:center;justify-content:space-between;padding:7px 0;border-top:1px solid var(--atelier-line,#303044)}.bank-row:first-of-type{border-top:0}
.bank-row .t{display:grid;gap:2px;min-width:0}.bank-row small{color:var(--theme-muted,#8f8ba6);overflow-wrap:anywhere}.bank-row .acts{display:flex;gap:6px;flex:none;flex-wrap:wrap;justify-content:flex-end}.bank-row .acts button,.bank-row select{padding:4px 9px;font-size:12.5px}
.bank-amt{font-variant-numeric:tabular-nums;font-weight:600;white-space:nowrap}.bank-late{color:#f0a37a}.bank-paid .t strong,.bank-paid .bank-amt{text-decoration:line-through;opacity:.6}
.bank-tag{font-size:11px;padding:1px 7px;border-radius:5px;background:var(--theme-surface,#2a3350)}.bank-tag.late{background:#4a2a24;color:#f3c1a8}.bank-err{color:#f0a37a;margin:0}`;
const st=document.createElement('style');st.textContent=css;document.head.append(st);
const op=async(name,args)=>(await call('project_app',{op:name,args:args||{}})).result;
const huf=(v,c)=>(Math.round(v)+'').replace(/\B(?=(\d{3})+(?!\d))/g,' ')+(c&&c!=='HUF'?' '+c:' Ft');
const when=ts=>ts?new Date(ts*1000).toLocaleString('hu-HU',{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'}):'még nem';
const box=(title,note)=>{const s=el('section','ap-hub-box');const h=el('div','ap-hub-title');h.append(el('h3','',title));if(note)h.append(el('span','improve-when',note));s.append(h);return s;};
const link=(label,which)=>{const a=el('a','',label);a.href='#';a.onclick=e=>{e.preventDefault();act(()=>op('bank_open',{which}));};return a;};
const field=(ph,type='text')=>{const i=el('input');i.type=type;i.placeholder=ph;i.autocomplete='off';i.spellcheck=false;return i;};
let paneRefresh=null;

function setup(d,done){
 const s=d.setup,wrap=el('div','bank-steps');
 // 1. Enable Banking app
 const a=el('div','bank-step'+(s.bank_app&&s.bank_name?' done':''));a.append(el('h4','',(s.bank_name?'✓ ':'1. ')+'Enable Banking alkalmazás'+(s.bank_name?' · '+s.bank_name:'')));
 if(!s.bank_name||!s.connected){const ol=el('ol');
  const l1=el('li');l1.append('Regisztrálj (e-mail címmel, ingyenes): ',link('enablebanking.com/sign-in','enablebanking'));
  const l2=el('li');l2.append('A ',link('Control Panel → Applications','control_panel'),' oldalon: „Add a new application”, környezet: ',el('b','','Production'),', a privát kulcsot hagyd a böngészőben generálni.');
  const l3=el('li');l3.append('Redirect URL-nek ezt add meg: ',el('span','bank-code',s.local_redirect));
  const l4=el('li');l4.append('Regisztráció után a ',el('b','','.pem'),' fájl a Letöltések mappába kerül. Itt add meg az alkalmazás azonosítóját (Application ID), a kulcsot az ORBIT magától megtalálja.');
  const l5=el('li');l5.append('Az alkalmazás oldalán: „Activate by linking accounts”, és kösd be az OTP-számládat. Ingyenes, mert csak a saját számládat olvassa.');
  ol.append(l1,l2,l3,l4,l5);a.append(ol);
  const f=el('div','bank-form'),id=field('Application ID (xxxxxxxx-xxxx-…)'),key=el('textarea');key.placeholder='Csak ha nem a Letöltések mappában van: a .pem fájl tartalma';
  const red=field('Redirect URL, ha mást adtál meg ('+s.local_redirect+')');
  f.append(id,button('Mentés és ellenőrzés',async()=>{const r=await op('bank_setup',{app_id:id.value,key:key.value,redirect:red.value});key.value='';toast(r.message);done();}));a.append(f);
  const more=el('details');more.append(el('summary','hint','Kulcs vagy más visszatérési cím megadása'));const f2=el('div','bank-form');f2.append(key,red);more.append(f2);a.append(more);}
 wrap.append(a);
 // 2. OTP consent
 const b=el('div','bank-step'+(s.connected?' done':''));b.append(el('h4','',(s.connected?'✓ ':'2. ')+'OTP-számla összekapcsolása'+(s.connected?' · '+s.accounts.map(x=>x.iban||x.name).join(', '):'')));
 if(s.connected)b.append(el('p','hint',s.consent_days!=null?'A banki hozzájárulás még '+s.consent_days+' napig él. Előtte újra jóvá kell hagynod; szólni fogok.':'Összekapcsolva.'));
 if(s.bank_name){const f=el('div','bank-form');f.append(button(s.connected?'Hozzájárulás megújítása':'OTP belépés megnyitása',async()=>{const r=await op('bank_connect');toast(r.message);done();},s.connected?'secondary':'primary'));
  if(s.connected)f.append(button('Leválasztás',async()=>{toast((await op('bank_disconnect')).message);done();},'secondary'));b.append(f);
  if(s.login==='waiting'||!s.connected){const p=el('p','hint','Az OTP oldalán válaszd a „magánszemély” számlát, a jóváhagyás az OTP alkalmazásban történik. Ha a böngésző a végén nem tért vissza magától, másold be ide a címsorban lévő teljes címet:');
   const f2=el('div','bank-form'),u=field('http://localhost:8758/bank?code=…');f2.append(u,button('Beküldés',async()=>{const r=await op('bank_callback',{url:u.value});toast(r.message);done();},'secondary'));b.append(p,f2);}}
 else b.append(el('p','hint','Az 1. lépés után.'));
 wrap.append(b);
 // 3. Számlázz.hu
 const c=el('div','bank-step'+(s.szamlazz&&s.prefix?' done':''));c.append(el('h4','',(s.szamlazz&&s.prefix?'✓ ':'3. ')+'Számlázz.hu'+(s.prefix?' · '+s.prefix+'…':'')));
 if(!(s.szamlazz&&s.prefix)){const ol=el('ol');const l1=el('li');l1.append('Lépj be a ',link('Számlázz.hu','szamlazz'),'-ba, görgess a kezdőlap aljára a „Számla Agent kulcsok” részhez, és a kulcs ikonnal hozz létre egy kulcsot.');
  const l2=el('li','','Másold be ide a kulcsot és egy már kiállított számlád sorszámát (pl. E-ABCD-2026-12). Ebből tudom a számozást, és az összes számládat egyenként beolvasom.');ol.append(l1,l2);c.append(ol);}
 const f=el('div','bank-form'),k=field(s.szamlazz?'Számla Agent kulcs (elmentve, csak cseréhez írd be)':'Számla Agent kulcs','password'),n=field('Egy számlád sorszáma, pl. E-ABCD-2026-12'),y=field('Melyik évtől nézzem (pl. '+(new Date().getFullYear()-1)+')');
 n.value=s.prefix?'':'';y.value=s.start_year||'';y.inputMode='numeric';y.style.flex='0 1 180px';
 f.append(k,n,y,button(s.prefix?'Frissítés':'Mentés és beolvasás',async()=>{const r=await op('bank_szamlazz',{key:k.value,sample:n.value,start_year:parseInt(y.value)||null});k.value='';toast(r.message);done();}));c.append(f);
 wrap.append(c);
 return wrap;
}

function row(cls,title,sub,amount,amountCls){const r=el('div','bank-row '+(cls||''));const t=el('div','t');t.append(el('strong','',title));if(sub)t.append(el('small','',sub));r.append(t);if(amount)r.append(el('span','bank-amt '+(amountCls||''),amount));const a=el('div','acts');r.append(a);return [r,a];}

function render(d,done){
 const f=document.createDocumentFragment(),s=d.setup;
 const ready=s.connected&&s.szamlazz&&s.prefix;
 if(ready){const sum=el('div','bank-sum');const a=el('div',d.overdue_count?'warn':'');a.append(el('small','','Lejárt, nem fizették'),el('strong','',huf(d.overdue_total)),el('small','',d.overdue_count+' számla'));
  const b=el('div');b.append(el('small','','Nyitott összesen'),el('strong','',huf(d.open_total)),el('small','',d.open.length+' számla'));
  const c=el('div');c.append(el('small','','Utolsó ellenőrzés'),el('strong','',when(Math.max(s.bank_at||0,s.inv_at||0))),el('small','','bank '+when(s.bank_at)+' · számlák '+when(s.inv_at)));
  sum.append(a,b,c);const top=box('Számlák és befizetések',s.enabled?'naponta többször ellenőrzi':'ki van kapcsolva');top.append(sum);
  const acts=el('div','bank-form');acts.append(button('Ellenőrzés most',async()=>{toast((await op('bank_sync')).message);done();},'secondary'),button(s.enabled?'Figyelés kikapcsolása':'Figyelés bekapcsolása',async()=>{toast((await op('bank_enable',{on:!s.enabled})).message);done();},'secondary'));top.append(acts);
  for(const e of [s.bank_error,s.inv_error].filter(Boolean))top.append(el('p','bank-err',e));f.append(top);}
 // Pairings waiting for a yes.
 if(d.suggestions.length){const b=box('Erősítsd meg',d.suggestions.length+' befizetés');
  for(const x of d.suggestions){const [r,a]=row('','„'+(x.text||'(nincs közlemény)')+'”',x.date+' · '+x.why+' → '+x.invoices.map(i=>i.invoice+' ('+i.buyer+')').join(', '),huf(x.amount,x.currency));
   a.append(button('Igen, kifizetve',async()=>{toast((await op('bank_decide',{tx:x.tx,yes:true})).message);done();}),button('Nem',async()=>{toast((await op('bank_decide',{tx:x.tx,yes:false})).message);done();},'secondary'));b.append(r);}
  f.append(b);}
 // Open invoices: overdue first.
 if(ready||d.open.length){const b=box('Még nem fizették',d.open.length?d.open.length+' számla':'');
  if(!d.open.length)b.append(el('p','improve-empty','Minden kiállított számlád ki van fizetve.'));
  for(const i of d.open){const late=i.overdue;const [r,a]=row(late?'bank-late':'',i.buyer||'(nincs vevő)',i.number+' · kiállítva '+i.issued+' · határidő '+i.due+(i.remaining<i.gross-0.5?' · részben fizetve, hiányzik '+huf(i.remaining,i.currency):'')+(i.pending?' · befizetés vár megerősítésre':''),huf(i.remaining,i.currency),late?'bank-late':'');
   if(late)r.querySelector('.t').prepend(el('span','bank-tag late',i.days+' napja lejárt'));
   a.append(button('Máshogy fizették',async()=>{toast((await op('bank_mark',{number:i.number,state:'paid_other'})).message);done();},'secondary'),button('Ne figyeld',async()=>{toast((await op('bank_mark',{number:i.number,state:'ignored'})).message);done();},'secondary'));b.append(r);}
  f.append(b);}
 // Paid: crossed out.
 if(d.paid.length){const det=el('details','ap-hub-box');det.append(el('summary','',`Kifizetve · ${d.paid.length}`));
  for(const i of d.paid){const label={paid:i.paid_on?'befizetve '+i.paid_on:'kifizetve a Számlázz.hu szerint',cash:'máshogy fizették',storno:'sztornózva',ignored:'nem figyelem'}[i.state]||i.state;
   const [r,a]=row('bank-paid',i.buyer,i.number+' · '+label+(i.booked?' · rögzítve a Számlázz.hu-ban':''),huf(i.gross,i.currency));
   if(i.state==='paid'&&i.matched&&!i.booked)a.append(button('Jóváírás a Számlázz.hu-ban',async()=>{toast((await op('bank_book',{number:i.number})).message);done();},'secondary'));
   a.append(button('Mégsem',async()=>{toast((await op('bank_mark',{number:i.number,state:'open'})).message);done();},'text-button'));det.append(r);}
  f.append(det);}
 // Credits without an invoice: manual pairing.
 if(d.unknown.length&&d.open.length){const det=el('details','ap-hub-box');det.append(el('summary','',`Jóváírások számla nélkül · ${d.unknown.length}`));
  det.append(el('p','hint','Ezekhez nem találtam számlát. Ha valamelyik egy vevőd fizetése, válaszd ki a számlát.'));
  for(const x of d.unknown){const [r,a]=row('','„'+(x.text||'(nincs közlemény)')+'”',x.date+(x.debtor?' · '+x.debtor:''),huf(x.amount,x.currency));
   const sel=el('select');sel.append(new Option('Számla…',''));for(const i of d.open)sel.append(new Option(i.number+' · '+i.buyer+' · '+huf(i.remaining,i.currency),i.number));
   sel.onchange=()=>{if(sel.value)act(async()=>{toast((await op('bank_assign',{tx:x.ref,invoices:[sel.value]})).message);done();});};
   a.append(sel,button('Elrejtés',async()=>{await op('bank_ignore_tx',{tx:x.ref});done();},'text-button'));det.append(r);}
  f.append(det);}
 const st=box(ready?'Beállítás':'Bankszámla- és számlafigyelő',ready?'':'3 lépés, egyszer kell');
 if(!ready)st.append(el('p','hint','Az OTP-számládra érkező utalásokat összeveti a Számlázz.hu-számláiddal. Ha a közleményben a vevő neve és az összeg egyezik, kihúzza a számlát; ha egy számla lejárt és nem jött rá pénz, a fő chatben szól. A bankot csak olvassa, pénzt mozgatni nem tud. Minden a gépeden marad.'));
 st.append(setup(d,done));
 if(ready){const det=el('details');det.append(el('summary','hint','Beállítások megnyitása'),setup(d,done));st.replaceChildren(st.firstChild,det);}
 if(ready)f.append(st);else f.prepend(st);   // until it is set up, the steps come first
 return f;
}

window.bankPane=async function(pane,again){
 paneRefresh=again;let d;try{d=await op('bank_status');}catch(e){pane.replaceChildren(el('p','bank-err',e.message));return '';}
 const k=JSON.stringify(d);if(pane.dataset.key===k)return k;pane.dataset.key=k;
 if(document.activeElement&&pane.contains(document.activeElement)&&['INPUT','TEXTAREA','SELECT'].includes(document.activeElement.tagName))return k; // never rebuild under the owner's typing
 const open=[...pane.querySelectorAll('details')].map(x=>x.open);
 pane.replaceChildren(render(d,()=>{pane.dataset.key='';again&&again();}));
 [...pane.querySelectorAll('details')].forEach((x,i)=>{if(open[i])x.open=true;});
 return k;
};

// Main chat card: overdue unpaid invoices, pairings to confirm, an expiring bank consent.
let chatSig='',chatHidden=null;
window.bankChatRender=function(b){const sig=JSON.stringify(b||null);if(sig===chatSig)return;chatSig=sig;$('commandBank')?.remove();if(!b||b.id===chatHidden)return;
 const card=el('section','brief-card');card.id='commandBank';card.setAttribute('aria-label','Számlák és befizetések');const head=el('div','brief-head');head.append(el('strong','','💶 Számlák és befizetések'));
 const x=el('button','brief-close','×');x.setAttribute('aria-label','Elrejtés');x.onclick=()=>{chatHidden=b.id;card.remove();};head.append(x);card.append(head);
 if(b.overdue.length)card.append(el('p','brief-summary',b.overdue.length+(b.more?'+'+b.more:'')+' lejárt számlát még nem fizettek ki, összesen '+b.total+'.'));
 for(const i of b.overdue){const r=el('div','brief-item'),t=el('div','brief-text'),top=el('div','brief-top');top.append(el('span','brief-kind brief-forgotten',i.days+' napja lejárt'),el('strong','',i.buyer));t.append(top,el('small','',i.number+' · '+i.remaining));r.append(t);card.append(r);}
 if(b.suggestions)card.append(el('p','hint',b.suggestions+' befizetésnél nem vagyok biztos, melyik számlához tartozik. Erősítsd meg az Autopilóta → Számlák fülön.'));
 if(b.consent_days!=null)card.append(el('p','hint','Az OTP banki hozzájárulás '+(b.consent_days<=0?'lejárt':b.consent_days+' nap múlva lejár')+'. Újítsd meg az Autopilóta → Számlák fülön, különben nem látom az új befizetéseket.'));
 if(b.error)card.append(el('p','bank-err',b.error));
 const acts=el('div','brief-acts');acts.append(button('Megnyitás',async()=>{window.bankOpen&&window.bankOpen();},'secondary'));card.append(acts);
 $('commandScroll').prepend(card);};
})();
