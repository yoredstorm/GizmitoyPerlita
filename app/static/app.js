const $ = id => document.getElementById(id);
const actions = {
  intro:"Bienvenida", narrate:"Narración", banter:"Réplica", answer_comment:"Responde al chat",
  comment_followup:"Réplica al chat", resume_guide:"Retoma la guía", outro:"Despedida"
};
const emotions = {neutral:"Neutral",happy:"Feliz",curious:"Curioso",surprised:"Sorpresa",amused:"Divertido",sad:"Triste",worried:"Preocupado",annoyed:"Molesto",tender:"Tierno"};
const tones = {warm:"Cálido",playful:"Juguetón",sarcastic:"Sarcástico",serious:"Serio",excited:"Emocionado",soft:"Suave",curious:"Curioso",reassuring:"Tranquilizador"};
let episode = null, config = null, selected = null, busy = false, playing = false, timer = null, posting = false, settingUp = false;
let userSelected = false;
const hostName = name => name === "gizmito" ? "Gizmito" : "Perlita";
function element(tag, text, cls) {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  if (cls) el.className = cls;
  return el;
}
async function api(path, method="GET", body) {
  const opts = {method, headers:{"Content-Type":"application/json"}};
  if (body !== undefined) opts.body = JSON.stringify(body);
  const res = await fetch("/api"+path,opts);
  if (!res.ok) {
    let message = "HTTP "+res.status;
    try {
      const result = await res.json();
      if (typeof result.detail === "string") message = result.detail;
      else if (Array.isArray(result.detail)) message = result.detail.map(x=>x.msg).join("\n");
    } catch {}
    throw new Error(message);
  }
  return res.status === 204 ? null : res.json();
}
function showError(error) {
  $("error").hidden = false;
  $("error").textContent = error instanceof Error ? error.message : String(error);
}
function clearError() { $("error").hidden = true; }
function stopAuto() { playing = false; clearTimeout(timer); timer = null; refreshControls(); }
function refreshControls() {
  const active = !!episode && episode.status !== "finished";
  $("play").disabled = !active || (busy && !playing);
  $("play").textContent = playing ? "⏸ Pausar" : "▶ Iniciar automático";
  $("step").disabled = !active || busy || playing;
  $("send-comment").disabled = !active || posting;
  $("export").disabled = !episode;
  $("reset").disabled = !episode || busy || posting;
  $("create").disabled = !!episode || settingUp;
  for (const id of ["title","guide","mode","turns-per-beat"]) $(id).disabled = !!episode || settingUp;
  $("copy").disabled = selected === null;
  $("turn-select").disabled = !episode?.turns.length;
  const status = $("status");
  status.replaceChildren();
  const dot = element("span",undefined,"dot"+(playing || busy ? " active" : ""));
  const text = episode?.status === "finished" ? "Episodio terminado" : busy ? "Generando turno…" : playing ? "Automático en marcha" : episode ? "En pausa" : "Sin episodio";
  status.append(dot,document.createTextNode(text));
}
function renderGuide() {
  const parent = $("beats");
  parent.replaceChildren();
  if (!episode) { parent.append(element("p","La guía se dividirá en apartados.","empty")); $("progress-fill").style.width="0%"; $("progress-label").textContent="0 de 0"; return; }
  $("progress-label").textContent = Math.min(episode.beat_index,episode.beats.length)+" de "+episode.beats.length;
  $("progress-fill").style.width = (episode.beat_index/episode.beats.length*100)+"%";
  episode.beats.forEach((beat,i)=>{
    const card=element("div",undefined,"beat"+(i<episode.beat_index?" done":i===episode.beat_index?" active":""));
    card.append(element("strong", i<episode.beat_index ? "✓ Apartado "+(i+1) : "Apartado "+(i+1)));
    card.append(element("div",beat)); parent.append(card);
  });
}
function renderTranscript(scroll) {
  const parent=$("transcript"), oldScroll=parent.scrollTop;
  parent.replaceChildren();
  if (!episode?.turns.length) {
    const empty=element("div",undefined,"empty-state");
    empty.append(element("div","◖◗","empty-icon"),element("strong",episode?"Episodio preparado":"El estudio está listo"),element("p",episode?"Inicia la conversación o envía un comentario.":"Crea un episodio para iniciar la conversación."));
    parent.append(empty);
  } else for (const turn of episode.turns) {
    const card=element("button",undefined,"turn "+(turn.speaker==="gizmito"?"gizmo":"perla")+(turn.index===selected?" selected":""));
    card.type="button"; card.dataset.index=turn.index;
    const h=element("div",undefined,"turn-head");
    h.append(element("strong",hostName(turn.speaker)),element("span",actions[turn.action]||turn.action,"tag"),element("span","#"+turn.index,"tag"));
    const content=element("div",undefined,"turn-content");
    content.append(h,element("p",turn.dialogue.text));
    if(turn.comment_id){
      const comment=episode.comments.find(x=>x.id===turn.comment_id);
      if(comment) content.append(element("p","↳ "+comment.name+" · "+comment.text,"comment-ref"));
    }
    card.append(element("span",turn.speaker==="gizmito"?"G":"P","bubble-avatar "+(turn.speaker==="gizmito"?"gizmo":"perla")),content);
    parent.append(card);
  }
  parent.scrollTop=scroll?parent.scrollHeight:oldScroll;
  const last=episode?.turns.at(-1);
  for (const name of ["gizmito","perlita"]) {
    const isSpeaker=last?.speaker===name;
    $("host-"+name).classList.toggle("speaking",!!isSpeaker && episode.status!=="finished");
    const emotion=last?(isSpeaker?last.dialogue.performance.emotion:last.dialogue.listener.emotion):null;
    $("emotion-"+name).textContent=emotion?((isSpeaker?"Último turno · ":"Reacción · ")+(emotions[emotion]||emotion)):"En espera";
  }
}
function signal(label,value) {
  const card=element("div",undefined,"signal");
  card.append(element("span",label),element("strong",value));
  return card;
}
function renderInspector(){
  const turn=episode?.turns.find(t=>t.index===selected);
  const select=$("turn-select"); select.replaceChildren();
  if(!episode?.turns.length){select.append(element("option","Sin intervenciones"));}
  else for(const t of episode.turns){const o=element("option","#"+t.index+" · "+hostName(t.speaker)+" · "+actions[t.action]);o.value=t.index;select.append(o);}
  if(turn) select.value=String(turn.index);
  const parent=$("signal-cards");parent.replaceChildren();
  if(!turn){parent.append(element("p","Aquí verás la actuación, voz y reacción del oyente.","empty"));$("json").textContent="Selecciona una intervención.";$("turn-label").textContent="—";return;}
  const d=turn.dialogue;
  parent.append(signal("Emoción",emotions[d.performance.emotion]||d.performance.emotion),
    signal("Intensidad",Math.round(d.performance.intensity*100)+"%"),
    signal("Voz",tones[d.voice.tone]||d.voice.tone),signal("Ritmo",d.voice.pace.toFixed(2)+"×"),
    signal("Gesto",d.performance.gesture),signal("Oyente",emotions[d.listener.emotion]||d.listener.emotion),
    signal("Decisión",turn.decision.provider.toUpperCase()+" · "+actions[turn.action]),
    signal("Latencia IA",(turn.decision.latency_ms+turn.dialogue_latency_ms)+" ms"));
  $("turn-label").textContent="#"+turn.index;$("json").textContent=JSON.stringify(turn,null,2);
}
function renderComments(){
  const parent=$("comments");parent.replaceChildren();
  const statuses={pending:"Pendiente",answered:"Atendido",rejected:"Rechazado",skipped:"Omitido"};
  const comments=episode?.comments||[];
  $("chat-count").textContent=comments.filter(c=>c.status==="pending").length+" pendientes";
  if(!comments.length){parent.append(element("p","Simula un espectador durante el programa.","empty"));return;}
  for(const c of comments.slice().reverse()){
    const row=element("article",undefined,"comment");
    const head=element("div",undefined,"comment-head");head.append(element("strong",c.name),element("span",statuses[c.status],"small "+c.status));
    row.append(head,element("p",c.text));parent.append(row);
  }
}
function render(scroll=false){
  const m=episode?.metrics;
  $("episode-title").textContent=episode?.config.title||"Conversación simulada";
  $("mode-badge").textContent=episode?(episode.config.mode==="live"?"IA real":"Demo local"):"Sin episodio";
  $("mode-badge").className="pill "+(episode?.config.mode||"neutral");
  $("metric-turns").textContent=m?.turns||0;
  $("metric-answered").textContent=m?.answered||0;
  $("metric-novita").textContent=(m?.novita_input_tokens||0)+(m?.novita_output_tokens||0);
  $("metric-jev").textContent=(m?.jev_input_tokens||0)+(m?.jev_output_tokens||0);
  renderGuide();renderTranscript(scroll);renderInspector();renderComments();refreshControls();
}
function setEpisode(next) {
  episode=next;
  if(!userSelected) selected=episode.turns.at(-1)?.index??null;
  render(true);
}
async function nextTurn() {
  if(!episode||busy||episode.status==="finished") return;
  clearError();busy=true;refreshControls();
  try{
    const next=await api("/episodes/"+episode.id+"/step","POST");
    // A comment can be submitted while the model is generating. Preserve any
    // local comment acknowledged after the step snapshot was taken.
    const ids=new Set(next.comments.map(c=>c.id));
    next.comments.push(...episode.comments.filter(c=>!ids.has(c.id)));
    setEpisode(next);
    if(episode.status==="finished")stopAuto();
  }catch(error){showError(error);stopAuto();}
  finally{busy=false;refreshControls();}
  if(playing){
    const words=episode.turns.at(-1)?.dialogue.text.split(/\s+/).length||0;
    const pace=episode.turns.at(-1)?.dialogue.voice.pace||1;
    const pause=episode.turns.at(-1)?.dialogue.voice.pause_after_ms||400;
    const delay=$("speed").value==="fast"?1000:Math.max(1500,Math.min(16000,words*400/pace+pause));
    timer=setTimeout(nextTurn,delay);
  }
}
$("setup").addEventListener("submit",async e=>{
  e.preventDefault(); if(episode||settingUp)return;
  clearError();settingUp=true;refreshControls();
  try{
    const payload={title:$("title").value,guide:$("guide").value,mode:$("mode").value,turns_per_beat:Number($("turns-per-beat").value)};
    const next=await api("/episodes","POST",payload);
    userSelected=false;selected=null;sessionStorage.setItem("podcast-episode",next.id);setEpisode(next);
  }catch(error){showError(error);}finally{settingUp=false;refreshControls();}
});
$("play").addEventListener("click",()=>{if(playing){stopAuto();return;}if(busy)return;playing=true;refreshControls();nextTurn();});
$("step").addEventListener("click",nextTurn);
$("reset").addEventListener("click",async()=>{
  if(!episode||busy||posting)return;stopAuto();
  if(!confirm("¿Eliminar este episodio de la memoria? Puedes exportar su JSON antes de continuar."))return;
  try{await api("/episodes/"+episode.id,"DELETE");episode=null;selected=null;userSelected=false;sessionStorage.removeItem("podcast-episode");clearError();render();}
  catch(error){showError(error);}
});
$("comment-form").addEventListener("submit",async e=>{
  e.preventDefault(); if(!episode||posting)return; posting=true;refreshControls();
  try{
    const c=await api("/episodes/"+episode.id+"/comments","POST",{name:$("comment-name").value,text:$("comment-text").value});
    if(!episode.comments.some(x=>x.id===c.id))episode.comments.push(c);
    $("comment-text").value="";renderComments();
  }catch(error){showError(error);}finally{posting=false;refreshControls();}
});
function chooseTurn(index){selected=index;userSelected=index!==episode?.turns.at(-1)?.index;renderTranscript(false);renderInspector();refreshControls();}
$("transcript").addEventListener("click",e=>{const turn=e.target.closest(".turn");if(turn)chooseTurn(Number(turn.dataset.index));});
$("turn-select").addEventListener("change",e=>chooseTurn(Number(e.target.value)));
$("copy").addEventListener("click",async()=>{try{await navigator.clipboard.writeText($("json").textContent);$("copy").textContent="Copiado";setTimeout(()=>$("copy").textContent="Copiar JSON",1200);}catch{showError("El navegador no permitió copiar. Selecciona el JSON manualmente.");}});
$("export").addEventListener("click",()=>{
  if(!episode)return;
  const blob=new Blob([JSON.stringify(episode,null,2)],{type:"application/json"});
  const url=URL.createObjectURL(blob);const a=element("a");a.href=url;a.download="episodio-"+episode.id+".json";a.click();URL.revokeObjectURL(url);
});
async function init(){
  render();
  try{
    config=await api("/config");
    $("api-status").textContent=config.live_available?"APIs configuradas · IA disponible":"Demo disponible · APIs sin configurar";
    $("api-dot").classList.add(config.live_available?"active":"warning");
    $("mode").querySelector('option[value="live"]').disabled=!config.live_available;
  }catch(error){$("api-status").textContent="Servidor no disponible";showError(error);}
  const id=sessionStorage.getItem("podcast-episode");
  if(id)try{
    const next=await api("/episodes/"+id);
    $("title").value=next.config.title;$("guide").value=next.config.guide;$("mode").value=next.config.mode;$("turns-per-beat").value=String(next.config.turns_per_beat);
    setEpisode(next);
  }catch{sessionStorage.removeItem("podcast-episode");}
}
init();
