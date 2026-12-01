const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
class El{
 constructor(tag,text=''){this.tagName=tag;this.textContent=text;this.children=[];this.value='';this.style={};this.classList={toggle(){}};}
 append(...nodes){this.children.push(...nodes);}setAttribute(k,v){this[k]=v;}close(){this.closed=true;}addEventListener(){}
}
const modal=new El('dialog'),calls=[];let shown;
const context=vm.createContext({console,Date,Set,Object,Number,JSON,currentApp:'other',setInterval(){},setTimeout(){},document:{},
 $:()=>modal,el:(tag,cls,text)=>new El(tag,text),button:(text,fn)=>Object.assign(new El('button',text),{onclick:fn}),
 showModal:(title,body)=>{shown=body;},toast(){},act:async fn=>fn(),call:async(action,args)=>{calls.push(args);return {result:{message:'OK'}};}});
let source=fs.readFileSync(__dirname+'/web/publish_hub_ui.js','utf8');
source=source.replace(' const openHub=',' globalThis.dailyDialog=planDialog;\n const openHub=');
vm.runInContext(source,context);
const flatten=e=>[e,...e.children.flatMap(flatten)];
(async()=>{
 context.dailyDialog({id:'channel',label:'Channel',per_day:6,max_per_day:8});
 const inputs=flatten(shown).filter(e=>e.tagName==='input');
 assert.equal(inputs.length,1);assert.equal(inputs[0].type,'number');assert.equal(inputs[0].value,'6');
 assert.equal(inputs[0].max,'8');assert.equal(flatten(shown).filter(e=>e.tagName==='textarea').length,0);
 const save=flatten(shown).find(e=>e.textContent==='Mentés');
 inputs[0].value='9';await save.onclick();assert.equal(calls.length,0);
 inputs[0].value='2.5';await save.onclick();assert.equal(calls.length,0);
 inputs[0].value='3';await save.onclick();assert.equal(calls.length,1);
 assert.equal(calls[0].op,'publish_account_plan');assert.equal(calls[0].args.per_day,3);
 assert.equal(calls[0].args.slots,undefined);assert.equal(calls[0].args.every,undefined);assert.ok(modal.closed);
 console.log('Daily count UI: one numeric setting, validation and account-specific API payload passed.');
})().catch(e=>{console.error(e);process.exitCode=1;});
