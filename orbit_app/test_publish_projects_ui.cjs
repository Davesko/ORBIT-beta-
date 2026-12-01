const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
class El{
 constructor(tag,text=''){this.tagName=tag;this.textContent=text;this.children=[];this.value='';this.style={};this.classList={add(){},toggle(){}};this.isConnected=true;}
 append(...n){this.children.push(...n);}prepend(n){this.children.unshift(n);}replaceChildren(...n){this.children=n;}setAttribute(k,v){this[k]=v;}addEventListener(){}contains(){return false;}close(){}
}
const saved=new Map(),calls=[];
const video=(id,project,state)=>({id,project,type:'clip',state,name:id,title:id,created:id==='newclip'?2:1,score:39,score_estimate:id==='scheduledclip'?82:51,hidden:false,posts:state==='scheduled'?[{platform:'youtube',status:'scheduled',scheduled:9999999999}]:[],variants:{},thumbs:0});
const all=[video('scheduledclip','farm','scheduled'),video('newclip','farm','new'),video('otherclip','other','new')];
const data=project=>({counts:{},projects:[{id:'farm',name:'Clip Farm',total:2},{id:'other',name:'Másik projekt',total:1}],selected_project:project||'all',videos:project?all.filter(v=>v.project===project):all,accounts:[],types:[{id:'clip',label:'Klip',total:3}],routes:{},calendar:[],guards:[],production:{rendered_today:0,verified_today:0,published_today:0,failed_runs:2,active:[{stage:'Jelenetszerkesztés'}],failures:[{stage:'Renderelés',reason:'Hiányzó zenefájl'}]}});
function boot(){
 const context=vm.createContext({console,Date,Set,Object,Number,JSON,Math,currentApp:'publishing',setInterval(){},setTimeout(){},document:{},
 localStorage:{getItem:k=>saved.get(k)||null,setItem:(k,v)=>saved.set(k,v)},$:()=>new El('div'),
 el:(tag,cls,text)=>Object.assign(new El(tag,text),{className:cls||''}),button:(text,fn)=>Object.assign(new El('button',text),{onclick:fn}),
 options:(e,items,value)=>{e.items=items;e.value=value;},videoPoster:async()=>null,
 toast(){},act:async fn=>fn(),call:async(action,args)=>{calls.push(args);return {result:data(args.args.video_project)};}});
 let source=fs.readFileSync(__dirname+'/web/publish_hub_ui.js','utf8');
 // Isolate the list and actual loading/filter handlers from the unrelated player/detail pane.
 source=source.replace(' function render(){',' function render(){return;');
 source=source.replace('if(v&&!selecting)detailPage(detail,v);else','if(v&&!selecting)detail.append(el("p","",v.title));else');
 source=source.replace(' const openHub=',` globalThis.pubTest={set:d=>H=d,page:videosPage,filters:()=>({project:projectFilter,state:stateFilter,type:typeFilter,sort:sortBy}),setState:x=>{stateFilter=x;},current:()=>H,load:load,choose:p=>{projectFilter=p;return load(true);}};\n const openHub=`);
 vm.runInContext(source,context);return context;
}
const flatten=e=>[e,...e.children.flatMap(flatten)];
(async()=>{
 let c=boot();c.pubTest.set(data('farm'));let body=new El('div');c.pubTest.page(body);
 let nodes=flatten(body),text=nodes.map(e=>e.textContent).join(' ');
 assert.match(text,/Ma: 0 új/);assert.match(text,/2 megállt gyártás/);assert.match(text,/Hiányzó zenefájl/);
 assert.equal(c.pubTest.filters().state,'new');
 const ordered=root=>flatten(root).find(e=>e.className==='hub-list').children.filter(e=>e.tagName==='button').map(e=>flatten(e).find(n=>n.tagName==='strong').textContent);
 assert.deepEqual(ordered(body),['newclip']);assert.doesNotMatch(text,/otherclip/);
 assert.match(text,/Vár · 1/);assert.match(text,/Ütemezve · 1/);assert.doesNotMatch(text,/Új lap…/);
 c.pubTest.setState('scheduled');body=new El('div');c.pubTest.page(body);assert.deepEqual(ordered(body),['scheduledclip']);
 c.pubTest.setState('new');body=new El('div');c.pubTest.page(body);nodes=flatten(body);
 const selector=nodes.find(e=>e['aria-label']==='Videók projekt szerint');assert.ok(selector);assert.equal(selector.items.length,3);
 selector.value='other';await selector.onchange();assert.equal(calls.at(-1).args.video_project,'other');
 assert.deepEqual([...c.pubTest.current().videos].map(v=>v.id),['otherclip']);
 c=boot();assert.equal(c.pubTest.filters().project,'other');
 const deferred=[],callbacks=[];c=boot();c.setTimeout=fn=>callbacks.push(fn);c.call=(action,args)=>new Promise(resolve=>deferred.push({args,resolve}));const first=c.pubTest.choose('farm');await c.pubTest.choose('other');deferred.shift().resolve({result:data('farm')});await first;assert.equal(c.pubTest.filters().project,'other');const latest=callbacks.shift()();const pending=deferred.shift();assert.equal(pending.args.args.video_project,'other');pending.resolve({result:data('other')});await latest;assert.equal(c.pubTest.current().selected_project,'other');
 c=boot();let measured=data('farm');c.call=async()=>({result:measured});await c.pubTest.choose('farm');measured=JSON.parse(JSON.stringify(measured));measured.videos[0].score=77;await c.pubTest.load(false);assert.equal(c.pubTest.current().videos[0].score,77);body=new El('div');c.pubTest.page(body);assert.match(flatten(body).map(e=>e.textContent).join(' '),/Új lap…/);
 measured={...measured,videos:[],projects:[{id:'farm',name:'Clip Farm',total:0}],selected_project:'farm'};
 await c.pubTest.load(true);body=new El('div');c.pubTest.page(body);nodes=flatten(body);
 assert.equal(nodes.find(e=>e['aria-label']==='Videók projekt szerint').value,'farm');
 assert.match(nodes.map(e=>e.textContent).join(' '),/Nincs közzétételre váró videó/);assert.doesNotMatch(nodes.map(e=>e.textContent).join(' '),/Új lap…/);
 // 24 Nov: the Vár tab can show the newest first; a fresh low-score story is not buried under older, higher-scored clips
 saved.clear();c=boot();const sortData=data('farm');sortData.videos=[{...video('oldbest','farm','new'),created:1,score:90},{...video('freshstory','farm','new'),created:5,score:30}];
 c.pubTest.set(sortData);body=new El('div');c.pubTest.page(body);assert.deepEqual(ordered(body),['freshstory','oldbest']);
 const sortSel=flatten(body).find(e=>e['aria-label']==='Sorrend');assert.ok(sortSel);sortSel.value='score';sortSel.onchange();
 body=new El('div');c.pubTest.page(body);assert.deepEqual(ordered(body),['oldbest','freshstory']);assert.equal(c.pubTest.filters().sort,'score');
 // 24 Nov (owner): Shorts and long-form can be listed separately, and the choice is remembered
 saved.clear();c=boot();const fmt=data('farm');fmt.videos=[{...video('ashort','farm','new'),created:3,short:true},{...video('along','farm','new'),created:2,short:false},{...video('unknown','farm','new'),created:1,short:null}];
 c.pubTest.set(fmt);body=new El('div');c.pubTest.page(body);assert.deepEqual(ordered(body),['ashort','along','unknown']);
 let fsel=flatten(body).find(e=>e['aria-label']==='Formátum');assert.ok(fsel);assert.match(fsel.items[1].label,/Shortok · 1/);assert.match(fsel.items[2].label,/hosszú videók · 1/);
 fsel.value='short';fsel.onchange();body=new El('div');c.pubTest.page(body);assert.deepEqual(ordered(body),['ashort']);assert.match(flatten(body).map(e=>e.textContent).join(' '),/Vár · 1/);
 fsel=flatten(body).find(e=>e['aria-label']==='Formátum');fsel.value='long';fsel.onchange();body=new El('div');c.pubTest.page(body);assert.deepEqual(ordered(body),['along']);
 c=boot();c.pubTest.set(fmt);body=new El('div');c.pubTest.page(body);assert.deepEqual(ordered(body),['along']);
 saved.set('orbitPublishingFilters:v1','not json');c=boot();assert.equal(c.pubTest.filters().project,'all');
 console.log('Publishing projects: scheduled/new visibility, scoped loading and persisted selection passed.');
})().catch(e=>{console.error(e);process.exitCode=1;});
