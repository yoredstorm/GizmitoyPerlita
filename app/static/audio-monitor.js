/** Decoded waveform (pre-master, shared full-scale amplitude) and live bus telemetry.
 * This is intentionally independent of the decorative character animation. */
export const LANES=["gizmito","perlita","listener","effects","ambience"];
const COLORS={gizmito:"#efbc88",perlita:"#aabcf5",listener:"#b2e2e4",effects:"#f3ce60",ambience:"#81c5a0"};
const STATES={ready:"Cargado",missing:"Archivo no disponible",late:"Omitido a tiempo · voz priorizada",scheduled:"Programado",signal:"Señal medida",waiting_signal:"En ventana, sin señal",observed:"Señal registrada",unconfirmed:"Finalizó sin señal medida",skipped:"No ejecutado",muted:"Silenciado",empty:"Fragmento sin audio",error:"Error de reproducción"};
const db=x=>Number.isFinite(x)&&x>-99?x.toFixed(1)+" dBFS":"—";
const seconds=ms=>(ms/1000).toFixed(2)+" s";
function waveGain(envelope,ms){
  if(!envelope)return 1;
  for(let i=1;i<envelope.length;i++){
    const [x,y]=envelope[i],[a,b]=envelope[i-1];
    if(ms<=x)return x===a?y:b+(y-b)*Math.max(0,(ms-a)/(x-a));
  }
  return envelope.at(-1)[1];
}
function node(tag,text,cls){const n=document.createElement(tag);if(text!=null)n.textContent=text;if(cls)n.className=cls;return n;}

/** Sample min/max actual decoded frames per pixel; source offsets are included.
 * No automatic per-lane scaling: quiet tracks remain visibly quiet. */
export function waveform(tracks,durationMs,width){
  const lows=new Float32Array(width),highs=new Float32Array(width);
  if(!durationMs||!width)return {lows,highs};
  for(const t of tracks){
    const b=t.buffer;if(!b||!t.gain)continue;
    const channels=Array.from({length:b.numberOfChannels},(_,i)=>b.getChannelData(i));
    if(!channels.length)continue;
    const points=t.envelope;let knot=1;
    const sampleGain=ms=>{
      if(!points?.length)return 1;
      while(knot<points.length-1&&ms>points[knot][0])knot++;
      while(knot>1&&ms<points[knot-1][0])knot--;
      if(points.length===1)return points[0][1];
      const [x,y]=points[knot],[a,b]=points[knot-1];
      return x===a?y:b+(y-b)*Math.max(0,Math.min(1,(ms-a)/(x-a)));
    };
    const start=Math.max(0,Math.floor(t.start_ms/durationMs*width)),end=Math.min(width,Math.ceil(t.end_ms/durationMs*width));
    for(let x=start;x<end;x++){
      const a=Math.max(t.start_ms,x/width*durationMs);
      const z=Math.min(t.end_ms,(x+1)/width*durationMs);
      const region=Math.round((t.source_start_ms||0)*b.sampleRate/1000);
      const loop=Math.max(0,Math.min(b.length-region,Math.round((t.loop_length_ms||0)*b.sampleRate/1000)));
      const phase=Math.round((t.loop_phase_ms||0)*b.sampleRate/1000);
      const from=Math.max(0,Math.floor((a-t.start_ms)*b.sampleRate/1000));
      const to=Math.ceil((z-t.start_ms)*b.sampleRate/1000);
      let low=0,high=0;
      for(let j=from;j<to;j++){
        const at=region+(loop?(phase+j)%loop:j);if(at>=b.length)continue;
        let v=0;for(const ch of channels)v+=ch[at];v=v/channels.length*t.gain*sampleGain(j/b.sampleRate*1000);
        low=Math.min(low,v);high=Math.max(high,v);
      }
      lows[x]+=low;highs[x]+=high;
    }
  }
  return {lows,highs};
}

export class AudioMonitor{
  constructor(root,names){
    this.root=root;this.names=names;this.history=new Map();this.key=null;this.signature=null;
    this.fields=Object.fromEntries([...root.querySelectorAll("[data-monitor]")].map(n=>[n.dataset.monitor,n]));
    this.rows=Object.fromEntries(LANES.map(l=>[l,{canvas:root.querySelector('[data-wave="'+l+'"]'),meter:root.querySelector('[data-meter="'+l+'"]'),cursor:root.querySelector('[data-cursor="'+l+'"]')}]));
    if(typeof ResizeObserver!=="undefined")new ResizeObserver(()=>{this.signature=null;if(this.scene)this.update(this.scene,this.episodeId,this.latest,this.server);}).observe(root);
  }
  set(k,value){if(this.fields[k].textContent!==value)this.fields[k].textContent=value;}
  draw(scene){
    const duration=scene.turn?scene.length*1000:0;
    const tracks=scene.turn?scene.waveTracks():[];
    for(const l of LANES){
      const c=this.rows[l].canvas,w=Math.floor(c.clientWidth),h=Math.floor(c.clientHeight);
      if(!w||!h)continue;
      const ratio=window.devicePixelRatio||1;c.width=Math.round(w*ratio);c.height=Math.round(h*ratio);
      const ctx=c.getContext("2d");ctx.scale(ratio,ratio);ctx.strokeStyle="#ffffff1f";
      ctx.beginPath();ctx.moveTo(0,h/2);ctx.lineTo(w,h/2);ctx.stroke();
      for(let i=1;i<4;i++){ctx.beginPath();ctx.moveTo(i*w/4,0);ctx.lineTo(i*w/4,h);ctx.stroke();}
      const {lows,highs}=waveform(tracks.filter(t=>t.lane===l),duration,w);
      ctx.strokeStyle=COLORS[l];ctx.beginPath();
      for(let x=0;x<w;x++){
        if(!lows[x]&&!highs[x])continue;
        ctx.moveTo(x+.5,h/2-Math.min(1,highs[x])*(h/2-1));
        ctx.lineTo(x+.5,h/2-Math.max(-1,lows[x])*(h/2-1)+(Math.abs(highs[x]-lows[x])*h<1?1:0));
      }ctx.stroke();
    }
  }
  update(scene,episodeId,latest,server=false){
    if(this.episodeId!==episodeId){this.history.clear();this.signature=null;this.detailSignature=null;this.set("history","");}
    this.scene=scene;this.episodeId=episodeId;this.latest=latest;this.server=server;
    const active=!!scene.turn&&!server;
    const turn=active?scene.turn:latest;
    const key=active?(turn.media_id||turn.audio?.audio_url||turn.index)+":"+turn.index:("none:"+server);
    const sig=key+JSON.stringify(scene.mix);
    if(sig!==this.signature){this.signature=sig;this.draw(active?scene:{turn:null});}
    this.set("title",active?"Monitor multipista · Turno "+turn.index:"Monitor multipista");
    this.set("mode",server?"Emisión del servidor: mezcla única, sin medición independiente en este navegador.":active?"Audio decodificado · escala común · señal medida antes del limitador":"Las formas de onda aparecen cuando se carga un turno de audio local.");
    this.set("time",active?seconds(scene.position*1000)+" / "+seconds(scene.length*1000):"—");
    const pos=active&&scene.length?100*scene.position/scene.length:0;
    const voiced=active&&scene.running?scene.active.filter(e=>e.channel):[];
    const main=voiced.find(e=>e.channel==="main"),listener=voiced.find(e=>e.channel==="listener");
    this.set("listener",listener?"Intervención · "+(listener.character==="gizmito"?"Gizmito":"Perlita"):"Intervención");
    for(const l of LANES){
      const row=this.rows[l];row.cursor.style.left=pos+"%";row.cursor.hidden=!active;
      const bus=l==="listener"?listener?.character:LANES.slice(0,2).includes(l)?(main?.character===l?l:null):l;
      const m=active&&scene.running&&bus?scene.meters[bus]:null;
      row.meter.textContent=m?db(m.rms):"—";
      row.meter.title=m?"RMS "+db(m.rms)+" · pico "+db(m.peak):"Sin señal medida en este instante";
      row.meter.classList.toggle("meter-hot",!!m&&m.peak>-65);
    }
    const report=turn?.sound_report;
    const cues=turn?.sound_cues||[];
    const telemetry=active?scene.cueTelemetry:[];
    const loaded=telemetry.filter(t=>t.status!=="missing").length,observed=telemetry.filter(t=>t.observed).length;
    this.set("counts",turn?("Propuestos: "+(report?.requested??"—")+" · Elegidos: "+(report?.selected??cues.length)+" · Ubicados: "+(report?.placed??(turn.audio?cues.length:"—"))+(report?.ambient_continued?" · Ambiente continuo":"")+" · Cargados: "+(active?loaded:"—")+" · Con señal: "+(active?observed:"—")):"Sin guion de sonido");
    const items=active?telemetry.map(t=>({c:t.cue,status:scene.cueState(t),peak:t.peak,rms:t.rms})):cues.map(c=>({c,status:null,peak:-100,rms:-100}));
    const detail=JSON.stringify([turn?.index,items.map(t=>[t.c.asset_id,t.status,Math.round(t.peak),Math.round(t.rms)]),report?.reason,report?.warnings,report?.policy_notes,active,server]);
    if(detail!==this.detailSignature){
      this.detailSignature=detail;
      const list=this.fields.cues;list.replaceChildren();
      for(const {c,status,peak,rms} of items){
        const title=this.names[c.category]||c.category;
        const row=node("div",null,"audio-cue");
        row.append(node("strong",title+" · "+c.asset_id+(c.production==="opening"?" · saludo con fundido":c.production==="closing"?" · despedida con fundido":c.continuation?" · continuo":c.loop_length_ms?" · bucle de escena":"")),node("span",status?STATES[status]:"Previsto · no medido","audio-cue-state"));
        const info="+"+seconds(c.start_ms)+" · "+seconds(c.duration_ms)+" · ganancia "+(c.gain>0?(20*Math.log10(c.gain)).toFixed(1)+" dB":"silencio")+
          (c.duck_gain<1?" · ducking al "+Math.round(c.duck_gain*100)+"%":"")+(c.estimated_rms_dbfs!=null?" · RMS estimado "+db(c.estimated_rms_dbfs):"")+
          (peak>-99?" · pico medido "+db(peak)+" · RMS máx. "+db(rms):"");
        row.append(node("small",info));
        if(c.estimated_rms_dbfs!=null&&!c.bed&&c.estimated_rms_dbfs<-38)row.append(node("small","Efecto de bajo nivel; revisa el mezclador o evalúa su volumen.","audio-warn"));
        list.append(row);
      }
      if(!items.length)list.append(node("p",report?.reason||"No hay efectos en este turno.","audio-muted"));
      for(const w of report?.warnings||[])list.append(node("p",w,"audio-warn"));
      for(const w of report?.policy_notes||[])list.append(node("p",w,"audio-warn"));
    }
    if(active){
      this.history.set(turn.index,{index:turn.index,planned:report?.requested??cues.length,placed:cues.length,loaded,observed});
      const all=[...this.history.values()],confirmed=all.reduce((sum,x)=>sum+x.observed,0),total=all.reduce((sum,x)=>sum+x.placed,0);
      const hist="Sesión local: "+confirmed+"/"+total+" efectos con señal registrada. Últimos turnos: "+all.slice(-6).reverse().map(x=>"#"+x.index+" "+x.observed+"/"+x.placed+" con señal ("+x.loaded+" cargados, "+x.planned+" propuestos)").join(" · ");
      if(this.fields.history.textContent!==hist)this.set("history",hist);
    }else if(!episodeId||server)this.set("history","");
  }
}
