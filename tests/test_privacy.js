const vm=require("node:vm"),fs=require("node:fs"),assert=require("node:assert/strict");
const nodes={},events={};
const document={querySelectorAll:()=>[],getElementById:id=>nodes[id]??={
 close(){},classList:{toggle(){}},replaceChildren(){this.textContent=""}
}};
const context={document,window:{addEventListener:(k,v)=>events[k]=v},events,assert,
 ResizeObserver:class {observe(){}},fetch:()=>new Promise(()=>{}),AbortController,setTimeout,clearTimeout};
vm.runInNewContext(fs.readFileSync(__dirname+"/../app/dashboard/planner.js","utf8")+ `
;(async()=>{
 const ids=["visits","scheduleSummary","vehicle","maps","tip","fleetBody","details","source"];
 function fill(){
   raw=source=accessKey=$("key").value=$("file").value="private";
   data=result=points={private:true};
   for(const id of ids)$(id).textContent="private";
 }
 function check(){
   for(const id of ids)assert.equal($(id).textContent,"");
   assert.equal(accessKey+source+$("file").value+$("key").value,"");
   for(const v of [raw,result,points,data])assert.equal(v,null);
   assert.equal(requests.size,0);
 }
 fill();$("lock").onclick();check();
 for(const status of [401,403]){
   fill();fetch=async()=>({status});await runPlan();check();
 }
 let finish;
 fill();fetch=()=>new Promise(resolve=>finish=resolve);
 const req=runPlan();events.pagehide();finish({status:200,ok:true,json:async()=>({})});await req;check();
 $("file").files=[{name:"private",size:30,text:()=>new Promise(resolve=>finish=resolve)}];
 const read=$("file").onchange();lock();finish('{"customers":[],"depot":{}}');await read;check();
 const calls=[];
 fetch=async(path,options)=>{calls.push({path,options});return {status:429,ok:false,json:async()=>({})}};
 demo={input:{customers:[]}};data=demo.input;raw=JSON.stringify(data);
 await runPlan();
 assert.equal(calls.length,1);
 assert.equal(calls[0].path,"/v1/demo");
 assert.equal(calls[0].options.headers.Authorization,undefined);
 assert.equal(calls[0].options.body,undefined);
 $("access").showModal=()=>{};$("key").focus=()=>{};
 data=JSON.parse(raw);
 await runPlan();
 assert.equal(calls.length,2);
 assert.equal(calls[1].path,"/v1/optimize");
 assert.equal(calls[1].options.body,raw);
 assert.equal(calls[1].options.headers.Authorization,undefined);
 let asked=false;
 $("access").showModal=()=>{asked=true};
 await $("monitor").onclick();assert.equal(asked,true);
 document.createElement=()=>({append(){}});
 $("summaryValues").append=()=>{};$("counts").append=()=>{};
 $("stats").showModal=()=>{};
 accessKey="admin-test";
 fetch=async(path,options)=>{
   calls.push({path,options});
   return {status:200,ok:true,json:async()=>({requests:5,failed:1,mean_ms:3,fallback:1,uptime_seconds:8})};
 };
 await $("monitor").onclick();
 assert.equal(calls[2].options.headers.Authorization,"Bearer admin-test");
 assert.equal($("summary").hidden,false);
 await runPlan();
 assert.equal(calls[3].options.headers.Authorization,undefined);
 demo=null;lock();check();assert.equal($("summary").hidden,true);
})()`,context).then(()=>console.log("Privacy checks passed")).catch(e=>{console.error(e);process.exitCode=1});
