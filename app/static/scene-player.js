/** Web Audio transport. Both channels share one AudioContext clock.
 * Every event is scheduled at an absolute scene position; pause/resume
 * reconstructs the remaining sources from the same offsets, without TTS.
 */
const YIELD_FADE=.17,RESUME_FADE=.12,LISTENER_IN=.05,LISTENER_OUT=.07;
const EDGE_FADE=.012,JOIN_RAMP=.08,LEGACY_DUCK=.09,SOLO_HEADROOM=.95,MIX_HEADROOM=.75;
const EFFECT_CACHE_LIMIT=32,EFFECT_START_BUDGET_MS=150;

function voiced(events){
  return events.filter(e=>e.channel&&e.end_ms>e.start_ms);
}
function overlaps(a,b){
  return a.start_ms<b.end_ms&&b.start_ms<a.end_ms;
}
function sceneHasOverlap(events){
  const tracks=voiced(events);
  return tracks.some(a=>tracks.some(b=>a!==b&&a.channel!==b.channel&&overlaps(a,b)));
}
function neighbor(events,event,side){
  return voiced(events).find(e=>e.channel===event.channel&&(side==="prev"?e.end_ms===event.start_ms:e.start_ms===event.end_ms));
}
function yieldsFloor(events,event){
  return event.channel==="main"&&voiced(events).some(e=>e.channel==="listener"&&e.start_ms>=event.end_ms-1&&e.start_ms-event.end_ms<=200);
}
function duckedByListener(events,event){
  return event.channel==="main"&&voiced(events).some(e=>e.channel==="listener"&&!["backchannel","cut_in"].includes(e.kind)&&overlaps(event,e));
}
function effectiveLevel(event,events,overlap){
  const level=event.gain*(overlap?MIX_HEADROOM:SOLO_HEADROOM);
  return duckedByListener(events,event)?Math.min(level,LEGACY_DUCK):level;
}

// A sound-enabled classic (1.1) turn also has a server scene.
export function requiresScene(turn){
  return Boolean(turn.studio_mix||turn.sound_cues?.length||["1.2","1.3","1.4"].includes(turn.schema_version));
}
export function singleVoiceScene(turn){
  if(turn.timeline?.length)return turn;
  if(turn.sound_cues?.length||turn.interaction?.audio)throw new Error("Falta la escena con pistas adicionales; vuelve a cargar el turno.");
  const length=Math.round(turn.audio.duration_seconds*1000);
  return {...turn,timeline_duration_ms:length,timeline:[{kind:"speech",channel:"main",character:turn.speaker,start_ms:0,end_ms:length,source_start_ms:0,gain:(turn.voice_plan?.output_gain??1)*(turn.audio.normalization_gain??1)}]};
}

// Relative envelope in milliseconds. The opening duck finishes at
// the welcome; the final fade is independent. FFmpeg uses the same times.
export function productionEnvelope(cue,duration=cue.duration_ms){
  const total=Math.max(0,duration),fi=Math.min(total/3,cue.fade_in_ms??25);
  const duck=cue.duck_gain<1&&cue.duck_end_ms>cue.duck_start_ms;
  const d0=duck?Math.max(fi,Math.min(total,cue.duck_start_ms)):fi;
  const d1=duck?Math.max(d0,Math.min(total,cue.duck_end_ms)):d0;
  const held=duck?cue.duck_gain:1;
  const fo=Math.min(Math.max(0,total-d1),cue.fade_out_ms??65);
  const points=[[0,0],[fi,1],[d0,1],[d1,held],[total-fo,held],[total,0]];
  const merged=[];for(const pt of points){if(merged.length&&merged.at(-1)[0]===pt[0])merged[merged.length-1]=pt;else merged.push(pt);}
  return merged;
}
export function envelopeLevel(points,ms){
  if(ms<=points[0][0])return points[0][1];
  for(let i=1;i<points.length;i++){
    const [x,y]=points[i], [a,b]=points[i-1];
    if(ms<=x)return b+(y-b)*((ms-a)/(x-a));
  }
  return points.at(-1)[1];
}

export function cueEnvelope(cue){
  return cue.gain_envelope?.length?cue.gain_envelope:
    ["opening","closing"].includes(cue.production)?productionEnvelope(cue):null;
}
// A local optional effect may not block a ready voice. Pending downloads
// can finish in the cache for later turns, but never start mid-cue.
export async function readyWithin(promises,budget=EFFECT_START_BUDGET_MS){
  let timer;
  try{await Promise.race([Promise.allSettled(promises),new Promise(resolve=>timer=setTimeout(resolve,budget))]);}
  finally{clearTimeout(timer);}
}

export function signalLevels(samples){
  let sum=0,peak=0;
  for(const x of samples){sum+=x*x;peak=Math.max(peak,Math.abs(x));}
  const db=x=>x>0?Math.max(-100,20*Math.log10(x)):-100;
  return {rms:db(Math.sqrt(sum/Math.max(1,samples.length))),peak:db(peak)};
}

export class ScenePlayer {
  constructor({onUpdate,onEnded,onStarted}={}) {
    this.onUpdate=onUpdate;this.onEnded=onEnded;this.onStarted=onStarted;
    this.epoch=0;this.sources=[];this.running=false;this.offset=0;this.length=0;
    this.buffers={};this.effectBuffers={};this.assetCache=new Map();this.decodedEffects=new Map();this.mix={gizmito:1,perlita:1,effects:1,ambience:1};this.buses={};this.analysers={};this.meterBuffers={};this.meters={};this.cueTelemetry=[];this.events=[];this.turn=null;this.clock=null;this.interval=null;this.endTimer=null;this.startTimer=null;
  }
  async unlock() {
    if(!this.clock){
      const AC=window.AudioContext||window.webkitAudioContext;
      if(!AC)throw new Error("El navegador no admite reproducción multicanal.");
      this.clock=new AC();
      this.master=this.clock.createDynamicsCompressor();
      this.master.threshold.value=-3;this.master.knee.value=3;
      this.master.ratio.value=12;this.master.attack.value=.003;this.master.release.value=.10;
      this.master.connect(this.clock.destination);
      for(const [name,value] of Object.entries(this.mix)){
        const node=this.clock.createGain();node.gain.value=value;this.buses[name]=node;
        const meter=this.clock.createAnalyser();meter.fftSize=2048;node.connect(meter);
        this.analysers[name]=meter;this.meterBuffers[name]=new Float32Array(meter.fftSize);
        if((name==="gizmito"||name==="perlita")&&this.clock.createStereoPanner){
          const pan=this.clock.createStereoPanner();pan.pan.value=name==="gizmito"?-.16:.16;
          meter.connect(pan);pan.connect(this.master);
        }else meter.connect(this.master);
      }
    }
    if(this.clock.state!=="running")await this.clock.resume();
  }
  setMix(name,value){
    if(!(name in this.mix))return;
    this.mix[name]=Math.max(0,Math.min(name==="effects"?2:name==="ambience"?1.5:1,value));
    const bus=this.buses[name];if(bus)bus.gain.setTargetAtTime(this.mix[name],this.clock.currentTime,.03);
    this.update();
  }
  async effectBuffer(id){
    if(!/^[a-z_]+_[0-9]{2}$/.test(id))return null;
    if(this.decodedEffects.has(id)){
      const b=this.decodedEffects.get(id);this.decodedEffects.delete(id);this.decodedEffects.set(id,b);
      return b;
    }
    if(!this.assetCache.has(id)){
      const job=this.decodeUrl("/assets/sfx/"+id+".mp3",5000).then(buffer=>{
        this.decodedEffects.set(id,buffer);
        while(this.decodedEffects.size>EFFECT_CACHE_LIMIT)this.decodedEffects.delete(this.decodedEffects.keys().next().value);
        return buffer;
      }).catch(()=>null).finally(()=>this.assetCache.delete(id));
      this.assetCache.set(id,job);
    }
    return this.assetCache.get(id);
  }
  stopEffectPreview(){
    if(this.effectPreview){try{this.effectPreview.stop();}catch{}this.effectPreview.disconnect();this.effectPreview=null;}
  }
  async previewEffect(id,level=1){
    this.stopEffectPreview();await this.unlock();
    const buffer=await this.effectBuffer(id);if(!buffer)throw new Error("No se pudo cargar el efecto.");
    const source=this.clock.createBufferSource(),gain=this.clock.createGain();
    source.buffer=buffer;gain.gain.value=level;source.connect(gain);gain.connect(this.master);
    this.effectPreview=source;source.onended=()=>{source.disconnect();gain.disconnect();if(this.effectPreview===source)this.effectPreview=null;};source.start();
  }
  async decodeUrl(url,timeout=0){
    const controller=timeout?new AbortController():null;
    const timer=controller?setTimeout(()=>controller.abort(),timeout):null;
    try{
      const res=await fetch(url,controller?{signal:controller.signal}:undefined);
      if(!res.ok)throw new Error("No se pudo cargar una pista de la escena.");
      return await this.clock.decodeAudioData(await res.arrayBuffer());
    }finally{clearTimeout(timer);}
  }
  async decodeBytes(bytes){
    await this.unlock();
    return this.clock.decodeAudioData(bytes.slice(0));
  }
  async load(turn, prepared=null) {
    this.reset();const epoch=this.epoch;
    await this.unlock();
    const effectIds=[...new Set((turn.sound_cues||[]).map(c=>c.asset_id))],effects={};
    const requests=effectIds.map(async id=>{const b=await this.effectBuffer(id);if(b)effects[id]=b;});
    let buffers=prepared;
    if(!buffers){
      const urls={main:turn.audio.audio_url};
      if(turn.timeline.some(e=>e.channel==="listener")){
        if(!turn.interaction?.audio)throw new Error("Falta el audio de la reacción.");
        urls.listener=turn.interaction.audio.audio_url;
      }
      const entries=await Promise.all(Object.entries(urls).map(async ([channel,url])=>[channel,await this.decodeUrl(url)]));
      buffers=Object.fromEntries(entries);
    }
    // Voice was downloaded/decoded in parallel. Do not wait seconds for
    // a missing optional effect, nor mutate the published scene late.
    if(turn.sound_policy_version==="scene_v2")await readyWithin(requests);
    else await Promise.all(requests);
    if(epoch!==this.epoch)return false;
    this.effectBuffers={...effects};
    this.buffers=buffers;
    this.events=turn.timeline;
    this.length=(turn.timeline_duration_ms+(turn.sound_tail_ms||0))/1000;
    this.turn=turn;this.offset=0;
    this.cueTelemetry=(turn.sound_cues||[]).map(c=>({cue:c,status:this.effectBuffers[c.asset_id]?"ready":this.assetCache.has(c.asset_id)?"late":"missing",observed:false,wasMuted:false,peak:-100,rms:-100}));
    this.update();
    return true;
  }
  get position(){
    if(!this.running)return this.offset;
    return Math.min(this.length,this.offset+Math.max(0,this.clock.currentTime-this.startedAt));
  }
  get active(){
    const ms=this.position*1000;
    return this.events.filter(e=>e.start_ms<=ms&&ms<e.end_ms);
  }
  clearSources(){
    clearInterval(this.interval);clearInterval(this.meterInterval);this.meterInterval=null;clearTimeout(this.endTimer);clearTimeout(this.startTimer);this.interval=null;this.endTimer=null;this.startTimer=null;
    for(const source of this.sources){try{source.stop();}catch{}source.disconnect();}
    this.sources=[];
  }
  async play(){
    if(!this.turn||this.running)return;
    const epoch=this.epoch;
    await this.unlock();
    if(epoch!==this.epoch||this.running)return;
    if(this.offset>=this.length-.001){
      this.offset=0;
      this.cueTelemetry=this.cueTelemetry.map(t=>({...t,status:this.effectBuffers[t.cue.asset_id]?"ready":"missing",observed:false,wasMuted:false,peak:-100,rms:-100}));
    }
    this.startedAt=this.clock.currentTime+.045;
    this.running=true;
    const overlap=sceneHasOverlap(this.events);
    for(const event of this.events){
      if(!event.channel)continue;
      const start=event.start_ms/1000,end=event.end_ms/1000;
      const from=Math.max(start,this.offset);
      if(end<=from)continue;
      const buffer=this.buffers[event.channel];
      if(!buffer)continue;
      const sourceOffset=event.source_start_ms/1000+from-start;
      const span=Math.min(end-from,buffer.duration-sourceOffset);
      if(span<=0)continue;
      const when=this.startedAt+from-this.offset;
      const source=this.clock.createBufferSource(),gain=this.clock.createGain();
      source.buffer=buffer;source.connect(gain);gain.connect(this.buses[event.character]||this.master);
      const prev=neighbor(this.events,event,"prev"),next=neighbor(this.events,event,"next");
      const level=effectiveLevel(event,this.events,overlap);
      const pausedInside=from>start+.0005;
      let startLevel=0,fadeIn=EDGE_FADE,fadeOut=EDGE_FADE;
      if(pausedInside)fadeIn=EDGE_FADE;
      else if(prev){startLevel=effectiveLevel(prev,this.events,overlap);fadeIn=JOIN_RAMP;}
      else if(event.kind==="resume")fadeIn=RESUME_FADE;
      else if(event.channel==="listener")fadeIn=LISTENER_IN;
      if(next)fadeOut=0;
      else if(event.channel==="main"&&voiced(this.events).some(e=>e.kind==="cut_in"&&overlaps(event,e)))fadeOut=.04;
      else if(yieldsFloor(this.events,event))fadeOut=YIELD_FADE;
      else if(event.channel==="listener")fadeOut=LISTENER_OUT;
      fadeIn=Math.min(fadeIn,span/2);fadeOut=Math.min(fadeOut,span/2);
      if(fadeIn+fadeOut>span){const scale=span/(fadeIn+fadeOut);fadeIn*=scale;fadeOut*=scale;}
      gain.gain.setValueAtTime(startLevel,when);
      if(fadeIn>0)gain.gain.linearRampToValueAtTime(level,when+fadeIn);
      else gain.gain.setValueAtTime(level,when);
      if(fadeOut>0){
        gain.gain.setValueAtTime(level,when+Math.max(fadeIn,span-fadeOut));
        gain.gain.linearRampToValueAtTime(0,when+span);
      }else gain.gain.setValueAtTime(level,when+span);
      source.onended=()=>{source.disconnect();gain.disconnect();};
      source.start(when,sourceOffset,span);
      this.sources.push(source);
    }
    for(const telemetry of this.cueTelemetry){
      const cue=telemetry.cue;
      const buffer=this.effectBuffers[cue.asset_id];if(!buffer)continue;
      const start=cue.start_ms/1000,end=(cue.start_ms+cue.duration_ms)/1000;
      const from=Math.max(start,this.offset);if(end<=from)continue;
      const region=(cue.source_start_ms||0)/1000;
      const loop=Math.min((cue.loop_length_ms||0)/1000,buffer.duration-region);
      const looping=loop>0;
      const offset=region+(looping?(((cue.loop_phase_ms||0)/1000+from-start)%loop):from-start);
      const span=looping?end-from:Math.min(end-from,buffer.duration-offset);if(span<=0){telemetry.status="empty";continue;}
      const when=this.startedAt+from-this.offset,source=this.clock.createBufferSource(),gain=this.clock.createGain();
      source.buffer=buffer;
      if(looping){source.loop=true;source.loopStart=region;source.loopEnd=region+loop;}
      source.connect(gain);gain.connect(this.buses[cue.bed?"ambience":"effects"]);
      const points=cueEnvelope(cue);
      if(points){
        const elapsed=(from-start)*1000;
        gain.gain.setValueAtTime(cue.gain*envelopeLevel(points,elapsed),when);
        for(const [at,level] of points)if(at>elapsed&&at<=elapsed+span*1000+.1)gain.gain.linearRampToValueAtTime(cue.gain*level,when+(at-elapsed)/1000);
      }else{
        const fadeIn=Math.min(from>start+.001 ? .05 : (cue.fade_in_ms??(cue.bed?120:25))/1000,span/3),fadeOut=Math.min((cue.fade_out_ms??(cue.bed?120:65))/1000,span/3);
        gain.gain.setValueAtTime(0,when);gain.gain.linearRampToValueAtTime(cue.gain,when+fadeIn);
        gain.gain.setValueAtTime(cue.gain,when+span-fadeOut);gain.gain.linearRampToValueAtTime(0,when+span);
      }
      source.onended=()=>{source.disconnect();gain.disconnect();};
      try{source.start(when,offset,span);telemetry.status="scheduled";this.sources.push(source);}
      catch{telemetry.status="error";source.disconnect();gain.disconnect();}
    }
    this.startTimer=setTimeout(()=>{if(this.running&&epoch===this.epoch)this.onStarted?.();},Math.max(0,(this.startedAt-this.clock.currentTime)*1000));
    this.update();
    this.interval=setInterval(()=>this.update(),80);
    this.meterInterval=setInterval(()=>this.sampleMeters(),20);
    this.scheduleEnd();
  }
  scheduleEnd(){
    clearTimeout(this.endTimer);
    if(!this.running)return;
    this.endTimer=setTimeout(()=>{
      // An AudioContext may be suspended by the OS; use its clock rather
      // than wall time to decide that a scene has finished.
      if(this.position<this.length-.015){this.scheduleEnd();return;}
      const drift=Math.max(0,this.clock.currentTime-(this.startedAt+this.length-this.offset))*1000;
      const endedAt=performance.now()-drift;
      this.offset=this.length;this.running=false;this.clearSources();this.update();this.onEnded?.(endedAt);
    },Math.max(30,(this.length-this.position)*1000+55));
  }
  waveTracks(){
    const overlap=sceneHasOverlap(this.events);
    const speech=this.events.filter(e=>e.channel&&this.buffers[e.channel]).map(e=>({
      lane:e.channel==="listener"?"listener":e.character,bus:e.character,
      buffer:this.buffers[e.channel],start_ms:e.start_ms,end_ms:e.end_ms,source_start_ms:e.source_start_ms||0,
      gain:effectiveLevel(e,this.events,overlap)*(this.mix[e.character]??1)
    }));
    return speech.concat((this.turn?.sound_cues||[]).filter(c=>this.effectBuffers[c.asset_id]).map(c=>({
      lane:c.bed?"ambience":"effects",bus:c.bed?"ambience":"effects",buffer:this.effectBuffers[c.asset_id],
      start_ms:c.start_ms,end_ms:c.start_ms+c.duration_ms,source_start_ms:c.source_start_ms||0,
      gain:c.gain*this.mix[c.bed?"ambience":"effects"],loop_length_ms:c.loop_length_ms||0,loop_phase_ms:c.loop_phase_ms||0,envelope:cueEnvelope(c),cue:c
    })));
  }
  sampleMeters(){
    const silent={rms:-100,peak:-100};
    this.meters={};
    for(const [name,meter] of Object.entries(this.analysers)){
      if(!this.running||this.clock.state!=="running"){this.meters[name]=silent;continue;}
      const samples=this.meterBuffers[name];meter.getFloatTimeDomainData(samples);
      this.meters[name]=signalLevels(samples);
    }
    if(!this.running||this.clock.currentTime<this.startedAt)return;
    const ms=this.position*1000;
    for(const t of this.cueTelemetry){
      const c=t.cue,bus=c.bed?"ambience":"effects";
      if(t.status!=="scheduled"||ms<c.start_ms||ms>=c.start_ms+c.duration_ms)continue;
      if(!this.mix[bus]||!c.gain){t.wasMuted=true;continue;}
      const m=this.meters[bus];
      if(m){t.peak=Math.max(t.peak,m.peak);t.rms=Math.max(t.rms,m.rms);if(m.peak>-65)t.observed=true;}
    }
  }
  cueState(t){
    const c=t.cue,bus=c.bed?"ambience":"effects",ms=this.position*1000;
    if(["missing","late","empty","error"].includes(t.status))return t.status;
    if(ms>=c.start_ms+c.duration_ms)return t.observed?"observed":t.wasMuted?"muted":t.status==="scheduled"?"unconfirmed":"skipped";
    if(!this.mix[bus]||!c.gain)return "muted";
    if(this.running&&ms>=c.start_ms&&t.status==="scheduled")return (this.meters[bus]?.peak??-100)>-65?"signal":"waiting_signal";
    return t.status;
  }
  update(){this.sampleMeters();this.onUpdate?.(this);}
  pause(){
    if(!this.running)return;
    this.offset=this.position;this.running=false;this.clearSources();this.update();
  }
  reset(){
    this.epoch++;this.running=false;this.clearSources();this.offset=0;this.length=0;
    this.turn=null;this.events=[];this.buffers={};this.effectBuffers={};this.cueTelemetry=[];this.update();
  }
}
