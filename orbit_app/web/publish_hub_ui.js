/* Publikálás-központ. Everything ORBIT has made (renders, Szimgyár simulations, generated clips) on one page.
   Three tabs: Videók (by type, one detail panel with a row per channel), Ütemterv (per-channel schedule
   and a proposal the owner confirms), Fiókok (connections). The project's own review list stays as a small fourth tab.
   A function scope: a function declared in a bare block would replace the app's global of that name. */
(()=>{
 const FILTER_KEY='orbitPublishingFilters:v1';
 function readFilters(){try{return JSON.parse(localStorage.getItem(FILTER_KEY)||'{}')||{};}catch{return {};}}
 const savedFilters=readFilters();
 let projectFilter=typeof savedFilters.project==='string'?savedFilters.project:'all';
 function saveFilters(){try{localStorage.setItem(FILTER_KEY,JSON.stringify({project:projectFilter,type:typeFilter,state:stateFilter,sort:sortBy,format:formatFilter}));}catch{}}
 let H=null,tab='videos',picked=null,typeFilter=typeof savedFilters.type==='string'?savedFilters.type:'all',stateFilter=['new','scheduled','active','published','failed','archive'].includes(savedFilters.state)?savedFilters.state:'new',sel={},drafts={},textTab='',opts={privacy:'public',kids:false},busy=false,sig='';
 let covers={},coverBusy=false,sortBy=savedFilters.sort==='score'?'score':'new';
 // 24 Nov (owner): Shorts and long-form separately; `short` = vertical and at most 180 s (publish_hub.facts)
 let formatFilter=['short','long'].includes(savedFilters.format)?savedFilters.format:'all';
 const matchesFormat=v=>formatFilter==='all'||(formatFilter==='short'?v.short===true:v.short===false);
 const scoreClass=n=>n>=70?'high':n>=50?'mid':'low';
 const badge=(n,big)=>{const b=el('span','hub-score '+scoreClass(n)+(big?' big':''),String(n));b.title='Szerkesztési prioritás (0–100), a rendelkezésre álló jelek alapján. Nem megtekintési vagy viralitási előrejelzés.';return b;};
 const op=async(name,args={})=>(await call('project_app',{op:name,args})).result;
 const STATE={new:'Vár a közzétételre',scheduled:'Ütemezve',active:'Folyamatban',published:'Kint van',failed:'Hiba'};
 const POST={queued:'Sorban áll',uploading:'Feltöltés…',scheduled:'Ütemezve',published:'Kint van',removed:'Eltűnt a csatornáról',failed:'Hiba',cancelled:'Visszavonva'};
 const ICON={youtube:'▶',instagram:'◎',facebook:'ƒ',tiktok:'♪'};
 const PLAT={youtube:'YouTube',instagram:'Instagram',facebook:'Facebook',tiktok:'TikTok'};
 const STATUS={connected:'Csatlakoztatva',waiting:'Bejelentkezésre vár…',expired:'Lejárt, újra kell csatlakoztatni',new:'Nincs csatlakoztatva'};
 const when=t=>t?new Date(t*1000).toLocaleString('hu-HU',{month:'short',day:'numeric',weekday:'short',hour:'2-digit',minute:'2-digit'}):'';
 const localInput=t=>{const d=new Date(t*1000),p=n=>String(n).padStart(2,'0');return d.getFullYear()+'-'+p(d.getMonth()+1)+'-'+p(d.getDate())+'T'+p(d.getHours())+':'+p(d.getMinutes());};
 const app=()=>$('publicationApp');
 const typing=()=>{const a=document.activeElement;return !!a&&$('hubBody')?.contains(a)&&/^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName);};
 const typeOf=id=>H.types.find(t=>t.id===id)||{label:'Egyéb',icon:'▫'};
 const ACTIVE=['queued','uploading','scheduled','published','removed'];

 function mount(){
  if($('hubBody'))return;
  const legacy=el('div','hub-legacy');legacy.id='hubLegacy';legacy.append(...app().children);
  const head=el('div','hub-head'),title=el('div');
  title.append(el('span','eyebrow','MINDEN ELKÉSZÜLT VIDEÓ / MINDEN CSATORNA'),el('h1','','Publikálás'),el('p','hint','Itt van minden, amit az ORBIT csinált. Válaszd ki a videót, jelöld be a csatornákat, add meg mikor menjen ki. Csak az kerül ki, amit te elindítasz vagy ütemezel.'));
  const tabs=el('div','publication-tabs');tabs.id='hubTabs';head.append(title);
  const body=el('div','hub-body');body.id='hubBody';
  app().append(head,tabs,body,legacy);
 }

 async function load(force){
  if(currentApp!=='publishing'||busy||tab==='project')return;
  busy=true;const requestedProject=projectFilter;let stale=false;
  try{const d=await op('publish_snapshot',{video_project:requestedProject==='all'?null:requestedProject});if(requestedProject!==projectFilter){stale=true;return;}const s=JSON.stringify([d.counts,d.accounts,d.videos.map(v=>[v.id,v.state,v.posts,v.hidden,v.thumbs,v.thumb,v.score,v.score_estimate,v.created,v.title,v.quality?.status]),d.calendar,d.guards,d.production,d.projects,d.selected_project]);if(s!==sig||force){sig=s;H=d;if(typeFilter!=='all'&&!d.types.some(t=>t.id===typeFilter)){typeFilter='all';saveFilters();}if(d.selected_project&&d.selected_project!==projectFilter){projectFilter=d.selected_project;saveFilters();}if(!typing()||force)render();}}
  catch(e){H=H||{error:e.message};render();}
  finally{busy=false;if(stale)setTimeout(()=>load(true),0);}
 }

 function render(){
  mount();
  const tabs=$('hubTabs');tabs.replaceChildren();
  const n=H?.counts||{};
  for(const [id,label] of [['videos','Videók'+(n.new?' · '+n.new+' vár':'')],['plan','Ütemterv'+(n.scheduled?' · '+n.scheduled:'')],['accounts','Fiókok'+(H?.accounts?' · '+H.accounts.length:'')],]){
   const b=el('button',tab===id?'selected':'',label);b.setAttribute('aria-pressed',String(tab===id));b.onclick=()=>{tab=id;render();if(id==='project'){publicationDetailKey='';loadPublication();}else load(true);};tabs.append(b);}
  $('hubLegacy').hidden=tab!=='project';const body=$('hubBody');body.hidden=tab==='project';
  if(tab==='project')return;
  const scroll=body.scrollTop;body.replaceChildren();
  if(!H){body.append(el('p','hint','Betöltés…'));return;}
  if(H.error){body.append(el('p','error-text',H.error));return;}
  (tab==='accounts'?accountsPage:tab==='plan'?planPage:videosPage)(body);
  body.scrollTop=scroll;
 }

 // ------------------------------------------------ Videók
 const numeric=value=>Number.isFinite(Number(value))?Number(value):0;
 function compareVideos(mode,a,b){
  const date=numeric(b.created)-numeric(a.created);
  if(mode==='score')return numeric(b.score)-numeric(a.score)||numeric(b.score_estimate??b.score)-numeric(a.score_estimate??a.score)||date||String(a.id).localeCompare(String(b.id));
  return date||String(a.id).localeCompare(String(b.id));
 }
 const matchesType=v=>typeFilter==='all'||v.type===typeFilter;
 // Simplified 23 Nov 2026 (owner: [request]): one status line, status tabs instead of four drop-downs,
 // automatic order per tab, multi-select with Archive, a clean-slate button per project and an Archive view.
 const VIEWS=[['new','Vár'],['scheduled','Ütemezve'],['active','Folyamatban'],['published','Kint van'],['failed','Hiba'],['archive','Archív']];
 let chosenIds=new Set(),selecting=false,archiveData=null;
 const SORTS={new:(a,b)=>compareVideos(sortBy,a,b),scheduled:(a,b)=>firstSlot(a)-firstSlot(b),active:(a,b)=>compareVideos('new',a,b),published:(a,b)=>lastDone(b)-lastDone(a),failed:(a,b)=>compareVideos('new',a,b)};
 const firstSlot=v=>Math.min(...v.posts.filter(p=>p.status==='scheduled').map(p=>p.scheduled||Infinity),Infinity);
 const lastDone=v=>Math.max(0,...v.posts.map(p=>p.finished||0));
 const mb=n=>n>=1e9?(n/1e9).toFixed(1)+' GB':Math.round((n||0)/1e6)+' MB';
 function statusLine(body){
  const line=el('div','hub-status');
  if(H.production){const p=H.production;line.append(el('span','','Ma: '+(p.rendered_today||0)+' új · '+(p.verified_today||0)+' ellenőrzött · '+(p.published_today||0)+' kint'+(p.failed_runs?' · ':'')),...(p.failed_runs?[el('span','warn',p.failed_runs+' megállt gyártás')]:[]));}
  const n=(H.accounts||[]).filter(x=>x.auto).length;
  line.append(button('Automatikus ütemezés: '+(n?n+' csatornán BE':'KI')+' →',()=>{tab='plan';render();},'hub-chip'+(n?' on':'')));
  body.append(line);
  for(const g of H.guards||[])if(g.held)body.append(el('p','error-text',g.reason),button('Átnéztem a Studiót · folytatás',()=>act(async()=>{const r=await op('publish_guard_resume',{account:g.account});toast(r.message);await load(true);}),'secondary'));
  if(H.production){const p=H.production;for(const reason of p.configuration_blockers||[])body.append(el('p','error-text',reason));
   if(p.failures?.length){const errors=el('details','hub-why');errors.append(el('summary','','Miért nem készült új videó?'));for(const f of p.failures)errors.append(el('p','hint',f.stage+' · '+f.reason));body.append(errors);}}
 }
 function cleanSlate(){
  const scope=(H.projects||[]).find(p=>p.id===projectFilter);if(!scope)return;
  const box=el('div','hub-connect');
  box.append(el('p','','A(z) '+scope.name+' mind a(z) '+scope.total+' kész videója az Archívba kerül, az ütemezett közzétételeik visszavonódnak. A már kint lévő posztok a platformon maradnak.'),el('p','hint','Az archívból bármikor visszaállíthatod őket. Végleges törlést az Archív fülön, külön megerősítéssel végezhetsz.'));
  box.append(button('Archiválás · új lap',()=>act(async()=>{const r=await op('publish_archive',{project:projectFilter});$('modal').close();toast(r.message);picked=null;archiveData=null;await load(true);})),button('Mégse',()=>$('modal').close(),'secondary'));
  showModal('Új lap: '+scope.name,box);
 }
 function videosPage(body){
  statusLine(body);
  if(!['new','scheduled','active','published','failed','archive'].includes(stateFilter))stateFilter='new';
  const bar=el('div','hub-bar');
  const projectSel=el('select');projectSel.setAttribute('aria-label','Videók projekt szerint');
  options(projectSel,[{value:'all',label:'Minden projekt · '+(H.projects||[]).reduce((n,p)=>n+p.total,0)},...(H.projects||[]).map(p=>({value:p.id,label:p.name+' · '+p.total}))],projectFilter);
  projectSel.onchange=()=>act(async()=>{projectFilter=projectSel.value;typeFilter='all';picked=null;chosenIds.clear();saveFilters();await load(true);});
  const visible=H.videos,shown=visible.filter(matchesFormat);
  const formatSel=el('select');formatSel.setAttribute('aria-label','Formátum');
  options(formatSel,[{value:'all',label:'Short és hosszú · '+visible.length},{value:'short',label:'Csak Shortok · '+visible.filter(v=>v.short===true).length},{value:'long',label:'Csak hosszú videók · '+visible.filter(v=>v.short===false).length}],formatFilter);
  formatSel.onchange=()=>{formatFilter=['short','long'].includes(formatSel.value)?formatSel.value:'all';picked=null;chosenIds.clear();saveFilters();render();};
  const seg=el('div','hub-seg');
  for(const [id,label] of VIEWS){const n=id==='archive'?null:shown.filter(v=>v.state===id).length;if(id==='active'&&!n&&stateFilter!=='active')continue;
   const b=el('button',stateFilter===id?'selected':'',label+(n!=null?' · '+n:''));b.onclick=()=>{stateFilter=id;picked=null;chosenIds.clear();selecting=false;saveFilters();render();if(id==='archive')loadArchive();};seg.append(b);}
  bar.append(projectSel,formatSel,seg);
  if(stateFilter==='new'){
   // 24 Nov (owner): the newest finished videos must be findable; ordering by score alone put a fresh 30-point story under 190 clips
   const sortSel=el('select');sortSel.setAttribute('aria-label','Sorrend');
   options(sortSel,[{value:'new',label:'Legfrissebb elöl'},{value:'score',label:'Legjobb pontszám elöl'}],sortBy);
   sortSel.onchange=()=>{sortBy=sortSel.value==='score'?'score':'new';picked=null;saveFilters();render();};
   bar.append(sortSel);
  }
  if(stateFilter!=='archive'){
   bar.append(button(selecting?'Kijelölés vége':'Kijelölés',()=>{selecting=!selecting;chosenIds.clear();render();},'text-button'));
   if(projectFilter!=='all'&&((H.projects||[]).find(p=>p.id===projectFilter)?.total||0)>0)bar.append(button('Új lap…',()=>cleanSlate(),'text-button'));
  }
  body.append(bar);
  if(stateFilter==='archive'){archivePage(body);return;}
  if(!H.accounts.some(a=>a.status==='connected')){const note=el('div','hub-note');note.append(el('p','','Még nincs csatlakoztatott fiók. Adj hozzá YouTube-, Instagram-, Facebook- vagy TikTok-fiókot, és a videók innen mehetnek ki.'),button('Fiók hozzáadása →',()=>{tab='accounts';render();}));body.append(note);}
  const items=shown.filter(v=>v.state===stateFilter).sort(SORTS[stateFilter]);
  if(selecting){
   const bulk=el('div','hub-bulk');
   const all=el('input');all.type='checkbox';all.checked=items.length>0&&items.every(v=>chosenIds.has(v.id));all.onchange=()=>{items.forEach(v=>all.checked?chosenIds.add(v.id):chosenIds.delete(v.id));render();};
   const lab=el('label','');lab.append(all,document.createTextNode(' Mind ('+items.length+')'));
   const go=button('Archiválás · '+chosenIds.size,()=>act(async()=>{const r=await op('publish_archive',{videos:[...chosenIds]});toast(r.message);chosenIds.clear();selecting=false;picked=null;archiveData=null;await load(true);}),'secondary');go.disabled=!chosenIds.size;
   bulk.append(lab,el('small','hint',chosenIds.size+' kijelölve'),go);body.append(bulk);
  }
  if(!items.some(v=>v.id===picked)){picked=items[0]?.id||null;pick(items[0]);}
  const layout=el('div','hub-layout'),list=el('div','hub-list'),detail=el('div','hub-detail-pane');
  for(const v of items){
   const card=el(selecting?'div':'button','hub-item'+(v.id===picked&&!selecting?' selected':'')+(chosenIds.has(v.id)?' chosen':''));
   if(selecting){const c=el('input');c.type='checkbox';c.checked=chosenIds.has(v.id);c.onclick=e=>e.stopPropagation();c.onchange=()=>{c.checked?chosenIds.add(v.id):chosenIds.delete(v.id);render();};card.append(c);}
   const poster=el('div','hub-poster'+(v.short===false?' wide':''));loadPoster(poster,v);
   const text=el('div','hub-item-text');
   const marks=el('span','hub-marks');for(const p of v.posts)marks.append(el('i','hub-mark '+p.status,ICON[p.platform]||'•'));
   const st=v.hidden&&v.state==='new'?'⏸ Visszatartva · automatikusan nem posztolódik':v.state==='scheduled'?'Ütemezve · '+when(firstSlot(v)):v.state==='published'?'Kint · '+when(lastDone(v)):v.state==='failed'?'Hiba':v.quality&&v.quality.status!=='verified'?'⚠ ellenőrzésre vár':'Kész · '+when(v.created);
   text.append(el('strong','',v.title||v.name),el('small','',v.project_name+(v.duration?' · '+Math.round(v.duration)+' mp':'')),el('small','',st),marks);
   card.append(poster,text,badge(v.score||0));
   card.onclick=()=>{if(selecting){chosenIds.has(v.id)?chosenIds.delete(v.id):chosenIds.add(v.id);render();return;}picked=v.id;pick(v);render();};list.append(card);}
  if(!items.length)list.append(el('p','hint',{new:'Nincs közzétételre váró videó.',scheduled:'Nincs ütemezett videó.',published:'Még nincs kint videó.',failed:'Nincs hibás közzététel.',active:'Nincs folyamatban lévő feltöltés.'}[stateFilter]));
  layout.append(list,detail);body.append(layout);
  const v=items.find(x=>x.id===picked);if(v&&!selecting)detailPage(detail,v);else detail.append(el('div','publication-empty',selecting?'Jelöld ki az archiválandó videókat.':'Válassz egy videót.'));
 }
 async function loadArchive(){try{archiveData=await op('publish_archive_list');}catch(e){archiveData={error:e.message};}if(stateFilter==='archive'&&tab==='videos')render();}
 function archivePage(body){
  body.append(el('p','hint','Az archivált videók nem látszanak sehol, és nem kerülnek ütemezésbe. Visszaállíthatod őket, vagy véglegesen törölheted a fájlokat. A már kint lévő posztok a platformon maradnak.'));
  if(!archiveData){body.append(el('p','hint','Betöltés…'));loadArchive();return;}
  if(archiveData.error){body.append(el('p','error-text',archiveData.error));return;}
  const rows=(archiveData.batches||[]).filter(b=>projectFilter==='all'||b.project===projectFilter);
  if(!rows.length)body.append(el('p','hint','Az archív üres.'));
  const grid=el('div','hub-archive');
  for(const b of rows){
   const card=el('div','hub-archive-card');
   card.append(el('strong','',b.project_name+' · '+b.count+' videó'),el('small','hint','Archiválva: '+when(b.archived)+' · '+mb(b.bytes)),el('small','',b.sample.join(' · ')));
   const act2=el('div','hub-row-actions');
   act2.append(button('Visszaállítás',()=>act(async()=>{const r=await op('publish_archive_restore',{batch:b.batch});toast(r.message);archiveData=null;await load(true);}),'secondary'),button('Végleges törlés…',()=>purgeDialog(b),'text-button danger'));
   card.append(act2);grid.append(card);}
  body.append(grid);
  const hidden=H.videos.filter(v=>v.hidden&&(projectFilter==='all'||v.project===projectFilter));
  if(hidden.length){const d=el('details','hub-why');d.append(el('summary','','Korábban elrejtett videók · '+hidden.length));
   for(const v of hidden){const r=el('div','hub-row-actions');r.append(el('small','',v.title||v.name),button('Vissza a listába',async()=>{await op('publish_hide',{video:v.id,hidden:false});await load(true);},'text-button'));d.append(r);}body.append(d);}
 }
 function purgeDialog(b){
  const box=el('div','hub-connect'),input=el('input');input.placeholder='TÖRLÉS';
  box.append(el('p','','A(z) '+b.project_name+' '+b.count+' archivált videója ('+mb(b.bytes)+') véglegesen törlődik a Macről. Ez nem vonható vissza.'),el('label','hint','A megerősítéshez írd be: TÖRLÉS'),input);
  const go=button('Végleges törlés',()=>act(async()=>{const r=await op('publish_archive_purge',{batch:b.batch,confirm:input.value});$('modal').close();toast(r.message);archiveData=null;await loadArchive();}),'danger');
  go.disabled=true;input.oninput=()=>{go.disabled=input.value.trim().toUpperCase()!=='TÖRLÉS';};
  box.append(go,button('Mégse',()=>$('modal').close(),'secondary'));showModal('Végleges törlés',box);
 }

 function loadPoster(box,v){
  if(covers[v.id+':main']){const i=el('img');i.src=covers[v.id+':main'];box.append(i);return;}
  videoPoster({id:v.id,project:v.project}).then(url=>{if(!url||!box.isConnected)return;const i=el('img');i.src=url;box.append(i);}).catch(()=>{});
 }

 function pick(v){
  textTab='';sel={};
  if(!v)return;
  drafts={};for(const p of Object.keys(v.variants||{}))drafts[p]={...v.variants[p]};
  const routed=new Set(H.routes[v.project]||[]),done=new Set(v.posts.filter(p=>ACTIVE.includes(p.status)).map(p=>p.account));
  for(const a of H.accounts){
   if(a.status==='connected'&&!done.has(a.id)&&(a.types.includes(v.type)||routed.has(a.id))&&(a.platform==='youtube'||v.short!==false)){sel[a.id]={on:true,mode:'next',at:null,custom:''};}}
  opts={privacy:'public',kids:!!v.made_for_kids,accept:false};
  if(v.thumbs&&!covers[v.id])fetchCovers(v);
  fillSlots(v);
 }

 async function fillSlots(v){
  let after=0;
  for(const a of H.accounts){const s=sel[a.id];if(!s||!s.on||s.mode!=='next')continue;
   try{const r=await op('publish_next_slot',{account:a.id,after});s.at=r.when;after=r.when+7200;}catch(e){s.at=null;}}
  if(picked===v.id&&!typing())render();
 }

 async function fetchCovers(v){
  try{const r=await op('publish_thumb_get',{video:v.id});covers[v.id]=r.thumbs;if(r.thumbs[v.thumb])covers[v.id+':main']=r.thumbs[v.thumb];if(picked===v.id&&!typing())render();}catch(e){}
 }

 function currentTitle(v){const t=(drafts.youtube&&drafts.youtube.title)||(drafts[textTab]&&drafts[textTab].title)||v.title||'';return t;}
 // The cover text follows an edited title: a video that already has covers gets new ones as soon as the title field is left.
 async function regenCovers(v){
  if(coverBusy||!(v.thumbs>0))return;
  coverBusy=true;toast('A borítóképek az új címhez készülnek…');
  try{const r=await op('publish_thumbs',{video:v.id,hook:v.hook,title:currentTitle(v)});toast(r.message);}catch(e){toast(String(e&&e.message||e));}finally{coverBusy=false;}
  delete covers[v.id];delete covers[v.id+':main'];await load(true);await fetchCovers(v);
 }

 // Automatic scheduling: off until the owner switches it on; then the best-scored checked video always takes a channel's next free slot.
 function autoBar(){
  const a=H.auto||{min_score:55},n=(H.accounts||[]).filter(x=>x.auto).length,box=el('div','hub-auto'+(n?' on':''));
  const left=el('div');left.append(el('b','','Automatikus ütemezés: '+(n?n+' csatornán BE':'ki')),el('small','hint',n?'A legjobb pontszámú, ellenőrzött videó kerül a bekapcsolt csatornák következő üres időpontjába. Csak '+a.min_score+' pont fölötti megy.':'Ki van kapcsolva: semmi nem ütemeződik magától. Csatornánként kapcsolhatod be az Ütemterv oldalon.'));
  const right=el('div','hub-auto-ctl');
  const min=el('input');min.type='number';min.min=0;min.max=100;min.value=a.min_score;min.title='Legalacsonyabb pontszám, ami még mehet';min.onchange=()=>act(async()=>{await op('publish_auto',{min_score:Number(min.value)});await load(true);});
  right.append(el('small','','min. pont'),min,button('Csatornák beállítása →',()=>{tab='plan';render();},'secondary'));
  box.append(left,right);return box;
 }

 async function musicDialog(){
  const r=await op('publish_music_catalog'),body=el('div','hub-connect'),list=el('div'),rows=[];let serial=0;
  body.append(el('p','hint','Importáld a zenefájlt a Clip Farm projektbe, majd add meg itt. A jelenethez illő szám halkan szól, a beszéd automatikusan lehalkítja. Csak exportáláshoz használható fájlt adj hozzá.'),list);
  const moods=[['action','Akció'],['tension','Feszültség'],['comedy','Humor'],['cruising','Autózás'],['nightlife','Éjszakai élet'],['emotional','Érzelmes'],['discovery','Felfedezés']];
  function add(t={}){
   const card=el('div','hub-more'),fields={};
   for(const [key,label,initial] of [['title','Szám címe',''],['artist','Előadó',''],['file','Projektbeli fájl (például music/szam.wav)',''],['official_source','Hivatalos Rockstar-forrás',r.official_source],['cue_seconds','Zenei kezdőpont, másodpercben',0]]){
    const input=el('input');input.value=t[key]??initial;input.type=key==='cue_seconds'?'number':'text';if(key==='cue_seconds'){input.min=0;input.max=3600;input.step=.1;}fields[key]=input;const labelEl=el('label','',label);labelEl.append(input);card.append(labelEl);
   }
   const chosen=new Set(t.moods||[]),moodBox=el('div','hub-targets');
   for(const [key,label] of moods){const b=button(label,()=>{chosen.has(key)?chosen.delete(key):chosen.add(key);b.classList.toggle('on');},'hub-target'+(chosen.has(key)?' on':''));moodBox.append(b);}card.append(el('p','hint','Milyen jelenethez illik?'),moodBox);
   const checks={};for(const [key,label] of [['instrumental','Instrumentális'],['gta6_confirmed','A szám hivatalosan igazolt GTA VI-zene'],['export_allowed','A zenefájlt felhasználhatom az exportált videóban']]){const c=el('input');c.type='checkbox';c.checked=t[key]===true;checks[key]=c;const l=el('label','',label);l.prepend(c);card.append(l);}
   const row={card,fields,chosen,checks,id:t.id||'track-'+Date.now().toString(36)+'-'+serial++};rows.push(row);card.append(button('Eltávolítás a zenetárból',()=>{rows.splice(rows.indexOf(row),1);card.remove();},'text-button'));list.append(card);
  }
  for(const t of r.catalog.tracks||[])add(t);
  body.append(button('+ Zene hozzáadása',()=>add(),'secondary'),button('Zenetár mentése',()=>act(async()=>{const tracks=rows.map(x=>{const t={id:x.id,moods:[...x.chosen]};for(const [k,v] of Object.entries(x.fields))t[k]=k==='cue_seconds'?Number(v.value):v.value.trim();for(const [k,v] of Object.entries(x.checks))t[k]=v.checked;return t;});const saved=await op('publish_music_save',{catalog:{tracks}});toast(saved.message);$('modal').close();})),button('Bezárás',()=>$('modal').close(),'secondary'));
  showModal('GTA VI zenetár · '+r.available+' szám',body);
 }

 function scoreCard(v){
  const box=el('details','hub-scorecard');box.open=false;
  const sum=el('summary');sum.append(badge(v.score||0,true),el('span','','Pontszám · '+(v.score_basis||'')));box.append(sum);
  if(v.score_limited)box.append(el('p','hint','A becslés '+numeric(v.score_estimate)+' pont, az ellenőrzés miatt a publikálási pontszám '+numeric(v.score)+'. A becslés önmagában nem engedélyez feltöltést.'));
  for(const p of v.score_parts||[]){const r=el('div','hub-part');const bar=el('i');bar.style.width=Math.round(100*p.got/p.max)+'%';const track=el('span','hub-bar-track');track.append(bar);r.append(el('b','',p.label),track,el('small','',p.got+' / '+p.max+' · '+p.note));box.append(r);}
  box.append(el('p','hint','A pontszám becslés, nem mért eredmény: a streamer chatjének reakciója, a formátum, a kép, a cím és az ellenőrző döntése alapján. 40 pont alatt egy videó nem kerül automatikus ütemezésbe.'));
  return box;
 }

 function detailPage(box,v){
  const T=typeOf(v.type);
  const head=el('div','hub-detail-head');
  head.append(el('span','hub-badge',T.icon+' '+T.label),...(v.hidden?[el('span','hub-badge warn','⏸ Visszatartva: az automatikus posztolás kihagyja'),button('Kiengedés',()=>act(async()=>{await op('publish_hide',{video:v.id,hidden:false});await load(true);}),'text-button')]:[]),...(v.quality&&v.quality.status!=='verified'?[el('span','hub-badge warn','⚠ '+({needs_revision:'Javításra szorul a történet',invalid_review:'Az ellenőrzés nem értelmezhető',not_checked:'Nem ellenőrzött történet',not_verified:'Nem ellenőrzött történet'}[v.quality.status]||'Nem ellenőrzött')+(v.quality.note?' · '+v.quality.note:''))]:[]),el('span','hub-badge '+(v.short===false?'long':'short'),v.short===false?'Hosszú videó':v.short?'Short / Reel':'—'),el('small','',v.project_name+(v.duration?' · '+Math.round(v.duration)+' mp':'')));
  const media=el('div','publication-media'),video=el('video');video.controls=true;video.preload='metadata';video.setAttribute('playsinline','');media.append(video);
  const wait=el('p','hint','Előnézet betöltése…');media.append(wait);
  playableMedia({id:v.id,project:v.project}).then(url=>{if(!video.isConnected)return;video.src=url;video.load();wait.remove();}).catch(()=>{if(video.isConnected)wait.textContent='Az előnézet nem tölthető be.';});
  const side=el('div','hub-side');side.append(media);
  // Cover images (the text follows the title as edited below), folded away: most Shorts never need them
  const cov=el('details','hub-covers');cov.append(el('summary','','Borítókép'+((covers[v.id]||[]).length?' · '+(covers[v.id]||[]).length:'')));
  const row=el('div','hub-cover-row');
  const imgs=covers[v.id]||[];
  imgs.forEach((src,i)=>{const b=el('button','hub-cover'+(i===v.thumb?' on':''));const im=el('img');im.src=src;b.append(im);b.onclick=()=>act(async()=>{await op('publish_thumb_pick',{video:v.id,index:i});delete covers[v.id+':main'];await load(true);fetchCovers({...v,thumb:i});});row.append(b);});
  cov.append(row);
  cov.append(button(imgs.length?'↻ Új borítóképek':'✦ Borítóképek készítése',()=>act(async()=>{coverBusy=true;toast('A borítóképek készülnek…');try{const r=await op('publish_thumbs',{video:v.id,hook:v.hook,title:currentTitle(v)});toast(r.message);}finally{coverBusy=false;}delete covers[v.id];await load(true);v.thumbs=3;await fetchCovers(v);}),'secondary'));
  if(imgs.length)cov.append(button('Megnyitás Finderben',()=>op('publish_thumb_open',{video:v.id}),'text-button'));
  cov.append(el('p','hint',v.short===false?'A YouTube-videóhoz feltöltéskor a kiválasztott kép kerül borítónak.':'Shortnál a YouTube a saját képkockát használja; Instagramon és TikTokon az appban választhatsz borítót, ehhez a kép Finderből elérhető.'));
  const form=el('div','hub-form');
  form.append(head,el('h2','',v.title||v.name));
  if(v.short===false)form.append(el('p','hint','Fekvő vagy 3 percnél hosszabb videó: csak YouTube-ra tehető ki.'));
  // One row per channel
  const chans=el('div','hub-channels');chans.append(el('label','','Csatornák'));
  const byAcc={};for(const p of v.posts)(byAcc[p.account||'x']=byAcc[p.account||'x']||[]).push(p);
  if(!H.accounts.length)chans.append(el('p','hint','Előbb adj hozzá fiókot a Fiókok lapon.'));
  for(const a of H.accounts){
   const mine=(byAcc[a.id]||[]).slice(-1)[0],r=el('div','hub-chan');
   const name=el('div','hub-chan-name');name.append(el('span','hub-icon',ICON[a.platform]||'•'),el('b','',a.label),el('small','',PLAT[a.platform]));
   r.append(name);
   const state=el('div','hub-chan-state');
   if(mine&&ACTIVE.includes(mine.status)){
    r.classList.add('is-'+mine.status);
    state.append(el('span','hub-pill '+mine.status,POST[mine.status]+(mine.status==='scheduled'?' · '+when(mine.scheduled):mine.finished?' · '+when(mine.finished):'')));
    if(mine.url&&!mine.legacy)state.append(button('Megnyitás',()=>op('publish_open',{id:mine.id}),'text-button'));
    if(mine.status==='published'&&mine.cover&&mine.cover!=='ok')state.append(el('small','error-text','Borítókép: '+mine.cover));
    if(!mine.legacy&&mine.status==='scheduled'){
     const t=el('input');t.type='datetime-local';t.value=localInput(mine.scheduled);t.onchange=()=>act(async()=>{const r2=await op('publish_reschedule',{id:mine.id,when:Math.round(new Date(t.value).getTime()/1000)});toast(r2.message);await load(true);});t.title='Időpont módosítása';state.append(t);}
    if(!mine.legacy&&mine.status==='scheduled')state.append(button('▶ Közzététel most',()=>act(async()=>{const r3=await op('publish_now',{id:mine.id});toast(r3.message);await load(true);}),'secondary'));
    if(!mine.legacy&&(mine.status==='scheduled'||mine.status==='queued'))state.append(button('Visszavonás',async()=>{await op('publish_cancel',{id:mine.id});await load(true);},'text-button'));
   }else if(a.status!=='connected'||(a.platform!=='youtube'&&v.short===false)){
    r.classList.add('off');state.append(el('small','',a.status!=='connected'?STATUS[a.status]:'Ide csak álló, rövid videó mehet'));
   }else{
    if(mine&&(mine.status==='failed'||mine.status==='cancelled')){
     state.append(el('span','hub-pill failed',POST[mine.status]));if(mine.error)state.append(el('small','error-text',mine.error));
     const chk=el('input');chk.type='checkbox';const lab=el('label','hint');lab.append(chk,document.createTextNode(' Ellenőriztem: nincs fent.'));
     state.append(lab,button('↻ Újra',async()=>{const r2=await op('publish_retry',{id:mine.id,confirmed_absent:chk.checked});toast(r2.message);await load(true);},'text-button'));
    }
    const s=sel[a.id]||(sel[a.id]={on:false,mode:'next',at:null,custom:''});
    const on=el('input');on.type='checkbox';on.checked=s.on;on.onchange=()=>{s.on=on.checked;if(s.on&&s.mode==='next'&&!s.at)fillSlots(v);render();};
    r.prepend(on);
    if(s.on){
     const t=el('input');t.type='datetime-local';t.value=s.mode==='custom'?s.custom:(s.at?localInput(s.at):'');
     t.title='Ütemezett időpont. Alapból a csatorna következő szabad helye.';
     t.onchange=()=>{s.mode='custom';s.custom=t.value;};
     state.append(el('small','','Ütemezés:'),t);
    }else state.append(el('small','','Nem megy ide'));
   }
   r.append(state);chans.append(r);}
  form.append(chans);
  // Text per platform
  const chosen=H.accounts.filter(a=>sel[a.id]?.on);
  const plats=[...new Set(chosen.map(a=>a.platform))];
  if(plats.length){
   if(!plats.includes(textTab))textTab=plats[0];
   const tt=el('div','hub-texttabs');tt.append(el('label','','Szöveg'));
   for(const p of plats){const b=el('button','hub-filter'+(textTab===p?' selected':''),(ICON[p]||'')+' '+PLAT[p]);b.onclick=()=>{textTab=p;render();};tt.append(b);}
   form.append(tt);
   const d=drafts[textTab]=drafts[textTab]||{title:v.title||'',caption:v.caption||''};
   const text=(label,key,rows,max)=>{const w=el('div'),l=el('label','hint',label),i=el(rows?'textarea':'input');if(rows)i.rows=rows;i.maxLength=max;i.value=d[key];i.oninput=()=>{d[key]=i.value;};if(key==='title')i.onchange=()=>regenCovers(v);w.append(l,i);return w;};
   if(textTab==='youtube')form.append(text('Cím','title',0,100));
   form.append(text(textTab==='youtube'?'Leírás és hashtagek':'Felirat és hashtagek','caption',5,2200));
   form.append(button('↺ Az ORBIT javaslata',()=>{drafts[textTab]={...v.variants[textTab]};render();},'text-button'));
  }
  form.append(scoreCard(v),cov);
  const more=el('details','hub-more');more.append(el('summary','','További beállítások'));
  const priv=el('select');options(priv,[{value:'public',label:'Nyilvános'},{value:'unlisted',label:'Nem listázott / csak ismerősök'},{value:'private',label:'Privát'}],opts.privacy);priv.onchange=()=>{opts.privacy=priv.value;};
  const kids=el('select');options(kids,[{value:'no',label:'Nem gyermekeknek készült'},{value:'yes',label:'Gyermekeknek készült'}],opts.kids?'yes':'no');kids.onchange=()=>{opts.kids=kids.value==='yes';};
  const r2=el('div','hub-row');for(const [l,n] of [['Láthatóság',priv],['Célközönség',kids]]){const c=el('div');c.append(el('label','',l),n);r2.append(c);}more.append(r2);form.append(more);
  const unverified=v.quality&&v.quality.status!=='verified';
  if(unverified&&v.quality.blocking){form.append(el('p','hint','A publikálás blokkolva: '+v.quality.note),button('Új végellenőrzés',()=>act(async()=>{const r=await op('publish_quality_recheck',{video:v.id});toast(r.message);await load(true);}), 'secondary'));}
  else if(unverified){if(v.quality.recheck)form.append(button('Vizuális végellenőrzés',()=>act(async()=>{const r=await op('publish_quality_recheck',{video:v.id});toast(r.message);await load(true);}),'secondary'));const lab=el('label','hint'),chk=el('input');chk.type='checkbox';chk.checked=!!opts.accept;chk.onchange=()=>{opts.accept=chk.checked;render();};lab.append(chk,document.createTextNode(' Átnéztem a videót, vállalom, hogy a történet nem ellenőrzött.'));form.append(lab);}
  // Two plain actions: post now, or schedule (each channel's time is set in its row above).
  const send=async(now)=>{
   const plan=chosen.map(a=>{const s=sel[a.id],d2=drafts[a.platform]||{};
    let at=null;if(!now){if(s.mode==='custom'){at=Math.round(new Date(s.custom).getTime()/1000);if(!at)throw new Error('Adj meg időpontot.');}else{if(!s.at)throw new Error('Az időpont még töltődik, próbáld újra.');at=s.at;}}
    return {account:a.id,when:at,title:d2.title??v.title,caption:d2.caption??v.caption};});
   const r=await op('publish_post',{video:v.id,plan,privacy:opts.privacy,made_for_kids:opts.kids,accept_unverified:!!opts.accept});
   toast(r.message);await load(true);};
  const bar=el('div','hub-actions');bar.style.cssText='display:flex;gap:10px;flex-wrap:wrap;margin-top:12px';
  const nowBtn=button(chosen.length?'▶ Közzététel most · '+chosen.length+' csatorna':'Jelölj ki legalább egy csatornát',()=>act(()=>send(true)));
  const laterBtn=button(chosen.length?'🕒 Ütemezés · '+chosen.length+' csatorna':'Ütemezés',()=>act(()=>send(false)),'secondary');
  nowBtn.disabled=laterBtn.disabled=!chosen.length||(unverified&&(v.quality.blocking||!opts.accept));
  bar.append(nowBtn,laterBtn);form.insertBefore(bar,chans);
  const foot=el('div','hub-foot');
  foot.append(button('Archiválás',()=>act(async()=>{const r=await op('publish_archive',{videos:[v.id]});toast(r.message);picked=null;archiveData=null;await load(true);}),'text-button'),button('Megnyitás a Macen',()=>call('open_artifact',{id:v.id,requestProject:v.project}),'text-button'));
  form.append(foot);
  box.append(side,form);
 }

 // ------------------------------------------------ Ütemterv
 // ------------------------------------------------ Ütemterv: one simple card per channel
 const pad=n=>String(n).padStart(2,'0');
 const parseTimes=t=>[...new Set(String(t).split(/[,;\s]+/).map(x=>{const m=/^(\d{1,2})[:.](\d{2})$/.exec(x.trim());return m&&+m[1]<=23&&+m[2]<=59?pad(m[1])+':'+m[2]:null;}).filter(Boolean))].sort();
 const everyTimes=(hours,from,to)=>{const out=[];let t=+from.slice(0,2)*60+ +from.slice(3),stop=+to.slice(0,2)*60+ +to.slice(3);const step=Math.round(hours*60);while(step>=30&&t<=stop&&out.length<48){out.push(pad(Math.floor(t/60))+':'+pad(t%60));t+=step;}return out;};
 const rhythm=slots=>{if(slots.length===1)return 'naponta egyszer, '+slots[0];const m=slots.map(x=>+x.slice(0,2)*60+ +x.slice(3));const d=m.slice(1).map((x,i)=>x-m[i]);if(d.every(x=>x===d[0])&&d[0]>=30&&d[0]*slots.length>=1440-d[0])return d[0]===60?'óránként':d[0]%60===0?d[0]/60+' óránként':d[0]+' percenként';return slots.length+' időpont naponta';};
 function planPage(body){
  body.append(autoBar());
  for(const g of H.guards||[]){if(g.held){body.append(el('p','error-text',g.reason),button('Átnéztem a Studiót · folytatás',()=>act(async()=>{const r=await op('publish_guard_resume',{account:g.account});toast(r.message);await load(true);}),'secondary'));}}
  const lanes=el('div','hub-lanes');
  for(const a of H.accounts){
   const lane=el('section','hub-lane');
   const head=el('div','hub-lane-head');head.append(el('span','hub-icon',ICON[a.platform]||'•'),el('b','',a.label),el('small','',PLAT[a.platform]+(a.status==='connected'?'':' · '+STATUS[a.status])));
   if(a.status==='connected'){
    const sw=el('label','ap-hub-switch');const cb=el('input');cb.type='checkbox';cb.checked=!!a.auto;
    cb.onchange=()=>act(async()=>{const r=await op('publish_auto',{enabled:cb.checked,account:a.id});toast(cb.checked?'Be: ide magától ütemezi a legjobb videókat.':'Ki: ide nem ütemez magától.');await load(true);});
    sw.append(cb,el('span','','Automatikus'));sw.title='Be: a legjobb pontszámú videó magától a következő üres időpontra kerül.';head.append(sw);
    const bw=el('label','ap-hub-switch');const bb=el('input');bb.type='checkbox';bb.checked=a.best!==false;
    bb.onchange=()=>act(async()=>{const r=await op('publish_best',{account:a.id,enabled:bb.checked});toast(r.message);await load(true);});
    bw.append(bb,el('span','','Mindig a legjobb'));bw.title='Be: ha a kiküldés előtt jön egy jobb pontszámú videó, az ütemezett gyengébbet kicseréli rá (a kiküldés előtt 30 percig). A kézzel ütemezett posztokhoz nem nyúl.';head.append(bw);}
   lane.append(head);
   lane.append(el('p','hub-rhythm','🕒 Legfeljebb '+a.per_day+' videó/nap · '+(a.scheduling_mode==='intelligent'?'automatikusan választott időpontok':rhythm(a.slots))));
   if(a.timing){lane.append(el('p','hint',a.timing.basis));if(a.timing.status==='collecting')lane.append(el('small','hint','Időzítési minta: '+a.timing.samples+'/'+a.timing.required_samples+' videó, '+a.timing.days+'/'+a.timing.required_days+' nap.'));}
   if(a.status==='connected')lane.append(el('p','hint',(a.best!==false?'Mindig a legjobb: ha jön jobb pontszámú videó, kicseréli az ütemezettet a kiküldés előtt 30 percig. ':'Mindig a legjobb ki van kapcsolva: az ütemezett videók maradnak. ')+'A kézzel ütemezett posztokhoz nem nyúl.'));
   const chips=el('div','hub-slotchips');for(const t of a.slots)chips.append(el('span','hub-slotchip',t));lane.append(chips);
   const row=el('div','hub-row');row.append(button('Napi videószám',()=>planDialog(a),'secondary'));
   if(a.status==='connected'&&!a.auto)row.append(button('✦ Kitöltés a legjobb videókkal',()=>act(async()=>{const r=await op('publish_plan_fill',{account:a.id});toast(r.message,!r.done);await load(true);})));
   lane.append(row);
   if(a.status==='connected'){
    lane.append(el('h4','','Következő kiküldések'));
    for(const u of a.upcoming||[]){
     const r=el('div','hub-up '+u.status);r.append(el('span','hub-cal-time',when(u.when)));
     if(u.post){r.append(el('span','hub-cal-title',u.title||'videó'),u.score!=null?badge(u.score):el('span'),el('small','',POST[u.status]||u.status));
      if(u.status==='scheduled')r.append(button('▶ Most',()=>act(async()=>{const x=await op('publish_now',{id:u.post});toast(x.message);await load(true);}),'secondary'),button('✕',async()=>{await op('publish_cancel',{id:u.post});await load(true);},'text-button'));}
     else r.append(el('span','hub-cal-title hint',a.auto?'üres: nincs elég jó videó, jön amint lesz':'üres hely'));
     lane.append(r);}
    if(!(a.upcoming||[]).length)lane.append(el('p','hint','Nincs szabad időpont a következő napokban.'));}
   lanes.append(lane);}
  if(!H.accounts.length)lanes.append(el('p','hint','Előbb adj hozzá fiókot a Fiókok lapon.'));
  body.append(lanes);
 }

 function planDialog(a){
  const body=el('div','hub-connect'),count=el('input');
  count.type='number';count.min='1';count.max=String(a.max_per_day||24);count.step='1';count.value=String(a.per_day||1);count.setAttribute('aria-label','Videók naponta');
  const label=el('label','','Videó / nap');label.append(count);
  // Which kinds of video this channel takes (the per-day rewrite had dropped this; the backend still honours it).
  const kinds=(H?.types||[]).filter(t=>t.id!=='other'||t.total),types=new Set(a.types||[]);
  const typeBox=el('details','hub-more');
  if(kinds.length){const chips=el('div','hub-targets');
   for(const t of kinds){const c=button(t.icon+' '+t.label,()=>{types.has(t.id)?types.delete(t.id):types.add(t.id);c.classList.toggle('on');},'hub-target'+(types.has(t.id)?' on':''));chips.append(c);}
   typeBox.append(el('summary','','Milyen videókat fogadjon · '+(types.size?[...types].map(id=>typeOf(id).label).join(', '):'mind')),chips);}
  body.append(label,el('p','hint','Az ORBIT a csatorna saját elérési adatai alapján választ időpontokat. Amíg kevés az adat, egyenletesen osztja el a posztokat, naponta kis időeltolással. Az eredményesség nem garantált.'),
   el('p','hint','Legfeljebb '+count.max+' videó/nap. A feltöltések között szünet marad. Csak az ellenőrzött videók kerülhetnek ki; ha nincs elég, kevesebb poszt készül.'),
   el('p','hint','A mentés bekapcsolja az automatikus ütemezést ezen a csatornán. A már futó vagy 30 percen belül induló posztok időpontja megmarad.'),
   typeBox,
   button('Mentés',async()=>{const n=Number(count.value);if(!Number.isInteger(n)||n<1||n>Number(count.max)){toast('Adj meg 1–'+count.max+' közötti egész számot.',true);return;}
    if(kinds.length&&!types.size){toast('Legalább egy videótípust hagyj bekapcsolva.',true);return;}
    const args={id:a.id,per_day:n};if(kinds.length)args.types=[...types];
    const r=await op('publish_account_plan',args);toast(r.message);$('modal').close();await load(true);}));
  showModal(a.label+' · videók naponta',body);
 }

 // ------------------------------------------------ Fiókok
 function accountsPage(body){
  body.append(button('GTA VI zenetár',()=>act(musicDialog),'text-button'));
  const add=el('div','hub-add');add.append(el('h3','','Új fiók'));
  for(const p of H.platforms){add.append(button((ICON[p.id]||'')+' '+p.label,async()=>{const r=await op('publish_account_add',{platform:p.id});toast(r.message);await load(true);connectDialog({id:r.id,platform:p.id,label:p.label+'-fiók',status:'new'});},'secondary'));}
  body.append(add);
  body.append(el('p','hint','Bármennyi csatorna felvehető: egy fiók egy csatorna egy platformon. Minden csatornának saját időpontjai és témái vannak az Ütemterv lapon, így egy videó több csatornára is kimehet, időben szétosztva. A belépések a macOS Kulcskarikájában maradnak; az ügynökök nem kapják meg.'));
  const grid=el('div','hub-accounts');
  for(const a of H.accounts){
   const card=el('section','hub-account '+a.status),top=el('div','hub-account-top');
   const name=el('input');name.value=a.label;name.maxLength=80;name.onchange=()=>act(async()=>{await op('publish_account_rename',{id:a.id,label:name.value});await load(true);});
   top.append(el('span','hub-icon',ICON[a.platform]||'•'),name);card.append(top);
   card.append(el('p','',a.platform_label+(a.handle?' · '+a.handle:'')),el('p','hub-status',STATUS[a.status]+(a.posts?' · '+a.posts+' közzétett videó':'')));
   if(a.error)card.append(el('p','error-text',a.error));
   if(a.legacy_project)card.append(el('p','hint','Egy projekthez korábban kötött csatorna: új belépés nélkül használható.'));
   card.append(el('p','hint',a.types.length?'Fogad: '+a.types.map(t=>typeOf(t).label).join(', ')+' · '+a.per_day+' videó/nap':'Még nincs beállítva, mit fogad.'),button('Napi videószám',()=>planDialog(a),'text-button'));
   const row=el('div','hub-row');
   if(a.status!=='connected')row.append(button(a.status==='waiting'?'Bejelentkezés újranyitása':'Csatlakoztatás',()=>connectDialog(a)));
   let armed=false;const off=el('button','text-button','Leválasztás');off.onclick=()=>{if(!armed){armed=true;off.textContent='Biztos? Kattints újra';setTimeout(()=>{armed=false;off.textContent='Leválasztás';},4000);return;}act(async()=>{const r=await op('publish_account_remove',{id:a.id});toast(r.message);await load(true);});};
   row.append(off);card.append(row);grid.append(card);}
  body.append(grid);
 }

 function connectDialog(a){
  const body=el('div','hub-connect');
  const finish=async(args)=>{const r=await op('publish_account_connect',{id:a.id,...args});toast(r.message);$('modal').close();await load(true);};
  if(a.platform==='youtube'){
   body.append(el('p','','Megnyílik a böngészőben a Google-bejelentkezés. Ott válaszd ki azt a Google-fiókot és csatornát, amelyiket ehhez a fiókhoz kötöd. Több csatornához fiókonként ismételd meg.'));
   if(!H.google_client)body.append(el('p','error-text','Előbb egyszer importáld a Google OAuth JSON-t: Kapcsolatok → YouTube.'));
   body.append(button('Google-bejelentkezés megnyitása',()=>finish({})));
  }else if(a.platform==='tiktok'){
   body.append(el('p','','A TikTok saját fejlesztői alkalmazást kér (developers.tiktok.com): Login Kit és Content Posting API bekapcsolva, visszatérési cím: http://localhost:8765/callback/'),
    el('p','hint','Amíg a TikTok nem auditálta az alkalmazásodat, a feltöltött videók csak privátként kerülhetnek fel; a TikTok-appban teheted nyilvánossá. A megtekintések lekéréséhez a „video.list” jogosultság is kell.'));
   const key=el('input');key.placeholder='Client key';const secret=el('input');secret.placeholder='Client secret';secret.type='password';
   body.append(key,secret,button('TikTok-bejelentkezés megnyitása',()=>finish({client_key:key.value.trim(),client_secret:secret.value.trim()})));
  }else{
   body.append(el('p','',a.platform==='instagram'?'Instagram üzleti vagy alkotói fiók kell. A Meta fejlesztői oldalán (developers.facebook.com) a saját alkalmazásodban hozz létre hozzáférési tokent „instagram_content_publish” és „instagram_manage_insights” engedéllyel, és illeszd be ide.':'A Meta fejlesztői oldalán hozz létre oldal-hozzáférési tokent „pages_manage_posts”, „publish_video” és „read_insights” engedéllyel, és illeszd be ide.'),
    el('p','hint','A token csak a macOS Kulcskarikájába kerül; az ügynökök és a projektek nem látják.'));
   const token=el('input');token.type='password';token.placeholder='Hozzáférési token';
   body.append(token,button('Ellenőrzés és mentés',()=>finish({token:token.value.trim()})));
  }
  showModal(a.label+' csatlakoztatása',body);
 }

 const openHub=()=>{mount();render();load(true);};
 $('navPublishing').addEventListener('click',()=>setTimeout(openHub,0));
 setInterval(()=>load(false),5000);
})();
