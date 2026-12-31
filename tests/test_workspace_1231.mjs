import assert from "node:assert/strict";
import {initialWorkspace,StudioWorkspace,revealInvalid} from "../app/static/workspace.js";
import {readEpisodeRequest} from "../app/static/setup-form.js";
assert.equal(initialWorkspace(null),"prepare");
assert.equal(initialWorkspace({plan:{approved:false},status:"ready"}),"prepare");
assert.equal(initialWorkspace({plan:{approved:true},status:"ready"}),"live");
assert.equal(initialWorkspace({plan:{approved:true},status:"finished"}),"review");

const steps=["prepare","live","review"];
const panelsNames=["prepare","live","audio","review"];
function element(dataset){
  return {dataset,hidden:false,tabIndex:0,attrs:{},classList:{toggle(){}},
    setAttribute(k,v){this.attrs[k]=v;},addEventListener(k,v){this[k]=v;},focus(){this.focused=true;}};
}
const tabs=steps.map(x=>element({studioTab:x}));
const panels=panelsNames.map(x=>element({studioPanel:x}));
const mix=element({});
mix.id="tab-audio";
const root={dataset:{},querySelectorAll(s){
  if(s==="[data-studio-tab]")return tabs;
  if(s==="[data-studio-panel]")return panels;
  if(s==="[data-workspace-jump]")return [];
  return [];
},querySelector(s){return s==="#tab-audio"?mix:null;}};
const workspace=new StudioWorkspace(root);
assert.equal(root.dataset.workspace,"prepare");
workspace.open("live");
assert.equal(tabs[1].attrs["aria-selected"],"true");
assert.equal(panels[1].hidden,false);assert.equal(panels[0].hidden,true);
tabs[1].keydown({key:"ArrowRight",preventDefault(){}});
assert.equal(workspace.active,"review");assert.equal(tabs[2].focused,true);
assert.equal(workspace.open("audio"),true);assert.equal(workspace.active,"audio");
assert.equal(panels[2].hidden,false);assert.equal(panels[1].hidden,false);
assert.equal(workspace.open("unknown"),false);assert.equal(workspace.active,"audio");
workspace.open("review");assert.equal(panels[2].hidden,true);assert.equal(panels[3].hidden,false);
const detail={tagName:"DETAILS",open:false,parentElement:null};revealInvalid({parentElement:detail});assert.equal(detail.open,true);

const values={
 title:"Test",guide:"Guía de prueba",mode:"demo","turns-per-beat":"3",genre:"casual","source-mode":"podcast",
 narrator:"gizmito","source-kind":"topic","voice-direction":"expressive","podcast-rhythm":"dynamic",
 "podcast-execution":"organic","sound-level":"50","audience-mode":"auto","target-minutes":"10","extra-exchanges":"2"
};
const fields={
 "audio-create":true,"dynamic-create":true,"audience-intelligence":true,"autonomous-studio":true,
 "conversational-audio":true,"natural-turntaking":true,"fluid-create":true,"sound-create":true,"memory-create":true
};
const row={querySelectorAll:()=>Object.entries({product:"Al Toque",phrase:"Exacto",benefits:"Beneficios",placement:"middle"}).map(([field,value])=>({dataset:{field},value}))};
const form={getElementById(id){if(id==="promotion-fields")return {children:[row]};return {value:values[id],checked:!!fields[id]};}};
let req=readEpisodeRequest(form);
assert.equal(req.autonomous_studio,true);assert.equal(req.extra_exchanges,2);assert.equal(req.target_minutes,10);assert.equal(req.sound_level,.5);assert.equal(req.promotions[0].phrase,"Exacto");
values["source-mode"]="guide";req=readEpisodeRequest(form);
assert.equal(req.autonomous_studio,false);assert.equal(req.natural_turntaking,false);assert.equal(req.promotions,undefined);
console.log("Navegación, teclado, validación y contrato de configuración: OK.");
