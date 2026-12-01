const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
class El{
 constructor(tag,text=''){this.tagName=tag;this.textContent=text;this.children=[];this.value='';this.classList={toggle(){}};this.checked=false;}
 append(...nodes){this.children.push(...nodes);}prepend(n){this.children.unshift(n);}remove(){}addEventListener(){}close(){this.closed=true;}
}
const modal=new El('dialog'),calls=[];let shown;
const context=vm.createContext({console,Date,Set,Object,Number,JSON,currentApp:'publishing',setInterval(){},setTimeout(){},document:{},
 $:()=>modal,el:(tag,cls,text)=>new El(tag,text),button:(text,fn)=>Object.assign(new El('button',text),{onclick:fn}),
 showModal:(title,body)=>{shown=body;},toast(){},act:async fn=>fn(),call:async(action,args)=>{calls.push(args);return {result:args.op==='publish_music_catalog'?{available:0,catalog:{tracks:[]},official_source:'https://www.rockstargames.com/VI/music'}:{message:'OK'}};}});
let source=fs.readFileSync(__dirname+'/web/publish_hub_ui.js','utf8');source=source.replace(" const openHub=",' globalThis.testMusicDialog=musicDialog;\n const openHub=');vm.runInContext(source,context);
const flatten=e=>[e,...e.children.flatMap(flatten)];
(async()=>{
 await context.testMusicDialog();await flatten(shown).find(e=>e.textContent==='+ Zene hozzáadása').onclick();
 const inputs=flatten(shown).filter(e=>e.tagName==='input');inputs[0].value='Song';inputs[1].value='Artist';inputs[2].value='music/song.wav';inputs[4].value='12.5';
 inputs.filter(e=>e.type==='checkbox').forEach(e=>e.checked=true);
 await flatten(shown).find(e=>e.textContent==='Humor').onclick();
 await flatten(shown).find(e=>e.textContent==='Zenetár mentése').onclick();
 const saved=calls.find(c=>c.op==='publish_music_save').args.catalog.tracks[0];
 assert.equal(saved.file,'music/song.wav');assert.equal(saved.cue_seconds,12.5);assert.equal(saved.export_allowed,true);assert.equal(saved.gta6_confirmed,true);assert.deepEqual([...saved.moods],['comedy']);assert.ok(modal.closed);
 console.log('Music dialog: registration and save passed.');
})().catch(e=>{console.error(e);process.exitCode=1;});
