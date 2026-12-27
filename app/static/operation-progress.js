// Editorial status is independent of the pending POST/PUT and never repeats it.
const clock=()=>performance.now();
function newId(){
  if(globalThis.crypto.randomUUID)return crypto.randomUUID();
  // randomUUID requires a secure origin; local HTTP over LAN is supported too.
  const bytes=crypto.getRandomValues(new Uint8Array(16));
  bytes[6]=(bytes[6]&15)|64;bytes[8]=(bytes[8]&63)|128;
  const hex=Array.from(bytes,b=>b.toString(16).padStart(2,"0")).join("");
  return hex.slice(0,8)+"-"+hex.slice(8,12)+"-"+hex.slice(12,16)+"-"+hex.slice(16,20)+"-"+hex.slice(20);
}
export function formatElapsed(ms){
  const sec=Math.max(0,Math.floor(ms/1000));
  return Math.floor(sec/60)+":"+String(sec%60).padStart(2,"0");
}
export class OperationProgress {
  constructor(root,{fetcher=globalThis.fetch.bind(globalThis),now=clock,pollMs=900,makeId=newId}={}){
    this.root=root;this.fetcher=fetcher;this.now=now;this.pollMs=pollMs;this.makeId=makeId;this.current=null;
    this.field=name=>root.querySelector("[data-op='"+name+"']");
    this.field("close").addEventListener("click",()=>{if(!this.current?.running)this.root.hidden=true;});
  }
  set(name,text){
    const node=this.field(name);
    if(node.textContent!==text)node.textContent=text;
  }
  async run(title,request){
    if(this.current?.running)throw new Error("Ya hay una preparación en curso.");
    const state={id:this.makeId(),title,started:this.now(),running:true,snapshot:null,lastPoll:null,connection:"pending"};
    this.current=state;
    this.root.hidden=false;this.root.dataset.state="running";
    this.field("close").hidden=true;this.field("history").open=false;
    this.field("history-list").replaceChildren();
    this.render(state);
    state.tick=setInterval(()=>this.renderTime(state),250);
    const poll=()=>this.poll(state);
    // Start the request immediately; the monitor only reads status.
    try{
      const pending=request(state.id);
      void poll();
      const result=await pending;
      this.finish(state,true);
      return result;
    }catch(error){
      this.finish(state,false,error?.message||"La solicitud no pudo completarse.");
      throw error;
    }
  }
  async poll(state){
    if(this.current!==state||!state.running)return;
    const controller=new AbortController();
    state.controller=controller;
    const timeout=setTimeout(()=>controller.abort(),4000);
    try{
      const response=await this.fetcher("/api/operations/"+state.id,{cache:"no-store",signal:controller.signal});
      if(this.current!==state||!state.running)return;
      if(!response.ok)throw new Error("Seguimiento no disponible");
      const snapshot=await response.json();
      if(this.current!==state||!state.running)return;
      state.snapshot=snapshot;
      state.lastPoll=this.now();state.connection="connected";
    }catch{
      if(this.current!==state||!state.running)return;
      state.connection=this.now()-state.started<3000&&!state.lastPoll?"pending":"reconnecting";
    }finally{
      clearTimeout(timeout);
      if(this.current===state&&state.running){
        this.render(state);
        state.next=setTimeout(()=>this.poll(state),this.pollMs);
      }
    }
  }
  renderTime(state){
    if(this.current!==state)return;
    this.set("elapsed",formatElapsed((state.ended??this.now())-state.started));
    const s=state.snapshot;
    if(state.running&&state.connection==="connected"&&s?.provider){
      const extra=this.now()-state.lastPoll;
      this.set("wait",s.provider+" · esperando respuesta "+formatElapsed((s.wait_elapsed_ms??0)+extra)+(s.wait_timeout_seconds?" / límite de lectura "+formatElapsed(s.wait_timeout_seconds*1000):""));
    }
  }
  render(state){
    if(this.current!==state)return;
    const s=state.snapshot;
    this.set("title",state.title);
    this.set("stage",state.running?(s?.status==="running"?s.message:s?"Recibiendo el resultado del estudio…":"Enviando solicitud al estudio…"):state.success?"Resultado listo":"No se pudo completar");
    this.set("detail",state.running?(s?.detail||""):state.error||"");
    const connection=state.running?(state.connection==="reconnecting"?"Seguimiento temporalmente no disponible. La solicitud original sigue pendiente.":state.connection==="pending"?"Esperando confirmación del servidor…":"Seguimiento en tiempo real"):"";
    this.set("connection",connection);
    this.field("connection").hidden=!connection;
    const blocks=s?.blocks;
    this.set("blocks",blocks?blocks.ready+" de "+blocks.total+" bloques incorporados":"");
    this.field("blocks").hidden=!blocks;
    this.field("wait").hidden=!(state.running&&state.connection==="connected"&&s?.provider);
    if(this.field("wait").hidden)this.set("wait","");
    this.field("detail").hidden=!this.field("detail").textContent;
    const list=this.field("history-list");
    const signature=JSON.stringify(s?.history||[]);
    if(state.historySignature!==signature){
      state.historySignature=signature;
      list.replaceChildren();
      for(const event of (s?.history||[]).slice().reverse()){
        const item=document.createElement("li");
        const time=document.createElement("time");time.textContent=formatElapsed(event.elapsed_ms);
        const description=document.createElement("span");description.textContent=event.message+(event.detail?" · "+event.detail:"");
        item.append(time,description);list.append(item);
      }
    }
    this.field("history").hidden=!list.children.length;
    this.renderTime(state);
  }
  finish(state,success,error){
    if(this.current!==state)return;
    state.running=false;state.success=success;state.error=error;state.ended=this.now();
    clearInterval(state.tick);clearTimeout(state.next);state.controller?.abort();
    this.root.dataset.state=success?"success":"error";
    this.field("close").hidden=false;
    this.render(state);
    // Fetch the final activity once, even when the request finished before
    // the first poll. Never delay or repeat the original editorial request.
    void this.finalHistory(state);
  }
  async finalHistory(state){
    const controller=new AbortController();
    const timeout=setTimeout(()=>controller.abort(),4000);
    try{
      const response=await this.fetcher("/api/operations/"+state.id,{cache:"no-store",signal:controller.signal});
      if(!response.ok)return;
      const snapshot=await response.json();
      if(this.current!==state||state.running)return;
      state.snapshot=snapshot;
      this.render(state);
    }catch{}finally{clearTimeout(timeout);}
  }
}
