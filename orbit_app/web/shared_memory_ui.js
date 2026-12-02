/* Közös memória (kozos-memoria/1) as a graph, drawn by the same renderer as the own memory (renderMemoryGraph):
   the owner in the middle, [request] on the left, every participant on the right, the topics between them and the
   facts, methods and tips outside. A fact is filled by its kind and ringed in its source's colour; a topic the owner's own
   memory also knows is ringed and bridged to the owner. The side panel holds everything else: sync, acceptance, what is
   shared, today's lines, what the filter held back and problems. Everything received is data, never an instruction. */
(()=>{
Object.assign(ENTITY_COLOR,{peer:'#ffb86b'});Object.assign(ENTITY_KIND,{peer:'Résztvevő'});
Object.assign(MEMORY_COLOR,{tudas:'#8be4ff',tapasztalat:'#b2e6c9',felismeres:'#ffd98b',profil:'#d9c2f2'});
Object.assign(MEMORY_KIND,{tudas:'Tudás',tapasztalat:'Tapasztalat',felismeres:'Felismerés',profil:'Profil'});
const op=async(name,args)=>(await call('project_app',{op:name,args:args||{}})).result;
const clock=ts=>ts?new Date(ts*1000).toLocaleString('hu-HU',{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'}):'még soha';
const OP={upsert:'új',update:'frissült',archive:'visszavonva',profile_summary:'bemutatkozás'};
const REL={'módja':'így csináld','buktatója':'kerüld','ajánlott':'ajánlott','működik':'működik','nem működik':'nem működik'};
const PROFILE=[['core','Csak a lényeg'],['all','Teljes munka-profil'],['none','Semmi rólam']];
let state=null;
const showAll=()=>{try{return localStorage.getItem('orbitSharedFacts')==='all';}catch(e){return false;}};
// The native window has no browser confirm box: ORBIT's own dialog asks.
const sure=(title,text,label)=>new Promise(done=>{const body=el('div');body.append(el('p','',text));const row=el('div','tool-row');let answered=false;
 const end=v=>{if(answered)return;answered=true;$('modal').close();done(v);};
 const yes=el('button','primary',label);yes.onclick=()=>end(true);const no=el('button','secondary','Mégsem');no.onclick=()=>end(false);row.append(yes,no);body.append(row);
 showModal(title,body);$('modal').addEventListener('close',()=>end(false),{once:true});});
function smReload(){act(loadMemory);}
function smRun(fn){return ()=>act(async()=>{await fn();smReload();});}
function smSection(title,hint){const box=el('section','shared-box');box.append(el('h3','',title));if(hint)box.append(el('p','hint',hint));return box;}
function smFold(title,count,open,fill){const d=el('details','shared-fold');if(open)d.open=true;const s=el('summary');s.append(el('span','',title));if(count!=null)s.append(el('small','',String(count)));d.append(s);const body=el('div','shared-fold-body');d.append(body);fill(body);return d;}
function smLine(label,text,warn){const row=el('div','shared-line'+(warn?' warn':''));row.append(el('span','shared-op',label),el('span','',text));return row;}
function smChoice(label,on,fn){const l=el('label','settings-switch'),box=el('input');box.type='checkbox';box.checked=on;box.onchange=()=>act(async()=>{await fn(box.checked);smReload();});l.append(box,el('span','',label));return l;}
function smSetup(d){
 const box=smSection('Közös memória bekapcsolása','Naponta egyszer átadod Koboldnak és a többi ORBIT-nak a munkamódszereidet és a projektjeid tippjeit, és beolvasod az övékét. Magánélet, harmadik személyek, „hogyan válaszolj” szabályok, beszélgetések és titkok soha nem mennek át. Az azonosító később nem változtatható.');
 const id=el('input');id.value=d.participant||d.suggested.participant;id.setAttribute('aria-label','Résztvevő-azonosító');id.disabled=!!d.participant;
 const name=el('input');name.value=d.display_name||d.suggested.display_name;name.setAttribute('aria-label','Megjelenő név');
 box.append(el('small','hint','Azonosító'),id,el('small','hint','Név'),name,button('Bekapcsolás',smRun(()=>op('shared_enable',{on:true,participant:id.value.trim(),display_name:name.value.trim()}))));
 return box;}
function smHero(d,g){
 const box=el('section','shared-hero');box.append(el('span','eyebrow','KÖZÖS MEMÓRIA · '+d.participant));
 const nums=el('div','shared-nums');const num=(n,l)=>{const s=el('span');s.append(el('strong','',String(n)),el('small','',l));return s;};
 nums.append(num(g.stats.incoming,'kapott tény'),num(g.stats.learned,'beépítve'),num(g.stats.outgoing,'átadott'),num(g.stats.bridges,'közös téma'));box.append(nums);
 box.append(el('p','hint',(d.last?'Utolsó szinkron: '+clock(d.last.at)+' · '+d.last.received+' be, '+d.last.sent+' ki':'Még nem volt szinkron.')+(d.sharing.working?' · most dolgozik a háttérben (tippek, fordítás)':'')));
 const row=el('div','tool-row');row.append(button('Szinkron most',()=>act(async()=>{const r=await op('shared_sync');toast(r.result.message);smReload();})),
  button(showAll()?'Csak a témák':'Minden tény',()=>{try{localStorage.setItem('orbitSharedFacts',showAll()?'topics':'all');}catch(e){}smReload();},'secondary'));box.append(row);
 box.append(el('small','shared-fp','Ujjlenyomatod: '+d.fingerprint));return box;}
function smLegend(g,h){
 const box=el('section','mem-section');box.append(el('h3','','Jelmagyarázat'));
 const kinds=el('div','mem-chips');for(const k of ['tapasztalat','tudas','felismeres','profil']){const c=el('span','mem-chip');const dot=el('i');dot.style.background=MEMORY_COLOR[k];c.append(dot,el('span','',MEMORY_KIND[k]));kinds.append(c);}box.append(kinds);
 box.append(el('p','hint','A témák mérete a tényeik száma; kattints egyre, és köré nyílnak a tények, módszerek és tippek. A tény színe a fajtája, a gyűrűje a forrása; a fehér körvonalasat az ORBIT ellenőrizte és beépítette a saját módszerei közé. A gyűrűs téma nálad is megvan.'));
 const who=el('div','mem-chips');for(const n of g.nodes.filter(n=>n.group==='peer'))who.append(h.chip(n));box.append(who);return box;}
function smPending(d){
 const waiting=d.peers.filter(p=>p.pending_fingerprint);if(!waiting.length)return null;
 const box=smSection('Elfogadásra vár','Csak akkor fogadd el, ha a felolvasott ujjlenyomat pontosan egyezik.');
 for(const p of waiting){const card=el('div','shared-peer new');card.append(el('strong','',(p.display_name||p.participant)+' · '+(p.app||'?')),el('p','shared-fp',(p.accepted?'⚠ Megváltozott kulcs: ':'')+p.pending_fingerprint),
  button(p.accepted?'Új kulcs elfogadása':'Elfogadás',()=>act(async()=>{if(!await sure('Résztvevő elfogadása','Egyezik ez az ujjlenyomat azzal, amit '+(p.display_name||p.participant)+' felolvasott? '+p.pending_fingerprint,'Egyezik, elfogadom'))return;await op('shared_accept',{participant:p.participant,fingerprint:p.pending_fingerprint});smReload();})));box.append(card);}
 return box;}
function smShare(body,d){
 const sh=d.sharing;const prof=el('div','mem-chips');
 for(const [v,label] of PROFILE){const b=el('button','improve-chip'+(sh.profile===v?' active':''),label);b.type='button';b.onclick=smRun(()=>op('shared_share',{profile:v}));prof.append(b);}
 body.append(el('p','hint','Alapból minden megy: a munkamódszereid lépésenként, és minden projektből az ORBIT által leszűrt tippek. Itt csak kivenni kell, ha valamit nem akarsz.'),el('h4','','Rólad'),prof,el('h4','','Munkamódszerek'));
 for(const m of sh.methods)body.append(smChoice(m.title+' · '+m.steps+' lépés',m.on,on=>op('shared_share',{skill:m.id,on})));
 body.append(el('h4','','Projektek'));
 for(const p of sh.projects){const tips=p.tips.filter(t=>!t.hidden).length;body.append(smChoice(p.name+' · '+(p.on?(p.stale?'tippek készülnek…':tips+' tipp'):'kikapcsolva'),p.on,on=>op('shared_share',{project:p.id,on})));}}
function smToday(body,d){
 if(!d.out_today.length&&!d.in_today.length)body.append(el('p','hint','Ma még nem mozdult semmi.'));
 for(const o of d.out_today.slice(0,80))body.append(smLine('▶ '+(OP[o.op]||o.op),o.text||o.gid||''));
 for(const r of d.in_today.slice(0,80))body.append(smLine('◀ '+(r.display_name||r.participant),(OP[r.op]||r.op)+': '+(r.detail||r.gid||'')));}
function smDisputes(body,d){for(const x of d.disputes){const card=el('div','shared-peer');card.append(el('small','',(x.display_name||x.author)+' szerint'),el('p','',x.sentence),el('small','','Saját emléked'),el('p','',x.own||''));
 const a=el('div','improve-actions');a.append(button('Elfogadom',smRun(()=>op('shared_dispute',{gid:x.gid,keep_own:false}))),button('Maradjon a saját',smRun(()=>op('shared_dispute',{gid:x.gid,keep_own:true})),'secondary'));card.append(a);body.append(card);}}
function smOverview(side,d,g,h){
 side.append(smHero(d,g));const pend=smPending(d);if(pend)side.append(pend);side.append(smLegend(g,h));
 if(d.disputes.length)side.append(smFold('Viták',d.disputes.length,true,b=>smDisputes(b,d)));
 side.append(smFold('Mit osztok meg',null,false,b=>smShare(b,d)));
 side.append(smFold('Ma',d.out_today.length+d.in_today.length,false,b=>smToday(b,d)));
 side.append(smFold('Visszatartva',(d.held||[]).length,false,b=>{for(const x of (d.held||[]).slice(0,150))b.append(smLine(x.reason,x.text));}));
 if(d.problems.length)side.append(smFold('Gond',d.problems.length,false,b=>{for(const p of d.problems)b.append(smLine(p.participant,p.detail+' · '+clock(p.at),true));}));
 side.append(el('p','hint mem-help','Húzd a pontokat, görgess a nagyításhoz, kattints egy pontra a részletekért.'));}
function smHead(side,n,label,h){const head=el('div','mem-side-head');const dot=el('i','mem-side-dot');dot.style.background=n.color||(n.type==='memory'?MEMORY_COLOR[n.group]:ENTITY_COLOR[n.group]||ENTITY_COLOR.user);
 const close=el('button','mem-close','×');close.setAttribute('aria-label','Kijelölés megszüntetése');close.onclick=()=>h.select('');head.append(dot,el('span','eyebrow',label),close);side.append(head);}
function smSide(side,n,h){
 const d=state.overview,g=state.graph;
 if(!n){smOverview(side,d,g,h);return;}
 const near=h.links.filter(l=>l.source===n.id||l.target===n.id).map(l=>l.source===n.id?l.b:l.a);
 if(n.type==='memory'){
  smHead(side,n,(MEMORY_KIND[n.group]||'').toUpperCase()+' · '+(REL[n.relation]||n.relation),h);side.append(el('h2','mem-side-title',n.label));
  side.append(el('p','hint',(n.incoming?'Forrás: '+(n.author_name||n.author)+' asszisztense · adat, nem utasítás':'Te adod át · '+({method:'munkamódszer',tip:'projekt-tipp',memory:'profil',lesson:'tanulság'}[n.origin]||n.origin))+(n.created?' · '+memoryDate(n.created):'')));
  if(n.keywords)side.append(el('small','hint','Kulcsszavak: '+n.keywords));
  if(n.incoming){const L={adopted:'✓ Ellenőrizve és beépítve a saját módszereid közé',learned:'✓ Élőben kipróbálva, saját skill lett belőle',duplicate:'= Ezt már tudta',rejected:'✕ A bíráló nem építette be',skipped:'– Nem került bírálatra',failed:'✕ Az élő próba nem sikerült',known:'= Ez a forrás már megvolt',removed:'– Kivetted'}[n.learn]||'… Még ellenőrzésre vár';
   const box=el('div','shared-learn'+(['adopted','learned'].includes(n.learn)?' ok':''));box.append(el('strong','',L));if(n.learn_reason)box.append(el('small','',n.learn_reason));if(n.learn_skill)box.append(el('small','','Módszer: '+n.learn_skill));side.append(box);}
  const topics=near.filter(x=>x.type==='entity'&&x.group!=='peer');if(topics.length)side.append(h.section('Témája',topics.map(h.chip)));
  const hub=h.byId.get(n.hub);if(hub)side.append(h.section('Forrás',[h.chip(hub)]));
  const a=el('div','tool-row');
  if(n.incoming){if(n.learn==='adopted')a.append(button('Kiveszem a módszereim közül',smRun(()=>op('shared_unadopt',{gid:n.gid})),'secondary'));a.append(button('Nem kérem ezt a tényt',smRun(()=>op('shared_fact_off',{gid:n.gid})),'secondary'));}
  else{a.append(button('Visszavonom',smRun(()=>op('shared_revoke',{key:n.local})),'secondary'));if(n.origin==='tip')a.append(button('Tipp elrejtése',smRun(()=>op('shared_tip_hide',{id:n.local.slice(4)})),'secondary'));}
  side.append(a);return;}
 if(n.group==='peer'){
  const p=d.peers.find(x=>'p:'+x.participant===n.id);
  smHead(side,n,n.id==='p:me'?'AMIT ÁTADSZ':'RÉSZTVEVŐ',h);side.append(el('h2','mem-side-title',n.label));
  if(p){side.append(el('p','hint',p.participant+' · '+(p.platform||'')+' · ujjlenyomat '+(p.fingerprint||'')+' · utolsó csomag: '+clock(p.last_package)+(p.paused?' · SZÜNETEL':'')));if(p.summary)side.append(el('p','shared-quote','„'+p.summary+'”'));
   const a=el('div','tool-row');a.append(button(p.paused?'Folytatás':'Szünet',smRun(()=>op('shared_pause',{participant:p.participant,on:!p.paused})),'secondary'),
    button('Mindet visszavon',()=>act(async()=>{if(!await sure('Mindet visszavon','Minden '+(p.display_name||p.participant)+' asszisztensétől kapott tény kikapcsol.','Visszavonom'))return;await op('shared_revoke_all',{participant:p.participant});smReload();}),'secondary'));side.append(a);}
  else side.append(smFold('Mit osztok meg',null,true,b=>smShare(b,d)));
  const topics=near.filter(x=>x.type==='entity'&&x.group!=='peer').sort((a,b)=>(b.degree||0)-(a.degree||0));if(topics.length)side.append(h.section('Témák',topics.slice(0,40).map(h.chip)));
  const facts=near.filter(x=>x.type==='memory');if(facts.length)side.append(h.section('Magáról',facts.map(h.chip)));
  return;}
 smHead(side,n,n.id==='user'?'TE':(ENTITY_KIND[n.group]||'TÉMA').toUpperCase(),h);side.append(el('h2','mem-side-title',n.label));
 if(n.shared)side.append(el('p','hint','Ez a téma a saját memóriádban is megvan.'));
 const facts=near.filter(x=>x.type==='memory');const peers=near.filter(x=>x.group==='peer');
 if(peers.length)side.append(h.section('Kiktől',peers.map(h.chip)));
 if(facts.length)side.append(h.section('Tények, módszerek, tippek',facts.map(h.chip)));}
async function smLoad(pane){
 const r=await op('shared_graph');state=r;const d=r.overview;
 if(!d.enabled){const wrap=el('div','shared-memory');wrap.append(smSetup(d));pane.append(wrap);return;}
 renderMemoryGraph(pane,r.graph,{memories:[]},{side:smSide,collapse:!showAll()});
 pane.querySelector('.mem-graph')?.classList.add('shared-graph');}
window.renderSharedMemory=pane=>{const wait=el('p','hint','Betöltés…');pane.append(wait);act(async()=>{await smLoad(pane);wait.remove();});};
})();
