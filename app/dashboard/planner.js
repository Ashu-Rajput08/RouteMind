"use strict";
const $=id=>document.getElementById(id);
const paths={
 upload:"M12 16V3m-5 5 5-5 5 5M4 15v5h16v-5",
 download:"M12 3v13m-5-5 5 5 5-5M4 16v5h16v-5",
 play:"M7 4l12 8-12 8z",fit:"M4 9V4h5m6 0h5v5m0 6v5h-5m-6 0H4v-5",
 list:"M8 6h13M8 12h13M8 18h13M3 6h.2M3 12h.2M3 18h.2",
 van:"M2 17V6h12v11H8m-6 0h2m10-8h4l4 5v3h-2m-6 0h2M8 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0m12 0a2 2 0 1 1-4 0 2 2 0 1 1 4 0",
 route:"M7 6a2 2 0 1 1-4 0 2 2 0 1 1 4 0h10a3 3 0 0 1 0 6H7a3 3 0 0 0 0 6h10m4 0a2 2 0 1 1-4 0 2 2 0 1 1 4 0",
 down:"M3 6l7 7 4-4 7 8m0-6v6h-6",check:"M21 12a9 9 0 1 1-9-9m-4 8 4 4 9-10"
};
const icon=name=>'<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8"><path d="'+paths[name]+'"/></svg>';
document.querySelectorAll("[data-icon]").forEach(n=>n.innerHTML=icon(n.dataset.icon));
const colors=["#087c70","#4770db","#df7436","#8a55d6","#db497f","#0e95bd","#90a52b","#b67a13","#ad459d","#4953a4"];
const color=id=>colors[id-1]||"hsl("+id*137.5%360+" 60% 40%)";
const num=x=>x.toLocaleString("en-US",{minimumFractionDigits:1,maximumFractionDigits:1});
const van=id=>"Van "+String(id).padStart(2,"0");
let demo,data,result,raw,view="optimized",selected=0,zoom=1,pan=[0,0],points,source="Synthetic example",busy=false;
const routes=phase=>phase==="initial"?result.initial_routes:result.routes;
function notice(message="",error=false){
 $("notice").textContent=message;$("notice").hidden=!message;$("notice").classList.toggle("error",error);
}
function status(online){
 $("status").textContent=online?"API online":"API unavailable";
 $("status").classList.toggle("online",online);
}
function controls(){
 $("run").disabled=busy||!raw;$("upload").disabled=busy;$("reset").disabled=busy;
 $("runLabel").textContent=busy?"Optimizing…":"Optimize routes";
}
function download(name,obj){
 const a=document.createElement("a");
 a.href=URL.createObjectURL(new Blob([JSON.stringify(obj,null,2)],{type:"application/json"}));
 a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000);
}
function show(r,saved=false){
 result=r;view="optimized";selected=0;zoom=1;pan=[0,0];
 points=new Map([[0,data.depot],...data.customers.map(c=>[c.id,c])]);
 $("source").textContent=source+" · "+r.customers+" customers · "+(saved?"Saved plan":"Live API result");
 $("results").hidden=false;
 const metrics=[["Initial distance",num(r.initial_distance),"route"],["Optimized distance",num(r.final_distance),"check"],
 ["Distance saved",r.savings_pct.toFixed(2)+"%","down"],["Vans used",r.vans+" <small>/ "+data.fleet+"</small>","van"]];
 $("metrics").innerHTML=metrics.map(([label,value,symbol])=>'<div class="metric"><div class="label">'+label+'</div><strong>'+value+'</strong><i>'+icon(symbol)+'</i></div>').join("");
 $("model").textContent="Frozen PPO · 9802";
 $("details").innerHTML=[["Validation","Passed"],["Search",r.timing_ms.search+" / 120 ms"],["Pipeline",r.timing_ms.pipeline+" ms"],
 ["Repair turns",r.turns],["Fallback",r.fallback_used?"Used":"Unused"]].map(([k,v])=>"<div><span>"+k+"</span><strong>"+v+"</strong></div>").join("");
 render();
}
let epoch=0;
const requests=new Set();
function clearPlan(){
 epoch++;
 for(const controller of requests)controller.abort();
 requests.clear();
 data=result=raw=points=drag=null;selected=0;pan=[0,0];zoom=1;source="";busy=false;
 $("file").value="";$("phase").value="optimized";
 for(const id of ["sheet","import","stats","access"])$(id).close();
 for(const id of ["visits","scheduleSummary","vehicle","maps","tip","metrics","fleetBody","details","model","source","count","counts","uptime","keyError"])$(id).replaceChildren();
 $("key").value="";$("tip").hidden=true;$("results").hidden=true;
 $("reset").hidden=true;notice();controls();
}
function reset(){
 clearPlan();
 if(!demo)return;
 data=demo.input;raw=JSON.stringify(data);source="Synthetic example";$("reset").hidden=true;
 notice();show(demo.result,true);controls();
}
function render(){
 document.querySelectorAll("[data-view]").forEach(b=>b.setAttribute("aria-pressed",b.dataset.view===view));
 const list=routes(view);
 $("count").textContent=list.length;
 $("all").textContent=selected?"Show all":view==="initial"?"Initial":"Optimized";
 $("all").disabled=!selected;
 $("fleetBody").innerHTML=list.map(r=>'<button class="row" data-id="'+r.van+'" aria-pressed="'+(selected===r.van)+'"><i style="background:'+color(r.van)+'"></i><span>'+van(r.van)+'</span><span>'+num(r.distance)+' units</span><small>'+r.visits.length+' stops &nbsp; · &nbsp; Load '+r.load+' / '+data.capacity+'</small></button>').join("");
 document.querySelector(".mapCard").classList.toggle("comparing",view==="compare");
 draw();
}
function select(id){
 selected=selected===id?0:id;
 render();
 if(selected)$("fleetBody").querySelector('[data-id="'+selected+'"]')?.scrollIntoView({block:"nearest"});
}
function draw(){
 if(!result||$("results").hidden)return;
 $("tip").hidden=true;
 const modes=view==="compare"?["initial","optimized"]:[view];
 $("maps").innerHTML=modes.map(mode=>'<div class="plot" data-phase="'+mode+'">'+(modes.length===2?'<b>'+(mode==="initial"?"Initial":"Optimized")+'</b>':'')+'<svg role="img" aria-label="'+mode+' van routes"></svg></div>').join("");
 const xs=Array.from(points.values(),p=>p.x),ys=Array.from(points.values(),p=>p.y);
 const x=Math.min(...xs),y=Math.min(...ys),dx=Math.max(...xs)-x,dy=Math.max(...ys)-y;
 for(const plot of document.querySelectorAll(".plot")){
  const mode=plot.dataset.phase,w=plot.clientWidth,h=plot.clientHeight;
  const scale=Math.min((w-66)/Math.max(1,dx),(h-64)/Math.max(1,dy))*zoom;
  const pos=id=>{const p=points.get(id);return [w/2+pan[0]+(p.x-x-dx/2)*scale,h/2+pan[1]-(p.y-y-dy/2)*scale]};
  const order=routes(mode).slice().sort((a,b)=>Number(a.van===selected)-Number(b.van===selected));
  const opacity=r=>!selected||r.van===selected?1:0.12;
  let lines="",dots="";
  for(const r of order){
   const c=color(r.van),active=selected===r.van;
   lines+='<polyline class="line" data-van="'+r.van+'" points="'+r.stops.map(id=>pos(id).join(",")).join(" ")+'" fill="none" stroke="'+c+'" stroke-width="'+(active?3:2.1)+'" stroke-linejoin="round" opacity="'+opacity(r)*.85+'"/>';
   for(const v of r.visits){
    const [cx,cy]=pos(v.id);
    dots+='<circle data-van="'+r.van+'" data-customer="'+v.id+'" cx="'+cx+'" cy="'+cy+'" r="'+(active?6:4.6)+'" stroke="white" stroke-width="1.6" fill="'+c+'" opacity="'+opacity(r)+'"/>';
   }
  }
  const [a,b]=pos(0);
  plot.querySelector("svg").innerHTML=lines+dots+'<g transform="translate('+a+','+b+')" data-depot="1"><rect x="-11" y="-11" width="22" height="22" rx="5" fill="#14333d" stroke="white" stroke-width="2"/><path d="M-6 4V-2L0-6 6-2V4H-6M-2 4V0H2V4" fill="none" stroke="white" stroke-width="1.6"/></g>';
 }
}
let drag;
$("maps").onpointerdown=e=>{
 drag={x:e.clientX,y:e.clientY,origin:pan.slice(),id:Number(e.target.dataset.van)||0};
 $("maps").setPointerCapture(e.pointerId);
};
$("maps").onpointerup=e=>{
 if(!drag)return;
 const {x,y,id}=drag;drag=null;
 if(Math.hypot(e.clientX-x,e.clientY-y)<4&&id)select(id);
};
$("maps").onpointercancel=()=>drag=null;
$("maps").onpointermove=e=>{
 if(drag){
  pan=[drag.origin[0]+e.clientX-drag.x,drag.origin[1]+e.clientY-drag.y];draw();return;
 }
 const tip=$("tip"),id=Number(e.target.dataset.customer);
 if(!id&&!e.target.closest("[data-depot]")){tip.hidden=true;return}
 const r=$("maps").getBoundingClientRect();
 let text="Depot";
 if(id){
  const v=Number(e.target.dataset.van),c=points.get(id);
  const visit=routes(e.target.closest(".plot").dataset.phase).find(t=>t.van===v).visits.find(t=>t.id===id);
  text=van(v)+" · Customer "+id+"\nArrival "+visit.arrival+" · Load "+c.demand+"\nWindow "+c.ready+"–"+c.due;
 }
 tip.textContent=text;tip.hidden=false;
 tip.style.left=Math.max(0,Math.min(e.clientX-r.left+12,r.width-tip.offsetWidth-5))+"px";
 tip.style.top=Math.max(0,Math.min(e.clientY-r.top+12,r.height-tip.offsetHeight-5))+"px";
};
$("maps").onpointerleave=()=>$("tip").hidden=true;
$("plus").onclick=()=>{zoom=Math.min(6,zoom*1.3);draw()};
$("minus").onclick=()=>{zoom=Math.max(.7,zoom/1.3);draw()};
$("fit").onclick=()=>{zoom=1;pan=[0,0];draw()};
new ResizeObserver(draw).observe($("mapArea"));
$("fleetBody").onclick=e=>{const row=e.target.closest(".row");if(row)select(Number(row.dataset.id))};
$("all").onclick=()=>select(0);
document.querySelectorAll("[data-view]").forEach(b=>b.onclick=()=>{view=b.dataset.view;selected=0;render()});
function schedule(id){
 const list=routes($("phase").value);
 $("vehicle").replaceChildren(...list.map(r=>new Option(van(r.van),r.van)));
 const r=list.find(r=>r.van===id)||list[0];$("vehicle").value=r.van;
 $("scheduleSummary").textContent=num(r.distance)+" distance units · Load "+r.load+"/"+data.capacity+" · Depot return "+r.return_time;
 $("visits").innerHTML=r.visits.map((v,i)=>"<tr>"+[i+1,v.id,v.arrival,v.start,v.departure,points.get(v.id).demand].map(n=>"<td>"+n+"</td>").join("")+"</tr>").join("");
}
$("schedule").onclick=()=>{$("phase").value=view==="initial"?"initial":"optimized";schedule(selected);$("sheet").showModal()};
$("vehicle").onchange=$("phase").onchange=()=>schedule(Number($("vehicle").value));
$("close").onclick=()=>$("sheet").close();
$("export").onclick=()=>download("route-plan.json",result);
$("upload").onclick=()=>$("import").showModal();
$("cancel").onclick=()=>$("import").close();
$("browse").onclick=()=>$("file").click();
$("file").onchange=async()=>{
 const file=$("file").files[0];if(!file)return;
 const ticket=++epoch;
 $("file").value="";$("import").close();$("lock").hidden=false;
 try{
  if(file.size>65536)throw Error();
  const text=await file.text(),parsed=JSON.parse(text);
  if(ticket!==epoch)return;
  if(!Array.isArray(parsed?.customers)||!parsed.depot)throw Error();
  clearPlan();$("lock").hidden=false;
  data=parsed;raw=text;source=file.name;result=null;
  $("source").textContent=source+" · "+data.customers.length+" customers";
  $("results").hidden=true;$("reset").hidden=false;controls();
  notice("File ready. Select Optimize routes to validate and plan this delivery.");
 }catch{if(ticket===epoch)notice("Choose a JSON request up to 64 KiB with depot and customers. The previous plan is unchanged.",true)}
};
$("reset").onclick=reset;
$("sample").onclick=$("template").onclick=()=>{if(demo)download("synthetic-delivery.json",demo.input)};
let accessKey="";
function lock(){
 accessKey="";$("summary").hidden=true;$("summaryValues").replaceChildren();$("lock").hidden=true;reset();
}
function askKey(){
 $("keyError").textContent="";
 $("access").showModal();$("key").focus();
}
async function api(path,options={},key=""){
 const controller=new AbortController(),ticket=epoch;
 requests.add(controller);
 const timer=setTimeout(()=>controller.abort(),30000);
 try{
  const r=await fetch(path,{...options,redirect:"error",cache:"no-store",signal:controller.signal,
                            headers:{...options.headers,...(key?{Authorization:"Bearer "+key}:{})}});
  if(ticket!==epoch)return null;
  if(r.status===401||r.status===403){
   lock();notice("Access denied. Local data cleared. Unlock again to continue.",true);return null;
  }
  const payload=await r.json();
  if(ticket!==epoch)return null;
  return {ok:r.ok,payload};
 }finally{clearTimeout(timer);requests.delete(controller)}
}
function stats(data,open=true){
 const seconds=data.uptime_seconds;
 const uptime=Math.floor(seconds/3600)+"h "+Math.floor(seconds%3600/60)+"m "+seconds%60+"s";
 const headline={"Planning requests":data.requests,"Average planning time":data.mean_ms==null?"—":data.mean_ms+" ms",
 "Failed requests":data.failed,"Fallback used":data.fallback,"API uptime":uptime};
 $("summaryValues").replaceChildren();
 for(const [name,value] of Object.entries(headline)){
  const item=document.createElement("div"),label=document.createElement("dt"),v=document.createElement("dd");
  label.textContent=name;v.textContent=value;item.append(label,v);$("summaryValues").append(item);
 }
 $("summary").hidden=false;
 $("uptime").textContent="Running for "+data.uptime_seconds+" seconds · "+data.sample_count+" timed plans";
 const entries={...headline,"Plans completed":data.plans,
 "Search over 120 ms":data.search_over,"Pipeline over 120 ms":data.pipeline_over,

 "95th percentile":data.p95_ms==null?"—":data.p95_ms+" ms",
 "Invalid requests":data.invalid,"Access denied":data.denied,"Busy or rate limited":data.limited};
 $("counts").replaceChildren();
 for(const [name,value] of Object.entries(entries)){
  const label=document.createElement("dt"),v=document.createElement("dd");
  label.textContent=name;v.textContent=value;$("counts").append(label,v);
 }
 if(open&&!$("stats").open)$("stats").showModal();
}
$("lock").onclick=lock;
window.addEventListener("pagehide",lock);
$("cancelAccess").onclick=()=>$("access").close();
$("access").onclose=()=>{$("key").value=""};
$("closeStats").onclick=()=>$("stats").close();
$("unlock").onsubmit=async e=>{
 e.preventDefault();
 const ticket=epoch;
 const key=$("key").value.trim();$("key").value="";
 if(!/^[a-f0-9]{64}$/.test(key)){$("keyError").textContent="Enter the 64-character key.";return}
 try{
  const response=await api("/v1/metrics",{},key);
  if(!response||ticket!==epoch)return;
  if(!response.ok){$("keyError").textContent="Access unavailable.";return}
  const data=response.payload;
  if(!$("access").open)return;
  accessKey=key;$("lock").hidden=false;$("access").close();status(true);
  stats(data);
 }catch{if(ticket===epoch)$("keyError").textContent="API unavailable."}
};
async function refreshStats(open=true){
 if(!accessKey)return askKey();
 const ticket=epoch;
 try{
  const r=await api("/v1/metrics",{},accessKey);
  if(!r||ticket!==epoch)return;
  if(!r.ok)throw Error();
  stats(r.payload,open);status(true);
 }catch{if(ticket===epoch){$("stats").close();status(false);notice("Monitoring is unavailable.",true)}}
};
$("monitor").onclick=$("refresh").onclick=()=>refreshStats();
$("refreshSummary").onclick=()=>refreshStats(false);
async function runPlan(){
 if(busy||!raw)return;
 const sample=!!demo && data===demo.input;

 const ticket=epoch;
 busy=true;controls();notice("Planning routes…");
 try{
  const response=sample?await api("/v1/demo",{method:"POST"},""):
    await api("/v1/optimize",{method:"POST",headers:{"Content-Type":"application/json"},body:raw});
  if(!response||ticket!==epoch)return;
  if(accessKey)refreshStats(false);
  const r=response.payload;status(true);
  if(!response.ok){notice(r.message||"Request failed.",true);return}
  show(r);$("reset").hidden=false;notice("Plan verified. All "+r.customers+" customers are served.");
 }catch{if(ticket===epoch){status(false);notice("Could not reach the planner. Check the API and try again.",true)}}
 finally{if(ticket===epoch){busy=false;controls()}}
}
$("run").onclick=runPlan;
async function start(){
 try{
  const response=await fetch("/example.json");demo=await response.json();if(!epoch)reset();
  const health=await (await fetch("/health")).json();status(health.status==="ready");
 }catch{status(false);notice("The saved example or API is unavailable. You can import a JSON file.",true)}
}
start();
