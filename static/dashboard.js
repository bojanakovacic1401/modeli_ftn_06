"use strict";
const $ = (id) => document.getElementById(id);
const colors = {PowerTransformer:"#087c78", Terminal:"#417cac", ConnectivityNode:"#c17a29", PowerTransformerEnd:"#8d65ac", RatioTapChanger:"#547a4c"};
const order = ["PowerTransformer","Terminal","ConnectivityNode","PowerTransformerEnd","RatioTapChanger"];
let state = null, positions = [], selected = "", busy = false;

async function request(path, options={}) {
  const r = await fetch(path, options);
  const data = await r.json();
  if (!r.ok) throw new Error(data.message + (data.detail?.errors ? "\n" + data.detail.errors.join("\n") : ""));
  return data;
}
function status(message, error=false) {
  $("status").textContent = message;
  $("status").classList.toggle("error", error);
}
async function action(fn) {
  if (busy) return;
  busy = true;
  const buttons = Array.from(document.querySelectorAll("button"));
  buttons.forEach(b => b.disabled = true);
  try { await fn(); } catch (e) {status(e.message,true);}
  finally {busy=false;buttons.forEach(b => b.disabled=false);}
}
function upload(path, input) {
  if (!input.files.length) throw new Error("Izaberi fajl.");
  const form = new FormData();form.append("file",input.files[0]);
  return request(path,{method:"POST",body:form});
}
function table(el, data, columns) {
  el.replaceChildren();
  if (!data.length) {const p=document.createElement("p"); p.className="empty";p.textContent="Nema rezultata.";el.append(p);return;}
  const t=document.createElement("table"), h=t.createTHead().insertRow();
  columns.forEach(([key,label])=>{const c=document.createElement("th");c.textContent=label;h.append(c);});
  const body=t.createTBody();
  data.forEach(row=>{const tr=body.insertRow();columns.forEach(([key])=>{const c=tr.insertCell();const v=row[key];c.textContent=Array.isArray(v)?v.join(", "):String(v??"–");});});
  el.append(t);
}
const short = (uri) => uri ? uri.split("#").pop() : "–";
async function refreshReport(){
  const name=$("report-select").value;
  const rows=await request("/reports/"+name);
  const cols={
    "type-counts":[["type","CIM tip"],["count","Instanci"]],
    "duplicate-names":[["name","Ime"],["count","Broj"],["resources","UID"]],
    "children-counts":[["parent","UID"],["name","Transformator"],["count","Terminali"],["children","UID terminala"]]
  };
  table($("report"),rows,cols[name]);
}
async function refresh(){
  state=await request("/ui/state");
  $("resource-count").textContent=state.resources.length;
  $("class-count").textContent=state.classes;
  $("triple-count").textContent=state.triples;
  $("version").textContent=short(state.version);
  $("profile-state").textContent=state.has_profile?"Učitan":"Nije učitan";
  $("shapes-state").textContent=state.has_shapes?"Aktivna":"Nisu učitana";
  const select=$("resource-select");
  select.replaceChildren(new Option("Svi resursi",""));
  state.resources.forEach(n=>select.add(new Option(n.uid+" · "+n.name,n.id)));
  selected=state.resources.some(n=>n.id===selected)?selected:"";
  select.value=selected;
  draw();
  const history=await request("/history?limit=1000");
  table($("history"),history.map(h=>({...h,id:short(h.id),supersedes:short(h.supersedes)})),
        [["id","Verzija"],["supersedes","Prethodna"],["description","Promena"],["forward","+"],["reverse","−"]]);
  await refreshReport();
  if(selected) await showResource(selected);
  else $("detail").textContent="Izaberi resurs u dijagramu za prikaz atributa i asocijacija.";
}
function draw(){
  if(!state)return;
  const canvas=$("graph"), ctx=canvas.getContext("2d"), types=[...new Set(state.resources.map(n=>n.type))];
  types.sort((a,b)=>(order.includes(a)?order.indexOf(a):99)-(order.includes(b)?order.indexOf(b):99)||a.localeCompare(b));
  const width=Math.max($("graph").parentElement.clientWidth-2,types.length*125,320);
  const groups=types.map(t=>state.resources.filter(n=>n.type===t));
  const height=Math.max(340,Math.max(0,...groups.map(g=>g.length))*43+68);
  const dpr=window.devicePixelRatio||1;canvas.width=width*dpr;canvas.height=height*dpr;
  canvas.style.width=width+"px";canvas.style.height=height+"px";
  ctx.scale(dpr,dpr);ctx.clearRect(0,0,width,height);positions=[];
  if(!types.length){ctx.fillStyle="#688085";ctx.font="14px system-ui";ctx.textAlign="center";ctx.fillText("Učitaj model električne mreže.",width/2,height/2);return;}
  const step=width/types.length;
  groups.forEach((group,i)=>group.forEach((n,j)=>positions.push({node:n,x:step*(i+.5),y:50+j*43,w:Math.min(step-15,128),h:27})));
  const pos=new Map(positions.map(p=>[p.node.id,p]));
  state.links.forEach(l=>{const a=pos.get(l.source),b=pos.get(l.target);if(!a||!b)return;
    const highlight=selected&&(l.source===selected||l.target===selected);
    ctx.strokeStyle=highlight?"#056f70":selected?"#e1e8e6":"#b8c9cc";ctx.lineWidth=highlight?2:0.9;
    ctx.beginPath();ctx.moveTo(a.x,a.y);ctx.bezierCurveTo((a.x+b.x)/2,a.y,(a.x+b.x)/2,b.y,b.x,b.y);ctx.stroke();});
  types.forEach((t,i)=>{ctx.font="600 10px system-ui";ctx.fillStyle=colors[t]||"#476c76";ctx.textAlign="center";ctx.fillText(t,step*(i+.5),20,step-8);});
  positions.forEach(p=>{const c=colors[p.node.type]||"#476c76";ctx.beginPath();ctx.roundRect(p.x-p.w/2,p.y-p.h/2,p.w,p.h,5);
    ctx.fillStyle=p.node.id===selected?c:"#ffffff";ctx.fill();ctx.strokeStyle=c;ctx.lineWidth=p.node.id===selected?2:1;ctx.stroke();
    ctx.font="600 11px system-ui";ctx.fillStyle=p.node.id===selected?"#fff":"#263f45";ctx.textAlign="center";ctx.fillText(p.node.uid,p.x,p.y+4,p.w-8);});
  $("legend").replaceChildren(...types.map(t=>{const s=document.createElement("span"),dot=document.createElement("span");dot.className="dot";dot.style.background=colors[t]||"#476c76";s.append(dot,document.createTextNode(t));return s;}));
}
async function showResource(id){
  selected=id;$("resource-select").value=id;draw();
  const div=$("detail");div.replaceChildren();
  if(!id){div.textContent="Izaberi resurs u dijagramu za prikaz atributa i asocijacija.";return;}
  const node=state.resources.find(n=>n.id===id);
  const data=await request("/resources/"+encodeURIComponent(node.uid));
  const head=document.createElement("strong");head.textContent=data.uid+" · "+node.name;div.append(head);
  const dl=document.createElement("dl");
  for(const [k,v] of Object.entries({...data.attributes,...data.associations,...data.enumerations})){
    const dt=document.createElement("dt"),dd=document.createElement("dd");dt.textContent=k;dd.textContent=Array.isArray(v)?v.join(", "):String(v);dl.append(dt,dd);
  }
  div.append(dl);
}
$("resource-select").addEventListener("change",()=>showResource($("resource-select").value).catch(e=>status(e.message,true)));
$("graph").addEventListener("click",e=>{const r=e.target.getBoundingClientRect(),x=e.clientX-r.left,y=e.clientY-r.top;const p=positions.find(p=>Math.abs(p.x-x)<=p.w/2&&Math.abs(p.y-y)<=p.h/2);if(p)showResource(p.node.id).catch(e=>status(e.message,true));});
window.addEventListener("resize",draw);
$("demo").addEventListener("click",()=>action(async()=>{if(state?.resources.length&&!confirm("Demo zamenjuje trenutni model i istoriju. Nastaviti?"))return;status("Učitavanje demo modela…");await request("/ui/demo",{method:"POST"});await refresh();status("Demo profil, model i SHACL pravila učitani.");}));
document.querySelectorAll("form.upload").forEach(f=>f.addEventListener("submit",e=>{e.preventDefault();action(async()=>{if(f.dataset.path==="/data"&&state?.resources.length&&!confirm("Novi model zamenjuje postojeći model i istoriju. Nastaviti?"))return;const r=await upload(f.dataset.path,f.querySelector("input"));await refresh();status(r.message+(r.conforms===false?" · SHACL prekršaji: "+r.report:""),r.conforms===false);});}));
$("preview").addEventListener("click",()=>action(async()=>{const r=await upload("/differences",$("diff-file"));$("diff-result").textContent=JSON.stringify(r,null,2);status(r.valid?"Promena je ispravna; model nije menjan.":"Promena nije validna.",!r.valid);}));
$("apply").addEventListener("click",()=>action(async()=>{const r=await upload("/differences/forward",$("diff-file"));$("diff-result").textContent=JSON.stringify(r,null,2);await refresh();status("Promena primenjena · "+short(r.version));}));
$("reverse").addEventListener("click",()=>action(async()=>{if(!confirm("Poništiti poslednju primenjenu promenu?"))return;const r=await request("/differences/reverse",{method:"POST"});await refresh();status("Promena poništena · "+short(r.version));}));
$("report-select").addEventListener("change",()=>refreshReport().catch(e=>status(e.message,true)));
$("query-run").addEventListener("click",()=>action(async()=>{const r=await request("/sparql?limit=100",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({query:$("query").value})});$("query-result").textContent=JSON.stringify(r,null,2);status("SPARQL upit izvršen.");}));
refresh().then(()=>status("Spremno.")).catch(e=>status(e.message,true));
