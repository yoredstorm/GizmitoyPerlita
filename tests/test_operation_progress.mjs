import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
const source=await readFile(new URL("../app/static/operation-progress.js",import.meta.url),"utf8");
const {OperationProgress,formatElapsed}=await import("data:text/javascript;base64,"+Buffer.from(source).toString("base64"));
class Element{
  constructor(){this.textContent="";this.hidden=false;this.children=[];this.dataset={};}
  addEventListener(name,fn){this[name]=fn;}
  replaceChildren(...nodes){this.children=nodes;}
  append(...nodes){this.children.push(...nodes);}
}
globalThis.document={createElement:()=>new Element()};
const fields=new Map();
const root=new Element();
root.querySelector=selector=>{
  if(!fields.has(selector))fields.set(selector,new Element());
  return fields.get(selector);
};
const field=name=>root.querySelector("[data-op='"+name+"']");
const wait=ms=>new Promise(r=>setTimeout(r,ms));
const until=async check=>{
  for(let i=0;i<100;i++){if(check())return;await wait(5);}
  assert.fail("UI condition not reached");
};
let now=0, pollCount=0, requests=0, failPoll=false, result;
let snapshot={status:"running",message:"DeepSeek está escribiendo el guion",detail:"Solicitud 1",provider:"Novita",wait_elapsed_ms:1000,wait_timeout_seconds:240,blocks:{ready:0,total:5},history:[{elapsed_ms:12,message:"Solicitud recibida"}]};
const monitor=new OperationProgress(root,{makeId:()=>"dummy-op",now:()=>now,pollMs:5,fetcher:async(url,options)=>{
  assert.equal(url,"/api/operations/dummy-op");assert.equal(options.cache,"no-store");pollCount++;
  if(failPoll)throw Error("network");
  return {ok:true,json:async()=>snapshot};
}});
const pending=monitor.run("Preparar guion",id=>{requests++;assert.equal(id,"dummy-op");return new Promise(resolve=>{result=resolve;});});
await until(()=>field("stage").textContent.includes("DeepSeek"));
assert.equal(root.hidden,false);
assert.equal(root.dataset.state,"running");
assert.equal(field("blocks").textContent,"0 de 5 bloques incorporados");
assert.match(field("wait").textContent,/Novita/);
assert.match(field("wait").textContent,/4:00/);
snapshot={...snapshot,message:"JEV revisa fidelidad",provider:"JEV",blocks:{ready:5,total:5}};
await until(()=>field("stage").textContent.includes("JEV"));
assert.equal(field("blocks").textContent,"5 de 5 bloques incorporados");
now=20000;failPoll=true;
await until(()=>field("connection").textContent.includes("temporalmente"));
assert.equal(field("elapsed").textContent,"0:20");
assert.equal(field("wait").hidden,true);
failPoll=false;
await until(()=>field("connection").textContent==="Seguimiento en tiempo real");
snapshot={...snapshot,status:"succeeded",history:[{elapsed_ms:12000,message:"Guion guardado"}]};
result({ok:true});
assert.deepEqual(await pending,{ok:true});
assert.equal(root.dataset.state,"success");
await until(()=>field("history-list").children[0]?.children[1]?.textContent==="Guion guardado");
assert.equal(requests,1);
assert.ok(pollCount>2);
field("close").click();assert.equal(root.hidden,true);
await assert.rejects(monitor.run("Afinar guion",async()=>{throw Error("Novita: error de formato");}),/error de formato/);
assert.equal(root.dataset.state,"error");
assert.match(field("detail").textContent,/error de formato/);
assert.equal(formatElapsed(65000),"1:05");
console.log("Controlador de seguimiento: espera, reloj, bloques, reconexión, éxito y error OK.");
