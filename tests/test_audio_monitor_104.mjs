import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
async function moduleFile(name){
  const s=await readFile(new URL("../app/static/"+name,import.meta.url),"utf8");
  return import("data:text/javascript;base64,"+Buffer.from(s).toString("base64"));
}
const {ScenePlayer,signalLevels,requiresScene,singleVoiceScene}=await moduleFile("scene-player.js");
const {waveform}=await moduleFile("audio-monitor.js");
const buffer=(values,rate=1000)=>({duration:values.length/rate,length:values.length,sampleRate:rate,numberOfChannels:1,getChannelData:()=>values});
const values=new Float32Array(1000);values.fill(.5,500,800);
const sound=buffer(values);
const voice=buffer(new Float32Array(1800).fill(.12));
const base={schema_version:"1.1",speaker:"gizmito",audio:{audio_url:"/voice",duration_seconds:1.8},studio_mix:true,sound_cues:[]};
assert.equal(requiresScene(base),true);
assert.equal(requiresScene({...base,studio_mix:false,sound_cues:[{}]}),true);
assert.equal(requiresScene({...base,studio_mix:false}),false);
const derived=singleVoiceScene(base);
assert.equal(derived.timeline[0].end_ms,1800);
assert.equal(base.timeline,undefined);
assert.throws(()=>singleVoiceScene({...base,sound_cues:[{}]}),/Falta la escena/);
assert.equal(waveform([{buffer:sound,start_ms:200,end_ms:500,source_start_ms:500,gain:.5}],1000,10).highs[2],.25);
assert.equal(waveform([{buffer:sound,start_ms:200,end_ms:500,source_start_ms:0,gain:.5}],1000,10).highs[2],0);
assert.ok(Math.abs(signalLevels(new Float32Array([.1,-.1])).rms+20)<.001);
assert.equal(signalLevels(new Float32Array(100)).peak,-100);
const starts=[];
const parameter=()=>({value:1,setTargetAtTime(){},setValueAtTime(){},linearRampToValueAtTime(){}});
class AudioNode{
  constructor(){this.gain=parameter();}
  connect(){} disconnect(){} stop(){}
  start(...args){starts.push(args);}
}
class Context{
  constructor(){this.state="running";this.currentTime=0;this.destination=new AudioNode();}
  createGain(){return new AudioNode();}
  createBufferSource(){return new AudioNode();}
  createDynamicsCompressor(){return Object.assign(new AudioNode(),{threshold:parameter(),knee:parameter(),ratio:parameter(),attack:parameter(),release:parameter()});}
  createAnalyser(){return Object.assign(new AudioNode(),{fftSize:2048,signal:0,getFloatTimeDomainData(a){a.fill(this.signal);}});}
}
globalThis.window={AudioContext:Context};
const player=new ScenePlayer();
player.effectBuffer=async id=>id==="knock_01"?sound:null;
const turn={...derived,sound_cues:[{category:"knock",asset_id:"knock_01",start_ms:500,duration_ms:300,source_start_ms:500,gain:.5},{category:"wind",asset_id:"wind_01",start_ms:1100,duration_ms:300,source_start_ms:0,gain:.5,bed:true}]};
assert.ok(await player.load(turn,{main:voice}));
assert.equal(player.cueTelemetry[1].status,"missing");
assert.equal(player.waveTracks().find(t=>t.lane==="effects").source_start_ms,500);
await player.play();
assert.deepEqual(starts[1].map(x=>Math.round(x*1000)),[545,500,300]);
player.clock.currentTime=.65;player.analysers.effects.signal=.1;player.sampleMeters();
assert.equal(player.cueState(player.cueTelemetry[0]),"signal");
assert.equal(player.cueTelemetry[0].observed,true);
player.setMix("effects",2);assert.equal(player.waveTracks().find(t=>t.lane==="effects").gain,1);
player.clock.currentTime=.95;player.sampleMeters();
assert.equal(player.cueState(player.cueTelemetry[0]),"observed");
player.reset();
assert.equal(player.cueTelemetry.length,0);
await player.load(turn,{main:voice});
await player.play();
player.setMix("effects",0);player.clock.currentTime=player.startedAt+.65;player.sampleMeters();
assert.equal(player.cueState(player.cueTelemetry[0]),"muted");
player.clock.currentTime=player.startedAt+1;player.sampleMeters();
assert.equal(player.cueState(player.cueTelemetry[0]),"muted");
player.pause();player.reset();
console.log("Monitor multipista: escena 1.1, offsets, waveform real, niveles, detección, archivos ausentes y mute OK.");
// Exercise the actual presentation controller, not just the DSP utilities.
const {AudioMonitor,LANES}=await moduleFile("audio-monitor.js");
class Element{
  constructor(){this.textContent="";this.children=[];this.style={};this.dataset={};this.classList={toggle(){}};this.clientWidth=200;this.clientHeight=32;}
  replaceChildren(...children){this.children=children;}
  append(...children){this.children.push(...children);}
  getContext(){return {scale(){},beginPath(){},moveTo(){},lineTo(){},stroke(){}};}
}
globalThis.document={createElement:()=>new Element()};
const fields=Object.fromEntries(["title","time","mode","listener","counts","cues","history"].map(k=>[k,Object.assign(new Element(),{dataset:{monitor:k}})]));
const rows=new Map();
const root={querySelectorAll:()=>Object.values(fields),querySelector:q=>{if(!rows.has(q))rows.set(q,new Element());return rows.get(q);}};
const monitor=new AudioMonitor(root,{knock:"Golpe",wind:"Viento"});
const withReport={...turn,index:4,sound_report:{requested:3,selected:2,placed:2,warnings:["Una propuesta descartada"]}};
await player.load(withReport,{main:voice});player.setMix("effects",1);await player.play();
player.clock.currentTime=player.startedAt+.65;player.analysers.effects.signal=.1;player.sampleMeters();
monitor.update(player,"ep",withReport);
assert.match(fields.counts.textContent,/Propuestos: 3.*Cargados: 1.*Con señal: 1/);
assert.match(fields.cues.children[0].children[1].textContent,/Señal medida/);
assert.match(fields.cues.children[1].children[1].textContent,/Archivo no disponible/);
assert.match(fields.history.textContent,/1\/2 efectos con señal/);
assert.equal(rows.get('[data-meter="effects"]').textContent,"-20.0 dBFS");
monitor.update(player,"ep",withReport,true);
assert.match(fields.mode.textContent,/mezcla única/);
assert.match(fields.counts.textContent,/Cargados: —/);
player.reset();
console.log("Interfaz del monitor: contadores, aviso de ausencia, medición, historial y modo servidor OK.");
// Scene director: continuous ambience uses the same real audio clock,
// repeats actual decoded samples, preserves phase and covers the pause.
const looped={...derived,timeline_duration_ms:1800,sound_tail_ms:400,sound_cues:[{
  category:"rain",asset_id:"rain_05",start_ms:0,duration_ms:2200,source_start_ms:0,
  loop_length_ms:1000,loop_phase_ms:500,gain:.5,bed:true,continuation:true,fade_in_ms:180,fade_out_ms:240
}]};
const loopWave=waveform([{buffer:sound,start_ms:0,end_ms:2200,source_start_ms:0,loop_length_ms:1000,loop_phase_ms:500,gain:.5}],2200,22);
assert.equal(loopWave.highs[0],.25);
assert.equal(loopWave.highs[4],0);
assert.equal(loopWave.highs[10],.25);
player.effectBuffer=async id=>id==="rain_05"?sound:null;
assert.ok(await player.load(looped,{main:voice}));
assert.equal(player.length,2.2);
await player.play();
const bedSource=player.sources.at(-1);
assert.equal(bedSource.loop,true);assert.equal(bedSource.loopStart,0);assert.equal(bedSource.loopEnd,1);
assert.equal(Math.round(starts.at(-1)[1]*1000),500);
assert.equal(Math.round(starts.at(-1)[2]*1000),2200);
assert.equal(player.waveTracks().find(t=>t.lane==="ambience").loop_phase_ms,500);
player.reset();
console.log("Director de escena: bucle, fase, forma de onda repetida y cobertura de pausa OK.");
