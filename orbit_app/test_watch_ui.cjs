const vm=require('node:vm'),fs=require('node:fs'),assert=require('node:assert/strict');
class Element{
 constructor(tag,text=''){this.tagName=tag.toUpperCase();this.textContent=text;this.children=[];this.style={};this.isConnected=true;this.classList={add(){}};this.scrollTop=0;}
 append(...nodes){this.children.push(...nodes);}
 replaceChildren(...nodes){this.children=nodes;}
 setAttribute(k,v){this[k]=v;}
 contains(){return false;}
 remove(){this.isConnected=false;}
 load(){}
 pause(){}
}
const box=new Element('div'),calls=[];
let controlFocused=false;
const fixture={settings:{enabled:true,queue_enabled:true,auto_post:false},counts:{today:137,candidates:3,producing:0,review_pending:2,failed:1,watching:14,live:17},
 channels:[],moments:[{id:'moment',channel:'xqc',kind_label:'Hype',score:36,at:1,duration:20,status:'failed',produced:true,eligible:true,error:'caption timing',
 production:{status_label:'Javítást igényel',resume_job:'render-job',done_steps:5,total_steps:8,step:'render'}}],
 chart:[],queue:{free_gb:7,reason:''},pagination:{total:1,offset:0,limit:40},gate_open:true};
const context=vm.createContext({console,project:'watch-project',projectAppFor:'watch-project',currentApp:'agents',projectAppPage:'moments',projectAppData:null,
 projectAppView:{app:'watch',pages:[{id:'overview',label:'Áttekintés'},{id:'moments',label:'Pillanatok'}]},
 document:{hidden:false,createElementNS:(_,tag)=>new Element(tag)},
 el:(tag,cls,text)=>new Element(tag,text),button:(text,fn)=>Object.assign(new Element('button',text),{onclick:fn}),
 $:()=>box,paTyping:()=>controlFocused,loadProjectApp(){},renderProjectApp(){},syncProjectApp(){},
 act:async fn=>fn(),toast(){},setTimeout:()=>1,clearTimeout(){},playableMedia:async()=> 'blob:test',
 call:async(action,data)=>{
  calls.push({action,data});
  if(data?.op==='watch_save')Object.assign(fixture.settings,data.args.patch);
  const moments=fixture.moments.filter(m=>!fixture.settings.moment_today_only||m.id==='candidate');
  if(fixture.settings.moment_sort==='score')moments.sort((a,b)=>b.score-a.score);
  return {result:{...fixture,moments,pagination:{...fixture.pagination,total:moments.length}}};
 }});
vm.runInContext(fs.readFileSync(__dirname+'/web/stream_watch_ui.js','utf8'),context);
const flatten=node=>[node,...node.children.flatMap(flatten)];
(async()=>{
 await vm.runInContext('loadProjectApp()',context);
 let nodes=flatten(box),text=nodes.map(n=>n.textContent).join(' ');
 assert.match(text,/Javítást igényel/);assert.match(text,/caption timing/);
 assert.doesNotMatch(text,/Short készül vagy kész/);
 assert.equal(calls[0].data.args.limit,40);
 const resume=nodes.find(n=>n.textContent==='Folytatás a hibás lépéstől');assert.ok(resume);
 await resume.onclick();assert.ok(calls.some(c=>c.data?.op==='watch_resume'&&c.data.args.id==='moment'));
 fixture.moments.unshift({id:'candidate',channel:'Első jelölt',kind_label:'Hype',score:34,at:2,status:'ready',candidate:true,artifact:'raw'});
 await resume.onclick();
 nodes=flatten(box);
 const select=nodes.find(n=>n.tagName==='SELECT');assert.equal(select.value,'priority');
 assert.ok(nodes.findIndex(n=>n.textContent==='Első jelölt')<nodes.findIndex(n=>n.textContent==='xqc'));
 controlFocused=true;
 select.value='score';await select.onchange();
 assert.ok(calls.some(c=>c.data?.op==='watch_save'&&c.data.args.patch.moment_sort==='score'));
 nodes=flatten(box);
 assert.ok(nodes.findIndex(n=>n.textContent==='xqc')<nodes.findIndex(n=>n.textContent==='Első jelölt'));
 const checkbox=label=>flatten(box).find(n=>n.tagName==='LABEL'&&n.children[0].textContent===label).children[1];
 const today=checkbox('Csak mai pillanatok');today.checked=true;await today.onchange();
 assert.ok(calls.some(c=>c.data?.op==='watch_save'&&c.data.args.patch.moment_today_only===true));
 assert.ok(!flatten(box).some(n=>n.textContent==='xqc'));
 assert.equal(calls.at(-1).data.args.offset,0);
 const toggle=checkbox('Automatikus Short a legjobb jelöltekből');toggle.checked=true;await toggle.onchange();
 assert.ok(calls.some(c=>c.data?.op==='watch_save'&&c.data.args.patch.auto_produce===true));
 nodes=flatten(box);
 await nodes.find(n=>n.textContent==='▶ Jelenet megtekintése').onclick();
 assert.ok(calls.some(c=>c.action==='open_artifact'&&c.data.id==='raw'));
 console.log('Watcher redraw while focused, today filter, automation, preview and production recovery passed.');
})().catch(e=>{console.error(e);process.exitCode=1;});
