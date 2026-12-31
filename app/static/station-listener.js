// Listener transport only; it never starts, stops or advances the server program.
export class StationListener {
  constructor(audio,{station,onState=()=>{},now=()=>Date.now(),setTimer=(fn,ms)=>setTimeout(fn,ms),clearTimer=id=>clearTimeout(id)}={}){
    Object.assign(this,{audio,station,onState,now,setTimer,clearTimer});
    this.wanted=false;this.session=null;this.timer=null;this.attempt=0;this.connecting=false;
    this.lastProgress=0;this.serial=0;this.state="idle";
    audio.addEventListener("timeupdate",()=>{if(this.wanted){this.lastProgress=this.now();this.attempt=0;this.cancel();this.update("listening");}});
    audio.addEventListener("playing",()=>{if(this.wanted){this.connecting=false;this.lastProgress=this.now();this.cancel();this.update("listening");}});
    audio.addEventListener("error",()=>{if(this.wanted)this.schedule(false);});
    audio.addEventListener("ended",()=>{if(this.wanted)this.schedule(false);else if(this.state==="draining")this.stop();});
    for(const event of ["stalled","waiting"])audio.addEventListener(event,()=>{if(this.wanted)this.schedule(true);});
    audio.addEventListener("pause",()=>{
      // A voluntary pause releases the live connection instead of buffering
      // old content. Error/end/reset events are handled separately.
      if(this.wanted&&!this.connecting&&!audio.error&&!audio.ended)this.stop();
    });
  }
  update(state){if(state!==this.state){this.state=state;this.onState(state,this.attempt);}}
  cancel(){if(this.timer!==null){this.clearTimer(this.timer);this.timer=null;}}
  current(){const x=this.station();return x?.active&&x.id===this.session?x:null;}
  async start(){
    const x=this.station();if(!x?.active)return;
    this.stop();this.wanted=true;this.session=x.id;this.attempt=0;
    await this.connect();
  }
  stop(){
    this.wanted=false;this.serial++;this.cancel();this.session=null;this.connecting=false;
    this.audio.pause();this.audio.removeAttribute("src");this.audio.load();this.audio.hidden=true;
    this.update("idle");
  }
  finish(){
    if(!this.wanted)return;
    // The last MP3 frames may still be buffered in the browser. Let the
    // media finish rather than truncating the goodbye at server completion.
    this.wanted=false;this.serial++;this.cancel();this.connecting=false;
    if(this.audio.ended||this.audio.error)this.stop();else this.update("draining");
  }
  async connect(){
    const x=this.current();if(!this.wanted||!x)return this.stop();
    const serial=++this.serial;this.connecting=true;this.lastProgress=this.now();
    this.audio.hidden=false;this.update(this.attempt?"reconnecting":"connecting");
    this.audio.src=x.url;this.audio.load();
    // A browser may leave play() pending until data arrives. Bound that
    // situation too, without claiming the server emission has stopped.
    this.schedule(true);
    try{await this.audio.play();}
    catch(e){
      if(!this.wanted||serial!==this.serial)return;
      this.connecting=false;
      if(e?.name==="NotAllowedError"){this.stop();this.update("blocked");return;}
      this.cancel();this.schedule(false);
    }
  }
  schedule(stall){
    if(!this.wanted||!this.current()||this.timer!==null)return;
    if(stall)this.update("waiting");else this.update("reconnecting");
    const delay=stall?12000:Math.min(30000,1000*2**Math.min(this.attempt,5));
    this.timer=this.setTimer(()=>{
      this.timer=null;
      if(!this.wanted||!this.current())return this.stop();
      if(stall&&this.now()-this.lastProgress<11000){this.schedule(true);return;}
      this.attempt++;this.connect();
    },delay);
  }
  tick(){
    if(!this.wanted)return;
    if(!this.current())return this.stop();
    if(this.now()-this.lastProgress>=12000)this.schedule(false);
  }
}
