/** Web Audio transport. Both channels share one AudioContext clock.
 * Every event is scheduled at an absolute scene position; pause/resume
 * reconstructs the remaining sources from the same offsets, without TTS.
 */
const YIELD_FADE=.17,RESUME_FADE=.12,LISTENER_IN=.05,LISTENER_OUT=.07;
const EDGE_FADE=.012,JOIN_RAMP=.08,LEGACY_DUCK=.09,SOLO_HEADROOM=.95,MIX_HEADROOM=.75;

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
  return event.channel==="main"&&voiced(events).some(e=>e.channel==="listener"&&overlaps(event,e));
}
function effectiveLevel(event,events,overlap){
  const level=event.gain*(overlap?MIX_HEADROOM:SOLO_HEADROOM);
  return duckedByListener(events,event)?Math.min(level,LEGACY_DUCK):level;
}

export class ScenePlayer {
  constructor({onUpdate,onEnded,onStarted}={}) {
    this.onUpdate=onUpdate;this.onEnded=onEnded;this.onStarted=onStarted;
    this.epoch=0;this.sources=[];this.running=false;this.offset=0;this.length=0;
    this.buffers={};this.effectBuffers={};this.assetCache=new Map();this.mix={gizmito:1,perlita:1,effects:1,ambience:1};this.buses={};this.events=[];this.turn=null;this.clock=null;this.interval=null;this.endTimer=null;this.startTimer=null;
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
        if((name==="gizmito"||name==="perlita")&&this.clock.createStereoPanner){
          const pan=this.clock.createStereoPanner();pan.pan.value=name==="gizmito"?-.16:.16;
          node.connect(pan);pan.connect(this.master);
        }else node.connect(this.master);
      }
    }
    if(this.clock.state!=="running")await this.clock.resume();
  }
  setMix(name,value){
    if(!(name in this.mix))return;
    this.mix[name]=Math.max(0,Math.min(1,value));
    const bus=this.buses[name];if(bus)bus.gain.setTargetAtTime(this.mix[name],this.clock.currentTime,.03);
  }
  async effectBuffer(id){
    if(!/^[a-z_]+_[0-9]{2}$/.test(id))return null;
    if(!this.assetCache.has(id)){
      this.assetCache.set(id,this.decodeUrl("/assets/sfx/"+id+".mp3").catch(()=>{this.assetCache.delete(id);return null;}));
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
  async decodeUrl(url){
    const res=await fetch(url);
    if(!res.ok)throw new Error("No se pudo cargar una pista de la escena.");
    return this.clock.decodeAudioData(await res.arrayBuffer());
  }
  async decodeBytes(bytes){
    await this.unlock();
    return this.clock.decodeAudioData(bytes.slice(0));
  }
  async load(turn, prepared=null) {
    this.reset();const epoch=this.epoch;
    await this.unlock();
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
    const effects=Object.fromEntries(await Promise.all((turn.sound_cues||[]).map(async c=>[c.asset_id,await this.effectBuffer(c.asset_id)])));
    if(epoch!==this.epoch)return false;
    this.effectBuffers=effects;
    this.buffers=buffers;
    this.events=turn.timeline;
    this.length=turn.timeline_duration_ms/1000;
    this.turn=turn;this.offset=0;this.update();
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
    clearInterval(this.interval);clearTimeout(this.endTimer);clearTimeout(this.startTimer);this.interval=null;this.endTimer=null;this.startTimer=null;
    for(const source of this.sources){try{source.stop();}catch{}source.disconnect();}
    this.sources=[];
  }
  async play(){
    if(!this.turn||this.running)return;
    const epoch=this.epoch;
    await this.unlock();
    if(epoch!==this.epoch||this.running)return;
    if(this.offset>=this.length-.001)this.offset=0;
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
    for(const cue of (this.turn.sound_cues||[])){
      const buffer=this.effectBuffers[cue.asset_id];if(!buffer)continue;
      const start=cue.start_ms/1000,end=(cue.start_ms+cue.duration_ms)/1000;
      const from=Math.max(start,this.offset);if(end<=from)continue;
      const offset=from-start,span=Math.min(end-from,buffer.duration-offset);if(span<=0)continue;
      const when=this.startedAt+from-this.offset,source=this.clock.createBufferSource(),gain=this.clock.createGain();
      source.buffer=buffer;source.connect(gain);gain.connect(this.buses[cue.bed?"ambience":"effects"]);
      const fade=Math.min(.12,span/2);
      gain.gain.setValueAtTime(0,when);gain.gain.linearRampToValueAtTime(cue.gain,when+fade);
      gain.gain.setValueAtTime(cue.gain,when+span-fade);gain.gain.linearRampToValueAtTime(0,when+span);
      source.onended=()=>{source.disconnect();gain.disconnect();};
      source.start(when,offset,span);this.sources.push(source);
    }
    this.startTimer=setTimeout(()=>{if(this.running&&epoch===this.epoch)this.onStarted?.();},Math.max(0,(this.startedAt-this.clock.currentTime)*1000));
    this.update();
    this.interval=setInterval(()=>this.update(),80);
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
  update(){this.onUpdate?.(this);}
  pause(){
    if(!this.running)return;
    this.offset=this.position;this.running=false;this.clearSources();this.update();
  }
  reset(){
    this.epoch++;this.running=false;this.clearSources();this.offset=0;this.length=0;
    this.turn=null;this.events=[];this.buffers={};this.effectBuffers={};this.update();
  }
}
