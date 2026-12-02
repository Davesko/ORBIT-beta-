/* Project library. Folder counts and paged results come from the same gallery snapshot. */
(()=>{
 const pane=$('creationsBody');
 let folder='ready',offset=0,request=0,owner='';
 let covers=null;
 async function load(){
  const ticket=++request,pid=project;
  if(currentApp!=='creations')return;
  if(owner!==pid){owner=pid;folder='ready';offset=0;}
  covers?.disconnect();
  pane.setAttribute('aria-busy','true');
  pane.replaceChildren(el('p','hint','Alkotások betöltése…'));
  try{
   const data=await call('gallery_list',{folder,offset,requestProject:pid});
   if(request!==ticket||pid!==project||currentApp!=='creations')return;
   const filters=el('div','library-filters');
   filters.setAttribute('role','group');filters.setAttribute('aria-label','Alkotások mappái');
   for(const [key,title] of GALLERY_FOLDERS){
    const count=data.counts[key]||0;
    if(!count&&key!==folder)continue;
    const b=el('button','secondary',title+' · '+count);
    b.setAttribute('aria-pressed',String(key===folder));
    b.onclick=()=>{folder=key;offset=0;load();};
    filters.append(b);
   }
   const grid=el('div','library-results');
   covers=new IntersectionObserver(entries=>{
    for(const entry of entries){
     if(!entry.isIntersecting)continue;
     const cover=entry.target;covers.unobserve(cover);
     call('artifact_preview',{id:cover.dataset.id,requestProject:pid}).then(result=>{
      const src=result.poster||result.image;
      if(!src||!cover.isConnected)return;
      const image=el('img');image.alt='';image.src=src;cover.replaceChildren(image);
     }).catch(()=>{});
    }
   });
   for(const file of data.artifacts){
    const b=el('button','library-item');
    const cover=el('span','library-cover',({video:'▷',audio:'♫',image:'▧'})[file.kind]||'▤');
    cover.setAttribute('aria-hidden','true');
    const text=el('span','library-caption');
    text.append(el('strong','',file.display_name||file.name),el('small','',[
     file.duration?Math.round(file.duration)+' mp':'',new Date(file.created*1000).toLocaleDateString('hu-HU')
    ].filter(Boolean).join(' · ')));
    b.append(cover,text);b.onclick=()=>act(()=>{galleryFolderKey=null;return previewArtifact(file);});
    grid.append(b);
    if(['image','video'].includes(file.kind)){cover.dataset.id=file.id;covers.observe(cover);}
   }
   const toolbar=el('div','library-toolbar');
   toolbar.append(filters,button('Frissítés',load,'secondary'));
   pane.replaceChildren(toolbar,grid);
   if(!data.total)grid.append(el('p','hint',folder==='ready'?'Ebben a projektben még nincs kész videó.':'Ez a mappa jelenleg üres.'));
   if(offset||data.has_more){
    const pages=el('div','gallery-pages');
    if(offset)pages.append(button('← Előző',()=>{offset=Math.max(0,offset-40);return load();},'secondary'));
    pages.append(el('span','',Math.min(offset+1,data.total)+'–'+(offset+data.artifacts.length)+' / '+data.total));
    if(data.has_more)pages.append(button('Következő →',()=>{offset+=40;return load();},'secondary'));
    pane.append(pages);
   }
  }catch(error){
   if(request===ticket)pane.replaceChildren(el('p','error-text',error.message),button('Újrapróbálás',load,'secondary'));
  }finally{if(request===ticket)pane.removeAttribute('aria-busy');}
 }
 const baseSwitch=switchApp;
 switchApp=function(view){
  baseSwitch(view);
  const on=view==='creations';$('creationsApp').hidden=!on;
  $('navCreations').classList.toggle('active',on);$('navCreations').setAttribute('aria-pressed',String(on));
  if(on)load();else{request++;covers?.disconnect();}
 };
 $('navCreations').onclick=()=>switchApp('creations');
 $('projectSelect').addEventListener('change',()=>{if(currentApp==='creations')load();});
})();
