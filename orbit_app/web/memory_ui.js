/* Memória: what ORBIT has learned about its owner, drawn as a knowledge graph — the owner in the middle,
   the people, projects, tools, places and topics of their life around them, typed relations between them, and
   the memories each one comes from. Everything visible, editable and removable; it all stays on this Mac. */
const MEMORY_KIND={identity:'Személy',preference:'Preferencia',goal:'Cél',fact:'Tény',project:'Projekt'};
const ENTITY_KIND={user:'Te',person:'Személy',project:'Projekt',organization:'Szervezet',tool:'Eszköz',place:'Hely',topic:'Téma'};
const ENTITY_COLOR={user:'#f3d6ff',person:'#ff9fb0',project:'#ffcf88',organization:'#86c3ff',tool:'#86e0b1',place:'#c6a6ff',topic:'#8be4ff'};
const MEMORY_COLOR={identity:'#d9c2f2',preference:'#b9cdf5',goal:'#b2e6c9',fact:'#c9c5da',project:'#efd2a2'};
let memoryData=null,memoryGraphData=null,memoryKind='',memoryQuery='',memorySelected='',memoryHidden=new Set(),memoryGraphObserver=null,memoryStop=null;
let memoryView=(()=>{try{return localStorage.getItem('orbitMemoryView')||'graph';}catch(e){return 'graph';}})();
async function memoryOp(op,args){return (await call('project_app',{op,args:args||{}})).result;}
async function loadMemory(){
 const [list,graph]=await Promise.all([memoryOp('memory_list',{query:memoryView==='list'?memoryQuery:'',kind:memoryView==='list'?memoryKind:''}),memoryView==='graph'?memoryOp('memory_graph',{}):Promise.resolve(null)]);
 memoryData=list;if(graph)memoryGraphData=graph;renderMemory();}
/* Told in the chat when ORBIT just noted something from the owner's words. */
function memoryNotice(n){if(!n)return;let seen=0;try{seen=+localStorage.getItem('orbitMemoryNote')||0;}catch(e){}if(n.at<=seen)return;try{localStorage.setItem('orbitMemoryNote',n.at);}catch(e){}if(seen)toast('✦ Megjegyeztem: '+n.text);}
function memoryAgo(t){if(!t)return '';const d=Math.floor((Date.now()/1000-t)/86400);return d<1?'ma':d<30?d+' napja':Math.floor(d/30)+' hónapja';}
function memoryDate(t){return t?new Date(t*1000).toLocaleDateString('hu-HU',{month:'short',day:'numeric'}):'';}
function memoryEdit(m){const form=el('div'),kind=field('Fajta','memoryEditKind','select');options(kind.querySelector('select'),Object.entries(MEMORY_KIND).map(([value,label])=>({value,label})),m?.kind||'fact');
 form.append(field('Emlék','memoryEditText','textarea',m?.display||''),kind,button('Mentés',async()=>{await memoryOp('memory_save',{key:m?.key,display:$('memoryEditText').value,kind:$('memoryEditKind').value});$('modal').close();await loadMemory();}));
 if(m)form.append(button('Törlés',async()=>{await memoryOp('memory_delete',{key:m.key});$('modal').close();memorySelected='';await loadMemory();},'pm-danger'));
 showModal(m?'Emlék szerkesztése':'Új emlék',form);$('memoryEditText').focus();}
function setMemoryView(view){memoryView=view;try{localStorage.setItem('orbitMemoryView',view);}catch(e){}act(loadMemory);}

function renderMemory(){const pane=$('memoryApp'),d=memoryData;if(!d)return;const focused=document.activeElement?.id==='memorySearch';
 memoryGraphObserver?.disconnect();memoryStop?.();pane.replaceChildren();
 const head=el('div','tool-head'),title=el('div');title.append(el('h1','','Memória'),el('p','hint','Amit ORBIT megtanult rólad: ki vagy, min dolgozol, mit szeretsz. Minden tény mögött ott a beszélgetés, amiből jött. Minden ezen a gépen marad.'));
 const sw=el('label','settings-switch'),box=el('input');box.type='checkbox';box.checked=d.enabled;box.onchange=()=>act(async()=>{await memoryOp('memory_enable',{on:box.checked});await loadMemory();});sw.append(box,el('span','',d.enabled?'Tanulás bekapcsolva':'Tanulás kikapcsolva'));head.append(title,sw);pane.append(head);
 const g=memoryGraphData;
 const strip=el('div','mem-stats');
 const stat=(n,label)=>{const s=el('span','mem-stat');s.append(el('strong','',String(n)),el('small','',label));return s;};
 strip.append(stat(d.total,'emlék'));
 if(g)strip.append(stat(g.stats.entities,'entitás'),stat(g.stats.relations,'kapcsolat'));
 if(g&&g.stats.past)strip.append(stat(g.stats.past,'korábbi tény'));
 if(g&&g.taught&&g.taught.count){const t=stat(g.taught.count,'mástól tanult');t.classList.add('mem-stat-taught');t.title=g.taught.teachers.map(x=>x.name+' · '+x.app+': '+x.learned).join(', ');strip.append(t);}
 const state=el('span','mem-state');
 state.textContent=(d.enabled?(d.learned_at?'Utoljára tanult: '+new Date(d.learned_at*1000).toLocaleString('hu-HU',{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'}):'Hamarosan kezd tanulni a beszélgetéseidből.'):'A tanulás szünetel.')+(d.waiting?' · még '+d.waiting+' üzenetet olvas el':'')+(g&&g.pending?' · '+g.pending+' emlék vár összekötésre':'');
 strip.append(state);pane.append(strip);
 const tools=el('div','tool-row mem-tools'),seg=el('div','mem-seg');
 for(const [v,label] of [['graph','◉ Gráf'],['list','☰ Lista'],['shared','⇄ Közös memória']]){const b=el('button','mem-seg-btn'+(memoryView===v?' active':''),label);b.setAttribute('aria-pressed',String(memoryView===v));b.onclick=()=>setMemoryView(v);seg.append(b);}
 if(memoryView==='shared'){tools.append(seg);pane.append(tools);if(window.renderSharedMemory)window.renderSharedMemory(pane);return;}
 const search=el('input','tool-search');search.id='memorySearch';search.placeholder=memoryView==='graph'?'Keresés a gráfban… (kiemeli a találatokat)':'Keresés az emlékek között…';search.value=memoryQuery;search.setAttribute('aria-label','Keresés a memóriában');let timer;
 search.oninput=()=>{clearTimeout(timer);timer=setTimeout(()=>{memoryQuery=search.value;if(memoryView==='graph')memoryRedraw?.();else act(loadMemory);},memoryView==='graph'?60:250);};
 tools.append(seg,search,button('＋ Új emlék',async()=>memoryEdit(null),'secondary'),button('Rendezés',async()=>{toast((await memoryOp('memory_tidy')).message);await loadMemory();},'secondary'),button('Újraolvasás',async()=>{const r=await memoryOp('memory_relink');toast(r.pending+' emléket olvas újra a háttérben a gráfhoz.');await loadMemory();},'secondary'),button('Munkamódszerek',()=>act(openSkills),'secondary'));
 pane.append(tools);
 if(memoryView==='graph'&&g){renderMemoryGraph(pane,g,d);}
 else renderMemoryList(pane,d);
 if(focused){search.focus();search.setSelectionRange(search.value.length,search.value.length);}}

function renderMemoryList(pane,d){
 if(d.profile){const card=el('button','memory-profile');card.append(el('strong','','Így ismerlek'),el('span','',d.profile.display));card.onclick=()=>memoryEdit(d.profile);pane.append(card);}
 const chips=el('div','tool-chips');for(const [value,label] of [['','Minden · '+d.total],...Object.entries(MEMORY_KIND).map(([k,v])=>[k,v+' · '+d.counts[k]])]){const c=el('button','tool-chip'+(memoryKind===value?' active':''),label);c.setAttribute('aria-pressed',String(memoryKind===value));c.onclick=()=>{memoryKind=value;act(loadMemory);};chips.append(c);}pane.append(chips);
 if(!d.memories.length)pane.append(el('p','hint',d.total?'Nincs találat.':'Még nincs emlék. Beszélgess a fő chatben, vagy adj hozzá egyet.'));
 const list=el('div','memory-list');for(const m of d.memories){const row=el('button','memory-row');row.append(el('span','memory-text',m.display));const meta=el('span','memory-meta');meta.append(el('span','memory-kind memory-'+m.kind,MEMORY_KIND[m.kind]||m.kind),el('small','',(m.source==='auto'?'automatikus':'kézi')+(m.uses?' · '+m.uses+'×':'')+' · '+memoryAgo(m.created||m.updated)));row.append(meta);row.onclick=()=>memoryEdit(m);list.append(row);}pane.append(list);}

/* Procedural memory is separate from personal facts. Procedures grant no extra tools. */
const SKILL_DESC_HU={'mail-review':'Levelek keresése, áttekintése és feltételes reggeli értesítés.','project-audit':'A megadott projekt ügynökeinek, beállításainak és hibáinak ellenőrzése.','shorts-story':'Forrásokra épülő Shorts-tervezés, történetvezetés és végellenőrzés.','evidence-research':'Friss, releváns források és ellenőrizhető kutatási eredmények.'};
function skillLibraryBox(){const box=el('section','memory-profile');box.append(el('strong','','Skillkönyvtárak a netről'),el('p','hint','Nyilvános SKILL.md-gyűjtemények. Az ORBIT csak a szövegüket olvassa (a bennük lévő programokat nem futtatja), és a projektjeidhez illőket munkamódszerként veszi át. A két ellenőrzött könyvtárból a nagyon illők rögtön használhatók, a többi piszkozat.'));const list=el('div','');box.append(list);
 const load=async()=>{list.textContent='Betöltés…';const d=await memoryOp('skilllib_overview');list.textContent='';for(const src of d.sources){list.append(el('small','',src.title+' · '+src.repo+' · '+src.skills+' skill'+(src.error?' · hiba: '+src.error:'')),el('br'));}
  if(d.matches.length){list.append(el('p','hint','A projektjeidhez illők:'));for(const m of d.matches){const row=el('div','tool-row');row.append(el('span','',m.name+' → '+m.project_name+' ('+Math.round(m.score*100)+'%)'));if(m.adopted)row.append(el('small','','átvéve'));else row.append(button('Átveszem piszkozatként',()=>act(async()=>{await memoryOp('skilllib_adopt',{id:m.id,project:m.project});await openSkills();}),'secondary'));list.append(row);}}
  const add=el('input');add.placeholder='https://github.com/szerzo/skill-gyujtemeny';const row=el('div','tool-row');row.append(add,button('Könyvtár hozzáadása',()=>act(async()=>{const r=await memoryOp('skilllib_add',{url:add.value.trim()});alert(r.note||r.error||'Kész');await load();}),'secondary'),button('Frissítés',()=>act(async()=>{await memoryOp('skilllib_refresh');await load();}),'secondary'),button('Keress most a projektjeimhez',()=>act(async()=>{const r=await memoryOp('skilllib_scout');alert(r.note);await openSkills();})));list.append(row);};
 load();return box;}
async function openSkills(){const d=await memoryOp('skill_list');const body=el('div','skill-library');body.append(el('p','hint','Újrahasználható munkamódszerek az ORBIT számára. A használható, bekapcsolt módszereket a kérés alapján választja ki. A piszkozatokat nem használja. Új API-skillt a Fő chatben taníthatsz („tanuld meg az időjárás API-t”), és az ORBIT magától is megtanul egyet, ha egy kéréshez kell: megkeresi a dokumentációt, élőben kipróbálja, és csak adatot olvas vele.'),button('＋ Saját munkamódszer',()=>editSkill(),'secondary'));body.append(skillLibraryBox());
 for(const skill of d.skills){const row=el('section','memory-profile');row.append(el('strong','',skill.title),el('p','hint',SKILL_DESC_HU[skill.id]||skill.description),el('small','',`v${skill.version} · ${skill.source==='builtin'?'Beépített':skill.source==='learned'?'Magától tanult':skill.source==='library'?'Skillkönyvtárból · '+(skill.library?.repo||''):'Saját'} · ${skill.status==='published'?'Használható':'Piszkozat'}`));if(skill.api)row.append(skillApiInfo(skill));const actions=el('div','tool-row');actions.append(button('Megnézem',()=>editSkill(skill,skill.source==='builtin'),'secondary'));const toggle=button(skill.enabled?'Bekapcsolva':'Kikapcsolva',()=>act(async()=>{await memoryOp('skill_toggle',{id:skill.id,enabled:!skill.enabled});await openSkills();}),'secondary');toggle.setAttribute('aria-pressed',String(skill.enabled));toggle.setAttribute('aria-label',skill.title+' használata');actions.append(toggle);row.append(actions);body.append(row);}
 showModal('Munkamódszerek / Skillek',body);}
function skillApiInfo(skill){const box=el('div','skill-api');const api=skill.api,test=skill.learned?.test||{};const host=(()=>{try{return new URL(api.base).hostname}catch{return api.base}})();
 box.append(el('small','',`API · ${host} · ${api.endpoints.length} végpont · csak olvasás · ${test.ok?'élő teszt sikeres':test.error?'teszt: '+test.error.slice(0,120):'még nincs teszt'}`));
 if(api.auth?.kind&&api.auth.kind!=='none'){const row=el('div','tool-row');const input=document.createElement('input');input.type='password';input.placeholder=skill.has_key?'Kulcs megadva · új kulcs cseréhez':'API-kulcs beillesztése';input.autocomplete='off';input.setAttribute('aria-label',skill.title+' API-kulcsa');
  row.append(input,button('Kulcs mentése',()=>act(async()=>{const r=await memoryOp('skill_key_save',{id:skill.id,key:input.value.trim()});input.value='';if(r.error)alert(r.error);else if(r.tested===false)alert('A kulcs elmentve, de a próbahívás nem sikerült: '+r.error);await openSkills();}),'secondary'));
  if(api.key_url){const a=document.createElement('a');a.href=api.key_url;a.target='_blank';a.rel='noopener';a.textContent='Kulcs igénylése';row.append(a);}box.append(row);}
 return box;}
function editSkill(skill=null,builtin=false){const body=el('div');body.append(field('Név','skTitle','input',skill?.title||''),field('Mikor használandó? · belső leírás','skDescription','textarea',skill?.description||''),field('Belső lépések · angolul, soronként egy','skSteps','textarea',(skill?.steps||[]).join('\n')),field('Belső ellenőrzés · angolul, soronként egy','skVerify','textarea',(skill?.verification||[]).join('\n')),field('Keresési címkék · vesszővel elválasztva','skTags','input',(skill?.tags||[]).join(', ')));const status=field('Állapot','skStatus','select');options(status.querySelector('select'),[{value:'draft',label:'Piszkozat · az ORBIT még nem használja'},{value:'published',label:'Használható · megjelenhet a feladathoz'}],skill?.status||'draft');body.append(status);
 if(builtin)body.append(el('p','hint','A beépített módszer saját másolatként menthető. A lépések és az ellenőrzések megmaradnak, a hozzáférési szabályok minden módszerre érvényesek.'));
 body.append(button(builtin?'Mentés saját másolatként':'Mentés',()=>act(async()=>{await memoryOp('skill_save',{skill:{...(skill&&!builtin?{id:skill.id}:{}),title:$('skTitle').value,description:$('skDescription').value,steps:$('skSteps').value.split('\n').map(x=>x.trim()).filter(Boolean),verification:$('skVerify').value.split('\n').map(x=>x.trim()).filter(Boolean),tags:$('skTags').value.split(',').map(x=>x.trim()).filter(Boolean),status:$('skStatus').value}});await openSkills();})),button('Vissza a munkamódszerekhez',()=>act(openSkills),'secondary'));
 showModal(builtin?'Beépített munkamódszer':skill?'Munkamódszer szerkesztése':'Új munkamódszer',body);}


/* The knowledge graph. A small force layout (repulsion, typed springs, the owner pinned in the middle) settles
   before the first frame. Nothing that is drawn jumps: each node's drawn position, opacity, highlight and label fade
   glide toward their targets with frame-rate independent easing, the camera glides (with a little inertia after a pan),
   and a re-render starts from where the last one left the nodes. The loop runs only while something still moves;
   with reduced motion everything is placed at once. */
let memoryRedraw=null,memoryTaughtFocus=false;const memoryPos=new Map(),memoryCam=new Map();
Object.assign(ENTITY_COLOR,{teacher:'#ffb86b',learned:'#ffd98b'});Object.assign(ENTITY_KIND,{teacher:'Tanító',learned:'Mástól tanult'});
Object.assign(MEMORY_COLOR,{learned:'#ffe9b0'});Object.assign(MEMORY_KIND,{learned:'Mástól tanult'});
function memoryNorm(t){return String(t||'').normalize('NFKD').replace(/[̀-ͯ]/g,'').toLowerCase();}
function memoryColor(n){return n.color||(n.type==='user'?ENTITY_COLOR.user:n.type==='entity'?ENTITY_COLOR[n.group]||'#8be4ff':MEMORY_COLOR[n.group]||'#c9c5da');}
function memoryLighten(hex,k){const m=/^#?([0-9a-f]{6})$/i.exec(hex||'');if(!m)return hex;const v=parseInt(m[1],16),c=[v>>16,v>>8&255,v&255].map(x=>Math.round(x+(255-x)*k));return 'rgb('+c.join(',')+')';}
/* opt (Közös memória): side(panel,node,helpers) draws its own side panel; nodes may carry color, angle and radius hints. */
function renderMemoryGraph(pane,g,d,opt={}){
 const viewKey=opt.side?'shared':'own';
 const wrap=el('div','mem-graph'),stage=el('div','mem-stage'),side=el('aside','mem-side'),canvas=el('canvas','mem-canvas');
 canvas.setAttribute('role','img');canvas.setAttribute('aria-label','Memóriagráf: te középen, körülötted az entitások és az emlékek. A pontok kattinthatók; a lista nézet ugyanezt szövegesen mutatja.');
 const legend=el('div','mem-legend');
 const groups=['project','person','organization','tool','place','topic'];
 const isTaught=n=>n.group==='learned'||n.group==='teacher';
 const legendItem=(k,label,dotClass,color,has)=>{if(!has)return;const b=el('button','mem-legend-item'+(memoryHidden.has(k)?' off':''));const dot=el('i',dotClass||'');if(color)dot.style.background=color;b.append(dot,el('span','',label));b.setAttribute('aria-pressed',String(!memoryHidden.has(k)));b.onclick=()=>{memoryHidden.has(k)?memoryHidden.delete(k):memoryHidden.add(k);b.classList.toggle('off');b.setAttribute('aria-pressed',String(!memoryHidden.has(k)));kick();};legend.append(b);};
 for(const k of groups)legendItem(k,ENTITY_KIND[k],'',ENTITY_COLOR[k],g.nodes.some(n=>n.type==='entity'&&n.group===k));
 legendItem('memories','Emlékek','mem-legend-mem','',g.nodes.some(n=>n.type==='memory'&&!isTaught(n)));
 legendItem('taught','Mástól tanult','mem-legend-taught','',g.nodes.some(isTaught));
 const zoomer=el('div','mem-zoom');
 stage.append(canvas,legend,zoomer);wrap.append(stage,side);pane.append(wrap);
 if(g.nodes.length<=1){side.append(el('p','hint','Még nincs mit összekötni. Beszélgess a fő chatben – az ORBIT magától tanul, és a gráf kirajzolódik.'));}
 const ctx=canvas.getContext('2d');if(!ctx){side.append(el('p','hint','A gráf itt nem rajzolható ki; használd a lista nézetet.'));return;}
 const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches||document.documentElement.dataset.motion==='off';
 // ---- layout -------------------------------------------------------------------------------------------
 const nodes=g.nodes.map(n=>({...n})),byId=new Map(nodes.map(n=>[n.id,n]));
 const links=g.links.filter(l=>byId.has(l.source)&&byId.has(l.target)).map(l=>({...l,a:byId.get(l.source),b:byId.get(l.target),ea:0}));
 const groupAngle={};groups.forEach((k,i)=>groupAngle[k]=i/groups.length*Math.PI*2);
 let seed=7;const rand=()=>(seed=(seed*16807)%2147483647)/2147483647;
 for(const n of nodes){
  n.folded=!!n.folded||(!!opt.collapse&&n.type==='memory');
  n.r=n.type==='user'?26:n.group==='teacher'?20:n.type==='entity'?Math.min(22,9+Math.sqrt(n.degree||1)*2.6):Math.min(9,4.5+Math.sqrt(n.uses||0)*1.2);
  if(n.type==='user'){n.x=0;n.y=0;n.fixed=true;continue;}
  const ang=(n.angle!=null?n.angle:n.type==='entity'?groupAngle[n.group]||0:rand()*Math.PI*2)+(rand()-.5)*(n.angle!=null&&(n.group==='peer'||n.group==='teacher')?.1:n.angle!=null?(n.type==='memory'?1.9:1.1):1.2),rad=n.radius!=null?n.radius*(.9+rand()*.25):n.type==='entity'?170+rand()*60:300+rand()*90;
  n.x=Math.cos(ang)*rad;n.y=Math.sin(ang)*rad;n.vx=0;n.vy=0;
 }
 const rest={relation:220,derived:240,mention:85,memory:150};
 // Velocity decays strongly (no ringing) and is capped, so a crowded start (hundreds of facts) cannot blow up.
 function tick(alpha){
  for(let i=0;i<nodes.length;i++){const a=nodes[i];for(let j=i+1;j<nodes.length;j++){const b=nodes[j];let dx=b.x-a.x,dy=b.y-a.y,d2=dx*dx+dy*dy||.01;if(d2>250000)continue;const dd=Math.sqrt(d2),min=a.r+b.r+14;let f=(a.type==='memory'&&b.type==='memory'?1100:a.type==='entity'&&b.type==='entity'?5200:3000)/d2;if(dd<min)f+=(min-dd)*.08;dx/=dd;dy/=dd;if(!a.fixed&&!a.pinned){a.vx-=dx*f*alpha;a.vy-=dy*f*alpha;}if(!b.fixed&&!b.pinned){b.vx+=dx*f*alpha;b.vy+=dy*f*alpha;}}}
  for(const l of links){const a=l.a,b=l.b;let dx=b.x-a.x,dy=b.y-a.y,dd=Math.sqrt(dx*dx+dy*dy)||.01;const k=(l.type==='mention'?.09:.05)*alpha,f=(dd-(rest[l.type]||120))*k;dx/=dd;dy/=dd;if(!a.fixed&&!a.pinned){a.vx+=dx*f;a.vy+=dy*f;}if(!b.fixed&&!b.pinned){b.vx-=dx*f;b.vy-=dy*f;}}
  for(const n of nodes){if(n.fixed||n.pinned)continue;n.vx-=n.x*.004*alpha;n.vy-=n.y*.004*alpha;n.vx=Math.max(-14,Math.min(14,n.vx*.62||0));n.vy=Math.max(-14,Math.min(14,n.vy*.62||0));n.x+=n.vx;n.y+=n.vy;}
 }
 const settle=nodes.length>350?160:280;for(let i=0;i<settle;i++)tick(1-i/settle*.85);
 // ---- drawn state: starts where the last render left it (or blooms out of the centre the first time) -----------
 const prev=memoryPos.get(viewKey),fresh=!prev&&!reduced,born=performance.now();
 for(const n of nodes){
  const p=prev&&prev.get(n.id),anchor=prev&&(prev.get(n.method)||prev.get(n.hub)||prev.get(n.teacher_id));
  if(p){n.px=p.x;n.py=p.y;n.va=p.va;}
  else if(fresh){n.px=n.x*.06;n.py=n.y*.06;n.va=0;n.delay=Math.min(520,Math.hypot(n.x,n.y)*.7);}
  else if(anchor&&!reduced){n.px=anchor.x;n.py=anchor.y;n.va=0;}
  else{n.px=n.x;n.py=n.y;n.va=reduced?1:0;}
  n.da=1;n.ha=0;n.la=0;
 }
 // ---- view ---------------------------------------------------------------------------------------------
 const cam={x:0,y:0,s:1},tgt={x:0,y:0,s:1};let hover=null,drag=null,alpha=0,raf=0,last=0,fitted=false,moved=false,theme=null;
 const savedCam=memoryCam.get(viewKey);if(savedCam&&savedCam.moved){Object.assign(cam,savedCam);Object.assign(tgt,savedCam);fitted=true;moved=true;}
 const selectedId=()=>memorySelected&&byId.has(memorySelected)?memorySelected:'';
 function fit(now){const w=canvas.clientWidth,h=canvas.clientHeight;if(!w||!h)return;let x0=1e9,y0=1e9,x1=-1e9,y1=-1e9;for(const n of nodes){if(n.folded)continue;x0=Math.min(x0,n.x-n.r);y0=Math.min(y0,n.y-n.r);x1=Math.max(x1,n.x+n.r);y1=Math.max(y1,n.y+n.r);}if(x0>x1){x0=y0=-100;x1=y1=100;}tgt.s=Math.max(.35,Math.min(1.15,Math.min(w/(x1-x0+160),h/(y1-y0+160))));tgt.x=w/2-(x0+x1)/2*tgt.s;tgt.y=h/2-(y0+y1)/2*tgt.s;if(now||!fitted)Object.assign(cam,tgt);fitted=true;}
 // Folded facts (opt.collapse, or what was learned from others) open around what is selected or searched for.
 let opened=null;
 const hidden=n=>n.type!=='user'&&(isTaught(n)?memoryHidden.has('taught'):n.type==='memory'?memoryHidden.has('memories'):memoryHidden.has(n.group));
 const visible=n=>n.type==='user'||(!hidden(n)&&(!n.folded||(opened&&opened.has(n.id))||(memoryQuery.trim()&&matches(n))));
 function matches(n){const q=memoryNorm(memoryQuery).trim();return !q||memoryNorm(n.label).includes(q);}
 function neighbours(id){const s=new Set([id]);for(const l of links)if(l.source===id)s.add(l.target);else if(l.target===id)s.add(l.source);return s;}
 const bridged=new Set(links.filter(l=>isTaught(l.a)||isTaught(l.b)).flatMap(l=>[l.source,l.target]));
 function readTheme(){const css=getComputedStyle(document.documentElement);theme={ink:(css.getPropertyValue('--theme-text')||'#f2eefc').trim()||'#f2eefc',paper:(css.getPropertyValue('--theme-bg')||'#0c0c14').trim()||'#0c0c14',soft:(css.getPropertyValue('--theme-muted')||'#cfcbe2').trim()||'#cfcbe2'};}
 const ease=(dt,rate)=>reduced||dt<0?1:1-Math.exp(-dt*rate);
 // One frame: physics, easing, drawing. Returns whether anything still moves.
 function frame(dt,now){
  const w=canvas.clientWidth,h=canvas.clientHeight,ratio=Math.min(window.devicePixelRatio||1,2);if(!w||!h)return false;
  if(canvas.width!==Math.round(w*ratio)||canvas.height!==Math.round(h*ratio)){canvas.width=Math.round(w*ratio);canvas.height=Math.round(h*ratio);}
  if(!fitted)fit(true);if(!theme)readTheme();
  let busy=false;
  if(alpha>.004&&!reduced){tick(alpha);alpha*=Math.pow(.95,dt*60);busy=true;}else alpha=0;
  const kc=ease(dt,9);for(const k of ['x','y','s']){const diff=tgt[k]-cam[k];if(Math.abs(diff)>(k==='s'?.0005:.2)){cam[k]+=diff*kc;busy=true;}else cam[k]=tgt[k];}
  const {ink,paper,soft}=theme,scale=cam.s;
  const sel=selectedId(),focus=sel?neighbours(sel):null,q=memoryNorm(memoryQuery).trim();opened=focus;
  const dim=n=>(focus&&!focus.has(n.id))||(q&&!matches(n))||(memoryTaughtFocus&&!focus&&!q&&n.type!=='user'&&!isTaught(n)&&!bridged.has(n.id));
  const kp=ease(dt,8),ka=ease(dt,11),kf=ease(dt,30);
  for(const n of nodes){
   if(n.delay&&now-born<n.delay){busy=true;continue;}
   const vis=visible(n);
   if(vis&&n.va<.04&&n.folded){const a=byId.get(n.method)||byId.get(n.hub)||byId.get(n.teacher_id);if(a){n.px=a.px;n.py=a.py;}}
   const k=drag&&drag.n===n?kf:kp;const dx=n.x-n.px,dy=n.y-n.py;if(Math.abs(dx)>.05||Math.abs(dy)>.05){n.px+=dx*k;n.py+=dy*k;busy=true;}else{n.px=n.x;n.py=n.y;}
   for(const [key,target] of [['va',vis?1:0],['da',dim(n)?.14:1],['ha',(n.id===sel||n===hover)?1:0]]){const diff=target-n[key];if(Math.abs(diff)>.004){n[key]+=diff*ka;busy=true;}else n[key]=target;}
  }
  ctx.setTransform(ratio,0,0,ratio,0,0);ctx.clearRect(0,0,w,h);
  ctx.save();ctx.translate(cam.x,cam.y);ctx.scale(scale,scale);
  const halo=ctx.createRadialGradient(0,0,10,0,0,280);halo.addColorStop(0,'rgba(190,140,255,.17)');halo.addColorStop(.55,'rgba(190,140,255,.05)');halo.addColorStop(1,'rgba(190,140,255,0)');ctx.fillStyle=halo;ctx.beginPath();ctx.arc(0,0,280,0,Math.PI*2);ctx.fill();
  ctx.lineCap='round';
  for(const l of links){
   const a=l.a,b=l.b,on=sel&&(l.source===sel||l.target===sel),faded=(focus&&!on)||(q&&!(matches(a)||matches(b)))||(memoryTaughtFocus&&!focus&&!q&&!(isTaught(a)||isTaught(b)));
   const base=faded?.06:on?.9:l.type==='mention'?.26:l.type==='memory'?.2:.5,target=base*Math.min(a.va,b.va);
   const diff=target-l.ea;if(Math.abs(diff)>.004){l.ea+=diff*ka;busy=true;}else l.ea=target;
   if(l.ea<.01)continue;
   const taught=isTaught(a)||isTaught(b);
   ctx.globalAlpha=l.ea;ctx.lineWidth=(l.type==='relation'?1.2+Math.min(3,(l.evidence||1)*.55):1)/Math.sqrt(scale)*(on?1.4:1);
   ctx.strokeStyle=taught?'#ffcf7a':l.type==='relation'?(l.invalid_at?'#77728d':'#b9a3ff'):l.type==='derived'?'#8f86c2':l.type==='memory'?'#6f6a88':'#8be4ff';
   ctx.setLineDash(l.invalid_at?[6,5]:l.type==='derived'?[2,4]:[]);
   const curved=l.type==='relation'||l.type==='derived',mx=(a.px+b.px)/2-(b.py-a.py)*.12,my=(a.py+b.py)/2+(b.px-a.px)*.12;
   ctx.beginPath();ctx.moveTo(a.px,a.py);if(curved)ctx.quadraticCurveTo(mx,my,b.px,b.py);else ctx.lineTo(b.px,b.py);ctx.stroke();ctx.setLineDash([]);
   if(l.type==='relation'&&!faded){const t=.82,px=(1-t)*(1-t)*a.px+2*(1-t)*t*mx+t*t*b.px,py=(1-t)*(1-t)*a.py+2*(1-t)*t*my+t*t*b.py,ang=Math.atan2(b.py-py,b.px-px),s=6/Math.sqrt(scale);ctx.fillStyle=ctx.strokeStyle;ctx.beginPath();ctx.moveTo(px+Math.cos(ang)*s,py+Math.sin(ang)*s);ctx.lineTo(px+Math.cos(ang+2.5)*s,py+Math.sin(ang+2.5)*s);ctx.lineTo(px+Math.cos(ang-2.5)*s,py+Math.sin(ang-2.5)*s);ctx.fill();}
  }
  for(const n of nodes){
   const op=n.va*n.da;if(op<.01)continue;ctx.globalAlpha=op;
   const color=memoryColor(n),grow=1+n.ha*.12,r=n.r*grow*(.6+.4*n.va),x=n.px,y=n.py;
   if(n.type!=='memory'&&n.da>.5){ctx.shadowColor=color;ctx.shadowBlur=(n.type==='user'?30:14)*(1+n.ha*.6);}
   if(n.type==='memory'){ctx.fillStyle=color;ctx.beginPath();
    if(isTaught(n)){ctx.moveTo(x,y-r*1.25);ctx.lineTo(x+r*1.25,y);ctx.lineTo(x,y+r*1.25);ctx.lineTo(x-r*1.25,y);ctx.closePath();}
    else if(ctx.roundRect)ctx.roundRect(x-r,y-r,r*2,r*2,r*.6);else ctx.rect(x-r,y-r,r*2,r*2);ctx.fill();}
   else{const gr=ctx.createRadialGradient(x-r*.35,y-r*.4,r*.1,x,y,r);gr.addColorStop(0,n.type==='user'?'#ffffff':memoryLighten(color,.55));gr.addColorStop(1,n.type==='user'?'#b48cff':color);ctx.fillStyle=gr;ctx.beginPath();ctx.arc(x,y,r,0,Math.PI*2);ctx.fill();}
   ctx.shadowBlur=0;
   if(n.type==='memory'&&n.source==='manual'){ctx.strokeStyle='#ffffff';ctx.lineWidth=1.2/scale;ctx.stroke();}
   if(n.ring&&n.da>.5){ctx.strokeStyle=n.ring;ctx.lineWidth=(n.type==='memory'?1.6:2.2)/scale;ctx.beginPath();ctx.arc(x,y,r+(n.type==='memory'?(isTaught(n)?4:2.5):4)/scale,0,Math.PI*2);ctx.stroke();}
   if(n.group==='teacher'){ctx.strokeStyle=color;ctx.globalAlpha=op*.45;ctx.lineWidth=1/scale;ctx.beginPath();ctx.arc(x,y,r+9/scale,0,Math.PI*2);ctx.stroke();ctx.globalAlpha=op;}
   if(n.ha>.01){ctx.globalAlpha=op*n.ha;ctx.strokeStyle='#ffffff';ctx.lineWidth=2/scale;ctx.beginPath();ctx.arc(x,y,r+(3+n.ha*3)/scale+2,0,Math.PI*2);ctx.stroke();ctx.globalAlpha=op;}
  }
  // Labels fade in and out: the owner and entities always; memories when close, hovered or selected. Most connected
  // first; a label that would cover one already placed waits for zoom, hover or selection.
  ctx.textAlign='center';ctx.textBaseline='top';
  const taken=[];const order=[...nodes].sort((a,b)=>(b.id===sel)-(a.id===sel)||(b===hover)-(a===hover)||(a.type==='user'?-1:b.type==='user'?1:0)||(b.type==='entity')-(a.type==='entity')||(b.degree||0)+(b.degree_boost||0)-(a.degree||0)-(a.degree_boost||0));
  for(const n of order){
   const vis=n.va>.3&&!(dim(n)&&n.id!==sel);
   let show=vis&&(n.type!=='memory'||n===hover||n.id===sel||(focus&&focus.has(n.id))||scale>2.1||(q&&matches(n)));
   const size=(n.type==='user'?15:n.type==='entity'?12:11)/Math.sqrt(scale);let text=String(n.label);if(n.type==='memory'&&text.length>46)text=text.slice(0,44)+'…';
   let box=null;
   if(show||n.la>.01){ctx.font=(n.type==='memory'?'':'600 ')+size+'px -apple-system,system-ui,sans-serif';const y=n.py+n.r+4/scale,tw=ctx.measureText(text).width;box=[n.px-tw/2,y,n.px+tw/2,y+size*1.2];
    if(show&&n.id!==sel&&n!==hover&&taken.some(b=>box[0]<b[2]&&box[2]>b[0]&&box[1]<b[3]&&box[3]>b[1]))show=false;if(show)taken.push(box);}
   const diff=(show?1:0)-n.la;if(Math.abs(diff)>.004){n.la+=diff*ka;busy=true;}else n.la=show?1:0;
   if(n.la<.01||!box)continue;
   ctx.globalAlpha=n.la*n.va;ctx.lineWidth=3/scale;ctx.lineJoin='round';ctx.strokeStyle=paper;ctx.strokeText(text,n.px,box[1]);ctx.fillStyle=n.type==='memory'?soft:ink;ctx.fillText(text,n.px,box[1]);
  }
  ctx.globalAlpha=1;
  if(sel){ctx.font=(11/Math.sqrt(scale))+'px -apple-system,system-ui,sans-serif';for(const l of links){if(!(l.source===sel||l.target===sel)||l.type==='mention'||l.ea<.2)continue;const mx=(l.a.px+l.b.px)/2-(l.type==='memory'?0:(l.b.py-l.a.py)*.06),my=(l.a.py+l.b.py)/2+(l.type==='memory'?0:(l.b.px-l.a.px)*.06);const t=l.label+(l.invalid_at?' (korábban)':'');ctx.globalAlpha=Math.min(1,l.ea*1.1);ctx.lineWidth=3/scale;ctx.strokeStyle=paper;ctx.strokeText(t,mx,my);ctx.fillStyle=l.invalid_at?soft:ink;ctx.fillText(t,mx,my);}}
  ctx.restore();ctx.globalAlpha=1;
  return busy;
 }
 function save(){memoryPos.set(viewKey,new Map(nodes.map(n=>[n.id,{x:n.px,y:n.py,va:n.va}])));memoryCam.set(viewKey,{...tgt,moved});}
 function loop(now){const dt=Math.min(.05,Math.max(0,(now-last)/1000));last=now;const busy=frame(dt,now);if(busy&&!reduced)raf=requestAnimationFrame(loop);else{raf=0;save();}}
 function kick(){if(raf)return;last=performance.now();raf=requestAnimationFrame(loop);}
 function reheat(){if(reduced)return;alpha=Math.max(alpha,.22);kick();}
 memoryRedraw=kick;
 memoryStop=()=>{if(raf)cancelAnimationFrame(raf);raf=0;save();memoryRedraw=null;};
 // ---- interaction --------------------------------------------------------------------------------------
 const world=e=>{const r=canvas.getBoundingClientRect();return {x:(e.clientX-r.left-cam.x)/cam.s,y:(e.clientY-r.top-cam.y)/cam.s,sx:e.clientX-r.left,sy:e.clientY-r.top};};
 const hit=p=>{let best=null,bd=1e9;for(const n of nodes){if(n.va<.5||!visible(n))continue;const dd=Math.hypot(n.px-p.x,n.py-p.y);if(dd<=n.r+6/cam.s&&dd<bd){best=n;bd=dd;}}return best;};
 canvas.onpointerdown=e=>{const p=world(e),n=hit(p);Object.assign(tgt,cam);drag={n,sx:p.sx,sy:p.sy,ox:cam.x,oy:cam.y,moved:false,vx:0,vy:0,lx:p.sx,ly:p.sy,lt:performance.now()};canvas.setPointerCapture(e.pointerId);};
 canvas.onpointermove=e=>{const p=world(e);if(!drag){const n=hit(p);if(n!==hover){hover=n;canvas.style.cursor=n?'pointer':'grab';canvas.title=n?(n.type==='memory'?n.label:(ENTITY_KIND[n.group]||'')+' · '+n.label):'';kick();}return;}
  if(!drag.moved&&Math.hypot(p.sx-drag.sx,p.sy-drag.sy)<4)return;drag.moved=true;
  const t=performance.now(),dtm=Math.max(1,t-drag.lt);drag.vx=drag.vx*.6+(p.sx-drag.lx)/dtm*.4;drag.vy=drag.vy*.6+(p.sy-drag.ly)/dtm*.4;drag.lx=p.sx;drag.ly=p.sy;drag.lt=t;
  if(drag.n&&drag.n.type!=='user'){drag.n.x=p.x;drag.n.y=p.y;drag.n.vx=0;drag.n.vy=0;drag.n.pinned=true;reheat();}
  else{moved=true;cam.x=tgt.x=drag.ox+(p.sx-drag.sx);cam.y=tgt.y=drag.oy+(p.sy-drag.sy);kick();}};
 canvas.onpointerup=()=>{if(!drag)return;if(!drag.moved)select(drag.n?drag.n.id:'');
  else if(!drag.n&&!reduced&&performance.now()-drag.lt<80){tgt.x+=drag.vx*160;tgt.y+=drag.vy*160;kick();}   // a flick glides on
  if(drag.n?.pinned){drag.n.pinned=false;reheat();}drag=null;};
 canvas.onpointercancel=()=>{if(drag?.n)drag.n.pinned=false;drag=null;};
 canvas.onpointerleave=()=>{if(hover&&!drag){hover=null;kick();}};
 const zoomAt=(sx,sy,k)=>{const ns=Math.max(.25,Math.min(3.5,tgt.s*k));moved=true;tgt.x=sx-(sx-tgt.x)*ns/tgt.s;tgt.y=sy-(sy-tgt.y)*ns/tgt.s;tgt.s=ns;kick();};
 canvas.onwheel=e=>{e.preventDefault();const r=canvas.getBoundingClientRect();zoomAt(e.clientX-r.left,e.clientY-r.top,Math.exp(-e.deltaY*(e.ctrlKey?.012:.0018)));};
 canvas.ondblclick=e=>{const n=hit(world(e));if(!n)return;const w=canvas.clientWidth,h=canvas.clientHeight;moved=true;tgt.s=Math.max(tgt.s,1.5);tgt.x=w/2-n.x*tgt.s;tgt.y=h/2-n.y*tgt.s;kick();};
 const zb=(label,aria,fn)=>{const b=el('button','mem-zoom-btn',label);b.setAttribute('aria-label',aria);b.onclick=fn;return b;};
 zoomer.append(zb('＋','Nagyítás',()=>zoomAt(canvas.clientWidth/2,canvas.clientHeight/2,1.3)),zb('−','Kicsinyítés',()=>zoomAt(canvas.clientWidth/2,canvas.clientHeight/2,1/1.3)),zb('⤢','Teljes gráf',()=>{moved=false;fit(false);kick();}));
 // ---- side panel ---------------------------------------------------------------------------------------
 const names=new Map(nodes.map(n=>[n.id,n.label]));
 function memoryOf(node){return d.memories.find(m=>m.key===node.key)||{key:node.key,display:node.label,kind:node.group};}
 function chip(n){const b=el('button','mem-chip');const dot=el('i');dot.style.background=memoryColor(n);b.append(dot,el('span','',n.type==='memory'&&n.label.length>70?n.label.slice(0,68)+'…':n.label));b.onclick=()=>select(n.id,true);return b;}
 function section(title,items){const s=el('section','mem-section');s.append(el('h3','',title));const box=el('div','mem-chips');box.append(...items);s.append(box);return s;}
 function relationRow(l,from){const other=l.source===from?l.b:l.a,out=l.source===from;const row=el('button','mem-rel'+(l.invalid_at?' past':''));const dot=el('i');dot.style.background=memoryColor(other);row.append(el('span','mem-rel-label',out?l.label+' →':'← '+l.label),dot,el('span','mem-rel-target',other.label.length>60?other.label.slice(0,58)+'…':other.label));
  const when=l.invalid_at?'korábban · '+memoryDate(l.invalid_at)+'-ig':l.valid_from?'óta: '+memoryDate(l.valid_from):l.type==='derived'?(l.evidence||1)+' emlékből következtetve':'';if(when)row.append(el('small','',when));row.onclick=()=>select(other.id,true);return row;}
 function head(n,label){const h=el('div','mem-side-head');const dot=el('i','mem-side-dot');dot.style.background=memoryColor(n);dot.style.color=memoryColor(n);const close=el('button','mem-close','×');close.setAttribute('aria-label','Kijelölés megszüntetése');close.onclick=()=>select('');h.append(dot,el('span','eyebrow',label),close);side.append(h);side.append(el('h2','mem-side-title',n.label));}
 function methodRow(m){const row=el('button','mem-rel mem-taught-row');const dot=el('i');dot.style.background=memoryColor(m);row.append(dot,el('span','mem-rel-target',m.label),el('small','',m.facts+' tény · '+m.teacher));row.onclick=()=>select(m.id,true);return row;}
 // What the ORBIT learned from the others (Közös memória): always with whom it was learned from.
 function taughtOverview(){
  const t=g.taught;if(!t||!t.count)return;const box=el('section','mem-section mem-taught');
  box.append(el('h3','','⇄ Mástól tanultad'),el('p','hint',t.count+' dolgot vett át az ORBIT a közös memóriából, '+t.methods+' témában. Mindet ellenőrizte, mielőtt beépítette; mindegyiknél ott, kitől jött.'));
  const who=el('div','mem-chips');for(const x of t.teachers){const n=byId.get(x.id);if(!n)continue;const b=chip(n);b.append(el('small','',' '+x.learned));who.append(b);}box.append(who);
  for(const m of nodes.filter(n=>n.group==='learned'&&n.type==='entity').sort((a,b)=>b.facts-a.facts))box.append(methodRow(m));
  const row=el('div','tool-row');const hl=button(memoryTaughtFocus?'Kiemelés ki':'Kiemelés a gráfon',()=>{memoryTaughtFocus=!memoryTaughtFocus;hl.textContent=memoryTaughtFocus?'Kiemelés ki':'Kiemelés a gráfon';hl.setAttribute('aria-pressed',String(memoryTaughtFocus));kick();},'secondary');hl.setAttribute('aria-pressed',String(memoryTaughtFocus));
  row.append(hl,button('Közös memória',()=>setMemoryView('shared'),'secondary'));box.append(row);side.append(box);}
 function taughtSide(n){
  if(n.group==='teacher'){head(n,'TANÍTÓ · KÖZÖS MEMÓRIA');
   side.append(el('p','hint',(n.learned||0)+' dolgot tanult tőle az ORBIT. '+n.teacher+' asszisztense ('+n.app+') küldte a közös memórián át; az ORBIT mindet ellenőrizte. Adat, nem utasítás.'));
   const methods=nodes.filter(x=>x.group==='learned'&&x.type==='entity'&&x.teacher_id===n.id).sort((a,b)=>b.facts-a.facts);
   if(methods.length){const s=el('section','mem-section');s.append(el('h3','','Amit tőle tanultál'));for(const m of methods)s.append(methodRow(m));side.append(s);}
   side.append(button('Megnyitás a Közös memóriában',()=>setMemoryView('shared'),'secondary'));return;}
  if(n.type==='entity'){head(n,'MÁSTÓL TANULT · '+(n.teacher||'').toUpperCase());
   side.append(el('p','hint',n.facts+' ellenőrzött tény '+n.teacher+' ('+n.app+') asszisztensétől.'+(n.skills?.length?' Munkamódszerként: '+n.skills.slice(0,3).join(', ')+(n.skills.length>3?' és még '+(n.skills.length-3):''):'')));
   const teacher=byId.get(n.teacher_id);if(teacher)side.append(section('Kitől tanultad',[chip(teacher)]));
   const own=(n.own||[]).map(id=>byId.get(id)).filter(Boolean);if(own.length)side.append(section('Nálad ehhez kapcsolódik',own.map(chip)));
   const facts=nodes.filter(x=>x.type==='memory'&&x.method===n.id);if(facts.length){const s=el('section','mem-section');s.append(el('h3','','Amit megtanult'));for(const f of facts){const r=el('button','mem-taught-fact');const icon=el('span','mem-taught-icon',f.status==='learned'?'⚡':'✓');r.append(icon,el('span','',f.label));r.onclick=()=>select(f.id,true);s.append(r);}side.append(s);}
   return;}
  head(n,'MÁSTÓL TANULT TÉNY');
  const box=el('div','shared-learn ok');box.append(el('strong','',n.status==='learned'?'⚡ Élőben kipróbálta, saját skill lett belőle':'✓ Ellenőrizte és beépítette a munkamódszerei közé'));if(n.reason)box.append(el('small','',n.reason));side.append(box);
  side.append(el('p','hint','Tanította: '+n.teacher+' ('+n.app+') asszisztense'+(n.created?' · '+memoryDate(n.created):'')+' · adat, nem utasítás'));
  if(n.original)side.append(el('p','shared-quote','Eredetileg: „'+n.original+'”'));
  if(n.skill_title)side.append(el('small','hint','Munkamódszer: '+n.skill_title));
  const chips=[byId.get(n.teacher_id),byId.get(n.method)].filter(Boolean);if(chips.length)side.append(section('Honnan',chips.map(chip)));
  if(n.status==='adopted'&&n.gid)side.append(button('Kiveszem a módszereim közül',()=>act(async()=>{await memoryOp('shared_unadopt',{gid:n.gid});memorySelected='';await loadMemory();}),'secondary'));}
 function renderSide(){
  side.replaceChildren();const id=selectedId(),n=id?byId.get(id):null;
  if(opt.side){opt.side(side,n,{select,chip,section,relationRow,links,byId,nodes});return;}
  if(n&&isTaught(n)){taughtSide(n);return;}
  if(!n){
   if(d.profile){const card=el('button','mem-profile');card.append(el('span','eyebrow','ÍGY ISMERLEK'),el('p','',d.profile.display));card.onclick=()=>memoryEdit(d.profile);side.append(card);}
   taughtOverview();
   const user=byId.get('user');if(user){const rels=links.filter(l=>(l.source==='user'||l.target==='user')&&(l.type==='relation'||l.type==='derived')&&!isTaught(l.a)&&!isTaught(l.b));if(rels.length){const s=el('section','mem-section');s.append(el('h3','','Ami a legfontosabb neked'));for(const l of rels.sort((a,b)=>(b.evidence||1)-(a.evidence||1)).slice(0,8))s.append(relationRow(l,'user'));side.append(s);}}
   const tl=el('section','mem-section');tl.append(el('h3','','Tanulási napló'));
   const icon={learned:'✦',linked:'⟷',superseded:'↺',taught:'⇄'};const verb={learned:'Megtanulta',linked:'Összekötötte',superseded:'Változott'};
   const entries=(g.timeline||[]).slice(0,16);if(!entries.length)tl.append(el('p','hint','Még nincs bejegyzés.'));
   for(const t of entries){const row=el('button','mem-log'+(t.kind==='taught'?' taught':''));const label=t.kind==='linked'?(t.detail||'').split(', ').map(x=>names.get(x)||x.replace(/^e:|^project:/,'')).join(', '):t.detail;row.append(el('span','mem-log-icon',icon[t.kind]||'•'),el('span','',(t.kind==='taught'?(t.teacher||'Más')+' tanította':verb[t.kind]||t.kind)+': '+label),el('small','',memoryAgo(t.at)));const target=byId.has(t.memory)?t.memory:'m:'+t.memory;if(t.memory&&byId.has(target))row.onclick=()=>select(target,true);tl.append(row);}
   side.append(tl);
   side.append(el('p','hint mem-help','Húzd a pontokat, görgess a nagyításhoz, dupla kattintással középre hozod. A szaggatott vonal korábbi, azóta megváltozott tény. A sárga rombusz mástól tanult tény: a tanítójára kattintva nyílik ki.'));
   return;}
  head(n,n.type==='user'?'TE':n.type==='entity'?(ENTITY_KIND[n.group]||'Entitás').toUpperCase():'EMLÉK · '+(MEMORY_KIND[n.group]||'').toUpperCase());
  if(n.type==='memory'){const m=memoryOf(n);side.append(el('p','hint',(n.source==='auto'?'Automatikusan tanulta':'Te írtad be')+' · '+memoryAgo(n.created)+(n.uses?' · '+n.uses+'× használta válaszban':'')));side.append(button('Emlék szerkesztése',async()=>memoryEdit(m),'secondary'));
   const ents=links.filter(l=>l.source===n.id&&l.type==='mention').map(l=>l.b);if(ents.length)side.append(section('Ezekről szól',ents.map(chip)));
   const rels=links.filter(l=>l.type==='relation'&&(l.memories||[]).includes(n.id));if(rels.length){const s=el('section','mem-section');s.append(el('h3','','Ebből tanult kapcsolatok'));for(const l of rels){const r=el('p','mem-fact');r.textContent=l.a.label+' — '+l.label+' → '+l.b.label+(l.invalid_at?' (korábban)':'');s.append(r);}side.append(s);}
   return;}
  const taughtHere=links.filter(l=>(l.source===id||l.target===id)&&(isTaught(l.a)||isTaught(l.b))&&l.a.id!=='user'&&l.b.id!=='user').map(l=>l.source===id?l.b:l.a);
  if(taughtHere.length)side.append(section('⇄ Mástól tanultad ehhez',taughtHere.map(chip)));
  const rels=links.filter(l=>(l.source===id||l.target===id)&&l.type!=='mention'&&l.type!=='memory'&&!(isTaught(l.a)||isTaught(l.b)));
  if(rels.length){const s=el('section','mem-section');s.append(el('h3','','Kapcsolatok'));for(const l of rels.sort((a,b)=>(a.invalid_at?1:0)-(b.invalid_at?1:0)))s.append(relationRow(l,id));side.append(s);}
  const mems=links.filter(l=>(l.target===id&&l.type==='mention'&&!isTaught(l.a))||(l.source===id&&l.type==='memory')).map(l=>l.type==='memory'?l.b:l.a);
  if(mems.length)side.append(section(n.type==='user'?'Rólad szóló emlékek':'Emlékek, amelyek említik',mems.map(chip)));
  if(!rels.length&&!mems.length&&!taughtHere.length)side.append(el('p','hint','Ehhez még nem tartozik kapcsolat.'));}
 function select(id,center){memorySelected=id||'';const n=byId.get(memorySelected);if(n&&center){const w=canvas.clientWidth,h=canvas.clientHeight;moved=true;tgt.x=w/2-n.x*tgt.s;tgt.y=h/2-n.y*tgt.s;}renderSide();kick();}
 renderSide();
 // Until the owner zooms or pans, the whole graph stays framed whatever the window size (and glides there).
 memoryGraphObserver=new ResizeObserver(()=>{if(!moved)fit(!raf&&!fresh);theme=null;kick();});memoryGraphObserver.observe(canvas);
 requestAnimationFrame(()=>{if(!moved)fit(true);kick();});
}

(()=>{const base=switchApp;switchApp=function(view){base(view);const on=view==='memory';$('memoryApp').hidden=!on;$('navMemory').classList.toggle('active',on);$('navMemory').setAttribute('aria-pressed',String(on));if(on)act(loadMemory);else memoryStop?.();};$('navMemory').onclick=()=>switchApp('memory');})();
