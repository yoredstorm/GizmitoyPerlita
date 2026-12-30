import assert from "node:assert/strict";
import {test} from "node:test";
import {levelFromText,levelsFromMeters,follow} from "../web/src/live/voiceLevel.js";
import {stageState,moodFrom,activeCue} from "../web/src/live/stageEffects.js";
import {createTracker,commentKeys} from "../web/src/live/newItems.js";
import {addToast,kindOf,MAX_TOASTS} from "../web/src/live/toastStore.js";
import {lampNotice,commentNotices} from "../web/src/live/notices.js";
import {actionFor} from "../web/src/live/confirmLabels.js";

test("loudness comes only from measured meters",()=>{
  assert.equal(levelFromText("—"),0);assert.equal(levelFromText("-60.0 dBFS"),0);assert.equal(levelFromText("-10.0 dBFS"),1);
  assert.ok(levelFromText("-20.0 dBFS")>levelFromText("-35.0 dBFS"));
  const l=levelsFromMeters({gizmito:"-20.0 dBFS",perlita:"—",listener:"-25.0 dBFS",listenerName:"Intervención · Perlita"});
  assert.ok(l.gizmito>l.perlita&&l.perlita>0);
  assert.deepEqual(levelsFromMeters({gizmito:"—",perlita:"—",listener:"-25.0 dBFS",listenerName:"Intervención"}),{gizmito:0,perlita:0});
  assert.ok(follow(0,1)>1-follow(1,0),"attack is faster than release");
});
test("the cover follows who is audible, and lights both on a cut-in",()=>{
  assert.deepEqual(stageState({audible:["gizmito"],speaking:["gizmito"],scene:"Narración"}),{speaker:"gizmito",live:true,duo:false});
  assert.deepEqual(stageState({audible:["perlita"],speaking:["perlita"],scene:"Interrupción"}),{speaker:"perlita",live:true,duo:true});
  assert.deepEqual(stageState({audible:["gizmito","perlita"],speaking:[],scene:"Narración"}),{speaker:"perlita",live:true,duo:true});
  assert.equal(stageState({audible:["gizmito"],speaking:[],scene:"Reacción no verbal"}).duo,false);
  // Paused or without voices: last speaker, no volume claimed.
  assert.deepEqual(stageState({audible:[],speaking:["perlita"],scene:"Interrupción"}),{speaker:"perlita",live:false,duo:false});
  assert.equal(stageState({audible:[],speaking:[],scene:""}).speaker,"none");
});
test("emotion and tone set the character of the movement",()=>{
  assert.equal(moodFrom("Hablando · Asustado"),"calm");assert.equal(moodFrom("Hablando · Sorpresa"),"lively");
  assert.equal(moodFrom("Hablando · Neutral",""),"even");assert.equal(moodFrom("Hablando · Divertido","Susurro"),"calm");
  assert.equal(activeCue("SEÑAL MEDIDA · Risas + Lluvia"),"Risas + Lluvia");assert.equal(activeCue("Preparado · Risas"),"");
});
test("only new entries animate, and a rebuilt one resumes",()=>{
  let now=1000;const track=createTracker(()=>now,400);
  assert.deepEqual(track("a",["1","2"]),[null,null]);
  assert.deepEqual(track("a",["1","2","3"]),[null,null,0]);now+=150;
  assert.deepEqual(track("a",["1","2","3"]),[null,null,150]);now+=400;
  assert.deepEqual(track("a",["1","2","3"]),[null,null,null]);
  assert.deepEqual(track("b",["1"]),[null],"opening another episode is not news");
  assert.deepEqual(commentKeys(["Ana: hola","Leo: ya","Ana: hola"]),["2|Ana: hola","1|Leo: ya","1|Ana: hola"]);
});
test("notices stack up to three and errors outlast the rest",()=>{
  const add=(list,text,kind=kindOf(text))=>addToast(list,{id:text,text,kind});
  let list=add([],"No se pudo reproducir el efecto.");assert.equal(list[0].kind,"error");
  for(const t of ["Guion actualizado","Voces activadas","JSON copiado"])list=add(list,t);
  assert.equal(list.length,MAX_TOASTS);assert.deepEqual(list.map(t=>t.text),["No se pudo reproducir el efecto.","Voces activadas","JSON copiado"]);
  list=add(list,"JSON copiado");assert.equal(list.length,3);assert.equal(list[2].turn,1);
  assert.equal(kindOf("Pulsa reproducir para escuchar la muestra"),"info");
});
test("broadcast and comment changes are announced once and only for this episode",()=>{
  const at=(text,episode="e")=>({text,episode});
  assert.deepEqual(lampNotice(at("EN PAUSA"),at("ON AIR")),["Al aire","success"]);
  assert.deepEqual(lampNotice(at("ON AIR"),at("EN PAUSA")),["Emisión en pausa","info"]);
  assert.deepEqual(lampNotice(at("ON AIR"),at("FINALIZADO")),["Episodio terminado","success"]);
  assert.equal(lampNotice(at("EN PAUSA"),at("FINALIZADO","otro")),null);assert.equal(lampNotice(null,at("FINALIZADO")),null);
  const ana=status=>({"1|Ana":{name:"Ana",status}});
  assert.deepEqual(commentNotices({},ana("Pendiente")),[["Comentario de Ana recibido","info"]]);
  assert.deepEqual(commentNotices(ana("Pendiente"),ana("Atendido")),[["Respondieron a Ana","success"]]);
  assert.deepEqual(commentNotices(ana("Atendido"),ana("Atendido")),[]);
});
test("the accept button names what it does",()=>{
  assert.deepEqual(actionFor("¿Olvidar a Ana? Se borra toda su memoria."),{label:"Olvidar",danger:true});
  assert.equal(actionFor("¿Descartar los cambios del borrador?").label,"Descartar");
  assert.equal(actionFor("Hay hallazgos. ¿Deseas aprobar manualmente este guion?").label,"Aprobar");
  assert.equal(actionFor("Proponer una idea con IA consume tokens. ¿Continuar?").label,"Continuar");
});
