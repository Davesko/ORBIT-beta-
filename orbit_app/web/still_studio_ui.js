/* Képtörténet stúdió (owner, 30 Nov): narrated still-picture stories with one main character. The project's own Műhely
   app: start an episode, follow its steps, look at every picture, redraw one, the hero's model sheet and settings.
   A function scope, so nothing here replaces the app's globals. */
(()=>{
 let D=null,poll=null,sig='',request=0,open=null,offset=0;
 const op=async(name,args={})=>(await call('project_app',{op:name,args:{project,...args}})).result;
 const on=()=>projectAppView?.app==='still';
 const card=(title,cls='')=>{const c=el('section','cs-card '+cls);if(title)c.append(el('h3','',title));return c;};
 const day=t=>t?new Date(t*1000).toLocaleString('hu-HU',{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'}):'';
 const mmss=v=>v==null?'':Math.floor(v/60)+':'+String(Math.round(v%60)).padStart(2,'0');
 const go=page=>{projectAppPage=page;render();$('projectAppView').scrollTop=0;return load(true);};
 const run=(label,fn,cls='primary')=>button(label,async()=>{const r=await fn();if(r?.message)toast(r.message);await load(true);},cls);
 const STEPS=[['outline','Vázlat'],['script','Forgatókönyv'],['images','Képek'],['sound','Hang'],['render','Videó']];

 async function load(force){
  const id=++request;
  try{
   const d=await op('still_snapshot',{run:projectAppPage==='episodes'?open:null,offset});
   if(id!==request)return;
   const s=JSON.stringify(d);
   if(!force&&(s===sig||paTyping()))return schedule();
   sig=s;D=d;projectAppData=d;
  }catch(e){if(id!==request)return;sig='';D={error:e.message};}
  render();schedule();
 }
 function schedule(){clearTimeout(poll);poll=setTimeout(()=>{if(on()&&currentApp==='agents')load();else schedule();},D?.running?.length?4000:15000);}

 function render(){
  const box=$('projectAppView');if(!box||!on())return;
  const scroll=box.scrollTop;box.replaceChildren();box.classList.add('cs-app','ko-app');
  if(!D){box.append(el('p','hint','Betöltés…'));return;}
  if(D.error){box.append(el('p','pa-note',D.error));return;}
  const head=el('div','ko-head'),title=el('div','ko-title');
  title.append(el('h1','','Képtörténet stúdió'),el('p','','Hosszú, narrált történetek állóképekben. A ChatGPT írja a történetet és rajzolja a képeket, mindig ugyanazzal a főszereplővel. A narrációt, a zenét és a vágást az ORBIT készíti a gépen.'));
  const meta=el('div','cs-meta');
  meta.append(el('span','cs-chip'+(D.running.length?' live':''),D.running.length?'● Dolgozik: '+(D.running[0].stage||D.running[0].prompt):'Most nem dolgozik'));
  if(D.settings.line.on)meta.append(el('span','cs-chip live','Gyártósor fut'+(D.settings.line.count?' · '+D.settings.line.made+'/'+D.settings.line.count:'')));
  if(!D.chatgpt)meta.append(el('span','cs-chip','⚠ A ChatGPT nem érhető el'));
  head.append(title,meta);box.append(head);
  const tabs=el('nav','cs-tabs');for(const p of projectAppView.pages){const b=el('button','',p.label);b.setAttribute('aria-selected',String(p.id===projectAppPage));b.onclick=()=>{if(p.id!=='episodes')open=null;go(p.id);};tabs.append(b);}box.append(tabs);
  const page=el('div','cs-page ko-page');box.append(page);
  ({start,episodes,hero,settings}[projectAppPage]||start)(page);
  box.scrollTop=scroll;
 }

 function progress(e){
  const row=el('div','st-steps');const at=STEPS.findIndex(s=>s[0]===e.status);
  STEPS.forEach(([id,label],k)=>row.append(el('span','st-step'+(e.status==='done'||k<at?' done':k===at?(e.status==='failed'?' bad':' now'):''),label+(id==='images'&&e.pictures?' '+e.drawn+'/'+e.pictures:''))));
  if(e.status==='failed')row.append(el('span','st-step bad','Megakadt'));
  return row;
 }

 function episodeCard(e){
  const c=el('div','st-ep'+(open===e.run?' open':''));
  if(e.cover){const i=el('img','st-cover');i.src=e.cover;c.append(i);}
  const body=el('div','st-body');
  body.append(el('b','',e.title),el('small','',[day(e.created),e.minutes?e.minutes+' perc kérve':'',e.length?'kész: '+mmss(e.length):'',e.chapters?e.chapters+' fejezet':'',e.words?e.words+' szó':''].filter(Boolean).join(' · ')));
  body.append(progress(e));
  if(e.waiting)body.append(el('p','hint','Később folytatja: '+e.waiting));
  if(e.error)body.append(el('p','error-text',e.error));
  if(e.score!=null)body.append(el('p','',`ChatGPT szemle: ${e.score} / 100 · ${({publish:'mehet',fix:'javítani kéne',reject:'nem ajánlott'})[e.verdict]||''}`+(e.problems.length?' — '+e.problems.slice(0,2).join('; '):'')));
  const row=el('div','cs-row');
  if(e.artifact)row.append(button('▶ Videó megnyitása',()=>call('open_artifact',{id:e.artifact})));
  row.append(button(open===e.run?'Bezárás':'Képek és szöveg',()=>{open=open===e.run?null:e.run;offset=0;return go('episodes');},'secondary'));
  if(e.status==='failed'||e.waiting)row.append(run('Folytatás',()=>op('still_resume',{run:e.run}),'secondary'));
  if(e.artifact)row.append(run('Új ChatGPT szemle',()=>op('still_review',{run:e.run}),'text-button'));
  body.append(row);c.append(body);return c;
 }

 function start(page){
  const c=card('Új epizód');
  c.append(el('p','hint',`Minden epizód egy munka: ${D.series.hero_name} egy éjszaka alatt megold egy nagy problémát, lépésről lépésre, valódi tényekkel. Megadhatsz egy helyzetet (angolul vagy magyarul), vagy hagyd üresen, és a stúdió választ egyet a csatorna helyzetei közül.`));
  const topic=el('textarea');topic.rows=3;topic.placeholder='pl. egy világítótorony-őr, akinek 200 napig nem jön ellátás';
  const mins=el('input');mins.type='number';mins.min=D.limits.min;mins.max=D.limits.max;mins.value=D.settings.minutes;
  const f=el('label','sw-field');f.append(el('span','','Hossz (perc)'),mins);
  const pre=el('div','cs-row');for(const m of D.presets){const b=el('button','secondary',m+' perc');b.onclick=()=>{mins.value=m;};pre.append(b);}
  c.append(topic,f,pre);
  const row=el('div','cs-row');
  row.append(run('Epizód indítása',()=>op('still_start',{topic:topic.value,minutes:Number(mins.value)})));
  if(D.running.length)row.append(run('Leállítás',()=>op('still_cancel'),'text-button'));
  c.append(row);
  if(!D.sheet)c.append(el('p','pa-note','Még nincs karakterlap a főszereplőről: az első epizód megrajzolja (vagy a Főszereplő fülön most).'));
  c.append(el('p','hint',`Egy ${D.settings.minutes} perces epizód kb. ${Math.round(D.settings.minutes*60/6)} kép. A ChatGPT képenként kb. 40 másodperc, ${D.settings.parallel} egyszerre, ezért nagyjából ${Math.round(D.settings.minutes*60/6*45/D.settings.parallel/60)} perc a rajzolás.`));
  page.append(c);
  const l=card('Gyártósor');
  l.append(el('p','hint','Egymás után készíti az epizódokat. Feltölteni nem tölt fel: a kész videók a Publikálás oldalon jelennek meg, ott rendelheted a csatornához.'));
  const n=el('input');n.type='number';n.min=0;n.max=50;n.value=D.settings.line.count||0;
  const nf=el('label','sw-field');nf.append(el('span','','Hány epizód (0 = amíg le nem állítod)'),n);l.append(nf);
  const lr=el('div','cs-row');
  lr.append(D.settings.line.on?run('Gyártósor leállítása',()=>op('still_line',{on:false}),'secondary'):run('Gyártósor indítása',()=>op('still_line',{on:true,count:Number(n.value)})));
  l.append(lr);page.append(l);
  if(D.episodes.length){const r=card('Legutóbbi');r.append(episodeCard(D.episodes[0]));page.append(r);}
 }

 function episodes(page){
  if(!D.episodes.length){page.append(el('p','hint','Még nincs epizód.'));return;}
  for(const e of D.episodes){page.append(episodeCard(e));if(open===e.run&&D.detail)page.append(detail(D.detail));}
 }

 function detail(d){
  const c=card('');
  if(d.error){c.append(el('p','error-text',d.error));return c;}
  if(d.premise)c.append(el('p','',d.premise));
  if(d.cast.length)c.append(el('p','hint','Szereplők: '+d.cast.map(x=>x.name+' ('+(x.trait||x.role||'')+')').join(', ')));
  if(d.chapter_list.length){const ol=el('ol','st-chapters');for(const ch of d.chapter_list)ol.append(el('li','',ch.label+' — '+ch.title));c.append(ol);}
  const steps=el('div','cs-row');steps.append(el('span','hint','Lépés újra:'));
  for(const [id,label] of STEPS)steps.append(run(label,()=>op('still_redo',{run:d.run,step:id}),'text-button'));
  c.append(steps);
  if(d.publish){const p=el('details');p.append(el('summary','','Feltöltési szöveg'),el('pre','st-pre','CÍM: '+d.publish.title+'\n\n'+d.publish.description+'\n\n'+(d.publish.hashtags||[]).join(' ')));c.append(p);}
  const grid=el('div','st-grid');
  for(const x of d.shot_list){
   const t=el('div','st-shot'+(x.kind==='title'?' card':''));
   if(x.kind==='title')t.append(el('div','st-card',x.card));
   else if(x.image){const i=el('img');i.src=x.image;i.loading='lazy';t.append(i);}
   else t.append(el('div','st-empty','még nincs kép'));
   t.append(el('small','',(x.i+1)+'. '+(x.start!=null?mmss(x.start)+' · ':'')+x.kind+(x.same?' · ugyanaz a kép, más arc':'')+(x.reused?' · pótolva':'')));
   t.append(el('p','',x.say));
   if(x.kind!=='title'){const det=el('details');det.append(el('summary','','Kép leírása, újrarajzolás'),el('p','hint',x.picture));
    const note=el('input');note.placeholder='mit változtasson (nem kötelező)';det.append(note,run('Újrarajzolás',()=>op('still_redraw',{run:d.run,index:x.i,note:note.value}),'secondary'));t.append(det);}
   grid.append(t);
  }
  c.append(grid);
  if(d.total>40){const nav=el('div','cs-row');
   if(d.offset>0)nav.append(button('← Előző 40',()=>{offset=Math.max(0,d.offset-40);return load(true);},'secondary'));
   nav.append(el('span','hint',`${d.offset+1}–${Math.min(d.total,d.offset+40)} / ${d.total}`));
   if(d.offset+40<d.total)nav.append(button('Következő 40 →',()=>{offset=d.offset+40;return load(true);},'secondary'));
   c.append(nav);}
  return c;
 }

 function hero(page){
  const c=card('A főszereplő');
  c.append(el('p','hint','Minden kép ezzel a karakterlappal készül, így a főszereplő minden képen ugyanaz. Ha átírod a leírást, a következő epizód előtt új lap készül.'));
  if(D.sheet){const i=el('img','st-sheet');i.src=D.sheet;c.append(i);if(!D.sheet_current)c.append(el('p','pa-note','A leírás megváltozott: a következő epizód új lapot rajzol.'));}
  const look=el('textarea');look.rows=4;look.value=D.settings.hero;
  c.append(el('h4','','Kinézet (angolul a legpontosabb)'),look);
  const style=el('textarea');style.rows=3;style.value=D.settings.style;
  c.append(el('h4','','Rajzstílus'),style);
  const row=el('div','cs-row');
  row.append(run('Mentés',()=>op('still_save',{patch:{hero:look.value,style:style.value}})),run('Karakterlap rajzolása most',()=>op('still_sheet'),'secondary'));
  c.append(row);page.append(c);
  const k=card('A csatorna és a sorozat');
  k.append(el('p','hint','Ezt kapja meg az író minden epizódnál. Angolul írd, mert a videók angolok.'));
  const F=[['channel','Csatorna neve',1],['tagline','Szlogen',1],['hero_name','A főszereplő neve',1],['hero_role','Ki ő, miért pont őt küldik',3],['traits','Jelleme',2],['radio','Visszatérő hang (rádió)',2],['bag','A szerszámos táska',2],['rules','Szabályai',2],['closing','Minden epizód zárása',2]];
  const inputs={};
  for(const [key,label,rows] of F){const i=rows>1?el('textarea'):el('input');if(rows>1)i.rows=rows;i.value=D.series[key]||'';inputs[key]=i;const f=el('label','sw-field');f.append(el('span','',label),i);k.append(f);}
  const nar=el('select');for(const [v,l] of [['third','Harmadik személy („Cal has forty minutes.”)'],['you','Második személy („You have forty minutes.”)']]){const o=el('option','',l);o.value=v;o.selected=(D.series.narration||'third')===v;nar.append(o);}
  const nf=el('label','sw-field');nf.append(el('span','','Elbeszélés'),nar);k.append(nf);
  const kr=el('div','cs-row');kr.append(run('Mentés',()=>op('still_save',{patch:{series:Object.assign(Object.fromEntries(Object.entries(inputs).map(([a,b])=>[a,b.value])),{narration:nar.value})}})));
  kr.append(el('span','hint','Következő munka száma: #'+(D.settings.job_number+1)));
  k.append(kr);page.append(k);
 }

 function settings(page){
  const s=D.settings,c=card('Hogyan készüljön');
  const field=(label,node,hint)=>{const f=el('label','sw-field');f.append(el('span','',label),node);if(hint)f.append(el('small','hint',hint));c.append(f);};
  const save=patch=>act(async()=>{const r=await op('still_save',{patch});if(r?.message)toast(r.message);await load(true);});
  const num=(key,min,max,step=1)=>{const i=el('input');i.type='number';i.min=min;i.max=max;i.step=step;i.value=s[key];i.onchange=()=>save({[key]:Number(i.value)});return i;};
  const voice=el('select');for(const v of D.voices){const o=el('option','',(D.voice_labels||{})[v]||v);o.value=v;o.selected=v===s.narrator;voice.append(o);}voice.onchange=()=>save({narrator:voice.value});
  field('Alap hossz (perc)',num('minutes',D.limits.min,D.limits.max),'A mintavideó 37 perces; 10–20 perc jó kezdésnek.');
  field('Narrátor hangja',voice,'A valódi hangok (lt_) emberi felolvasásokból készült minták (LibriTTS-R, CC BY 4.0); a Chatterbox ezek hangszínén beszél.');
  field('Beszédtempó',num('speed',.9,1.15,.01));
  field('Mellékszereplők legfeljebb',num('cast',0,3),'A mintában a főhős mellett ketten vannak. 0: csak a főszereplő.');
  field('Egyszerre rajzolt képek',num('parallel',1,4),'Több = gyorsabb, de hamarabb elérheti a ChatGPT-előfizetés képkorlátját.');
  page.append(c);
 }

 const loadBefore=loadProjectApp,renderBefore=renderProjectApp;
 loadProjectApp=async function(){if(on()){if(currentApp!=='agents')return;if(!D||D.error)await load(true);return;}return loadBefore();};
 renderProjectApp=function(){if(on()){if(!paTyping())render();return;}return renderBefore();};
 const syncBefore=syncProjectApp;
 syncProjectApp=function(){if(projectAppFor!==project){request++;D=null;sig='';open=null;offset=0;}syncBefore();if(on())$('studioApp')?.classList.add('clip-mode');};
})();
