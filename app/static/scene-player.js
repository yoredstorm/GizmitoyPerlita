/** Web Audio transport. Both channels share one AudioContext clock.
 * Every event is scheduled at an absolute scene position; pause/resume
 * reconstructs the remaining sources from the same offsets, without TTS.
 */
export class ScenePlayer {
  constructor({onUpdate,onEnded,onStarted}={}) {
    this.onUpdate=onUpdate;this.onEnded=onEnded;this.onStarted=onStarted;
    this.epoch=0;this.sources=[];this.running=false;this.offset=0;this.length=0;
    this.buffers={};this.events=[];this.turn=null;this.clock=null;this.interval=null;this.endTimer=null;this.startTimer=null;
  }
  async unlock() {
    if(!this.clock){
      const AC=window.AudioContext||window.webkitAudioContext;
      if(!AC)throw new Error("El navegador no admite reproducción multicanal.");
      this.clock=new AC();
    }
    if(this.clock.state!=="running")await this.clock.resume();
  }
  async load(turn) {
    this.reset();const epoch=this.epoch;
    await this.unlock();
    const urls={main:turn.audio.audio_url};
    if(turn.timeline.some(e=>e.channel==="listener")){
      if(!turn.interaction?.audio)throw new Error("Falta el audio de la reacción.");
      urls.listener=turn.interaction.audio.audio_url;
    }
    const entries=await Promise.all(Object.entries(urls).map(async ([channel,url])=>{
      const res=await fetch(url);
      if(!res.ok)throw new Error("No se pudo cargar una pista de la escena.");
      return [channel,await this.clock.decodeAudioData(await res.arrayBuffer())];
    }));
    if(epoch!==this.epoch)return false;
    this.buffers=Object.fromEntries(entries);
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
      source.buffer=buffer;source.connect(gain);gain.connect(this.clock.destination);
      // Small fades prevent clicks at a cut or duck boundary.
      const fade=Math.min(.006,span/3);
      // Reserve headroom for two concurrent channels.
      const level=event.gain*.75;
      gain.gain.setValueAtTime(0,when);
      gain.gain.linearRampToValueAtTime(level,when+fade);
      gain.gain.setValueAtTime(level,when+span-fade);
      gain.gain.linearRampToValueAtTime(0,when+span);
      source.onended=()=>{source.disconnect();gain.disconnect();};
      source.start(when,sourceOffset,span);
      this.sources.push(source);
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
    this.turn=null;this.events=[];this.buffers={};this.update();
  }
}
