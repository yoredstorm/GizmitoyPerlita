import {StationListener} from "./station-listener.js?v=1.30.0";
import {StudioWorkspace,initialWorkspace,revealInvalid} from "./workspace.js?v=1.30.0";
import {readEpisodeRequest} from "./setup-form.js?v=1.30.0";
import {listeningAxes,readReviews,saveReview,compareRatings} from "./listening-review.js?v=1.30.0";
import {describeTrait} from "./persona-controls.js?v=1.5.1";
import {ScenePlayer,requiresScene,singleVoiceScene} from "./scene-player.js?v=1.30.0";
import {turnPauseMs,handoffDeadline,remainingHandoffMs} from "./pauses.js?v=1.30.0";
import {OperationProgress} from "./operation-progress.js?v=1.30.0";
import {AudioMonitor} from "./audio-monitor.js?v=1.30.0";
const $ = id => document.getElementById(id);
// The studio dialog resolves like window.confirm; audio keeps playing meanwhile.
const confirmDialog=message=>globalThis.gpConfirm?globalThis.gpConfirm(message):Promise.resolve(confirm(message));
const operationProgress=new OperationProgress($("operation-progress"));
const trackedApi=(title,path,method,body)=>operationProgress.run(title,id=>api(path,method,body,false,id));
const soundNames={applause:"Aplausos",laughter:"Risas",rain:"Lluvia",wind:"Viento",creak:"Crujido",footsteps:"Pasos",thunder:"Truenos",heartbeat:"Latidos",knock:"Golpe en la puerta",chime:"Campanilla",room_tone:"Ambiente de cabina",rustle:"Papel y tela",door_open:"Puerta abriéndose",door_close:"Puerta cerrándose",scratch:"Arañazos",dog_bark:"Ladridos",dog_whine:"Gemidos caninos",toy_squeak:"Juguete chillón",collar:"Collar y placas",bowl:"Plato y croquetas",clock:"Reloj",object_drop:"Objeto cayendo",switch:"Interruptor",water:"Agua",forest:"Bosque y aves",night:"Noche e insectos",traffic:"Calle y tráfico",motor:"Motor de moto",phone:"Teléfono vibrando",suspense:"Tensión ambiental",audience_open:"Público · bienvenida",audience_close:"Público · despedida",audience_applause:"Público · aplausos breves",audience_laugh:"Público · risas",audience_gasp:"Público · sorpresa",audience_cheer:"Público · celebración",audience_room:"Público · murmullo de estudio"};
const soundSources={novita_dialogue:"DeepSeek · diálogo",novita_script:"DeepSeek · guion",novita_director:"DeepSeek · director",local_fallback:"Respaldo local",hybrid:"DeepSeek + refuerzo local",demo:"Demostración",off:"Sin dirección"};
const actions = {intro:"Bienvenida",narrate:"Narración",banter:"Réplica",answer_comment:"Chat",comment_followup:"Réplica al chat",resume_guide:"Retorno a la pauta",commercial:"Pausa comercial",topic_close:"Cierre del tema",outro:"Despedida"};
const emotions = {neutral:"Neutral",happy:"Feliz",curious:"Curioso",surprised:"Sorpresa",amused:"Divertido",sad:"Triste",worried:"Preocupado",annoyed:"Molesto",tender:"Tierno",afraid:"Asustado",relieved:"Aliviado"};
const tones = {warm:"Cálido",playful:"Juguetón",sarcastic:"Sarcástico",serious:"Serio",excited:"Emocionado",soft:"Suave",curious:"Curioso",reassuring:"Tranquilizador",whisper:"Susurro",tense:"Tenso"};
const interactionNames={none:"Sin interrupciones",interrupt:"Interrupción",reaction:"Reacción",overlap:"Réplica",nonverbal:"Reacción no verbal",suspense_pause:"Pausa expresiva"};
const sourceNames={guide:"Pauta libre",story_read:"Lectura íntegra",story_adapt:"Relato adaptado",podcast:"Podcast dialogado"};
const deliveryNames={literal:"Texto íntegro",adapted:"Adaptación revisada",fallback_literal:"Lectura de respaldo",demo_literal:"Lectura de demostración"};
const genreNames={casual:"Podcast casual",horror:"Terror",comedy:"Comedia",debate:"Debate",storytelling:"Cuentacuentos",audience:"Preguntas del público"};
const textSlice=(text,start,end)=>Array.from(text).slice(start,end).join("");
const hostName = name => name==="gizmito" ? "Gizmito" : "Perlita";
const hostPortrait = name => name==="perlita" ? "/assets/Perlita.png" : "/assets/Gizmito.png";
function portraitImg(name,cls){
  const img=el("img");
  img.src=hostPortrait(name);
  img.alt=hostName(name);
  img.width=80;img.height=80;
  if(cls)img.className=cls;
  return img;
}
const player=$("audio-player");
let episode=null,config=null,selected=null,followLatest=true,busy=false,playing=false,posting=false,settingUp=false,timer=null;
function renderStepStates(){
  const awaiting=!!episode?.plan&&!episode.plan.approved;
  const ready={prepare:!!episode,live:!!episode&&!awaiting,review:episode?.status==="finished"};
  for(const id of ["prepare","live","review"]){
    const tab=$("tab-"+id);if(!tab)continue;
    tab.dataset.stepState=$("view-studio").dataset.workspace===id?"active":ready[id]?"ready":"pending";
  }
}
let track=null,previewBusy=false,previewUrls=new Map(),profiles=null,defaults=null,traitCatalog=null,view="archive",viewerKey=null,viewers=[],showAlignment=false;
let audienceRequest=0,historyRequest=0,toastTimer=null;
function closeMoreMenu(){
  const nav=document.querySelector(".nav"),more=$("nav-more");
  nav?.classList.remove("more-open");
  more?.setAttribute("aria-expanded","false");
}
function toggleMoreMenu(){
  const nav=document.querySelector(".nav"),more=$("nav-more"),sheet=$("nav-more-sheet");
  if(!nav||!more||!sheet)return;
  const open=!nav.classList.contains("more-open");
  nav.classList.toggle("more-open",open);
  more.setAttribute("aria-expanded",String(open));
  if(open)sheet.querySelector(".nav-btn")?.focus({preventScroll:true});
}
let planRenderKey=null,planDraft=null,planDirty=false,planBusy=false,setupAction=null;
const audioMonitor=new AudioMonitor($("audio-monitor"),soundNames);
const scene=new ScenePlayer({onUpdate:updateScene,onStarted:playbackStarted,onEnded:finishTrack});
let queueSession=null,queuePollTimer=null,queuePausePromise=Promise.resolve();
let prefetchJob=null, gapStart=null, gapExpected=null, gapLast=null, gapTotal=0, gapCount=0;
let preload=null, preloadTimer=null;
let station=null,stationPolling=false;
const stationActive=()=>station?.episodeId===episode?.id&&["scheduled","warming","on_air","recovering"].includes(station?.state);
const workspace=new StudioWorkspace($("view-studio"),id=>{renderStepStates();if(id==="audio")redrawAudioConsole();});
function redrawAudioConsole(){
  requestAnimationFrame(()=>{
    audioMonitor.signature=null;
    if(audioMonitor.scene)audioMonitor.update(audioMonitor.scene,audioMonitor.episodeId,audioMonitor.latest,audioMonitor.server);
    window.dispatchEvent(new Event("resize"));
  });
}
function closeAudioDrawer(){
  if($("workspace-audio")?.hidden)return;
  workspace.setDrawer(false);
  workspace.active=workspace.step;
  $("tab-audio")?.focus({preventScroll:true});
}
function openLiveTab(name){
  const tabs=[...document.querySelectorAll("[data-live-tab]")];
  const panels=[...document.querySelectorAll("[data-live-panel]")];
  if(!tabs.length)return;
  for(const tab of tabs){
    const selected=tab.dataset.liveTab===name;
    tab.classList.toggle("active",selected);
    tab.setAttribute("aria-selected",String(selected));
    tab.tabIndex=selected?0:-1;
  }
  for(const panel of panels)panel.hidden=panel.dataset.livePanel!==name;
}
function setModFilter(name){
  document.querySelectorAll("[data-mod-filter]").forEach(btn=>{
    const selected=btn.dataset.modFilter===name;
    btn.classList.toggle("active",selected);
    btn.setAttribute("aria-pressed",String(selected));
  });
  const comments=$("comments");
  if(comments)comments.hidden=name!=="approved";
  document.querySelectorAll("[data-mod-panel]").forEach(panel=>{panel.hidden=panel.dataset.modPanel!==name;});
}
document.addEventListener("invalid",e=>{if(e.target?.closest("#setup"))workspace.open("prepare");revealInvalid(e.target);},true);

function el(tag,text,cls) {
  const node=document.createElement(tag);
  if(text!==undefined) node.textContent=text;
  if(cls) node.className=cls;
  return node;
}
function dateLabel(value){ return value ? new Date(value).toLocaleString("es-PE",{dateStyle:"short",timeStyle:"short"}) : "—"; }
function duration(value){const n=Math.round(value||0);return String(Math.floor(n/60)).padStart(2,"0")+":"+String(n%60).padStart(2,"0");}
function showError(error){ $("error-text").textContent=error instanceof Error?error.message:String(error); $("error").hidden=false; }
function clearError(){$("error").hidden=true;}
function toast(message){clearTimeout(toastTimer);$("toast").textContent=message;$("toast").hidden=false;toastTimer=setTimeout(()=>{$("toast").hidden=true;},2600);}
async function api(path,method="GET",body,raw=false,operationId=null){
  const opts={method,headers:{"Content-Type":"application/json"}};
  if(operationId)opts.headers["X-Operation-Id"]=operationId;
  if(body!==undefined) opts.body=JSON.stringify(body);
  const res=await fetch("/api"+path,opts);
  if(!res.ok){
    let message="HTTP "+res.status;
    try{const result=await res.json();if(typeof result.detail==="string")message=result.detail;else if(Array.isArray(result.detail))message=result.detail.map(x=>x.msg).join("\n");}catch{}
    const error=new Error(message);error.status=res.status;throw error;
  }
  if(raw)return res.blob();
  return res.status===204?null:res.json();
}
function pausePreviews(){ for(const a of document.querySelectorAll(".profile-preview-audio"))a.pause(); }
function stopAuto(pause=true){
  playing=false;clearTimeout(timer);timer=null;pauseQueue();
  gapStart=null;gapExpected=null;
  if(pause&&!player.paused)player.pause();
  if(pause)scene.pause();
  refreshControls();
}
function heardIndex(){
  if(!episode)return 0;
  return Number(sessionStorage.getItem("gp-heard-"+episode.id)||0);
}
function markHeard(index){
  if(episode) sessionStorage.setItem("gp-heard-"+episode.id,String(Math.max(heardIndex(),index)));
}
function pendingAudio(){
  const last=episode?.turns.at(-1);
  return episode?.config.audio_enabled&&last&&last.index>heardIndex()&&!last.airing_completed_at?last:null;
}
function currentTurn(){return episode?.turns.find(t=>t.index===selected);}
function refreshControls(){
  const awaiting=!!episode?.plan&&!episode.plan.approved;
  const active=!!episode&&episode.status!=="finished"&&!awaiting;
  const advanceable=!awaiting&&(active||!!pendingAudio());
  $("play").disabled=stationActive()||!advanceable||(busy&&!playing)||previewBusy;
  $("play").textContent=playing?"Pausar":"Emitir";$("play").dataset.playing=String(playing);$("play").title="Reproducción automática del episodio";
  for(const id of ["audition-single","audition-joint"])$(id).disabled=previewBusy||busy||!config?.elevenlabs_configured;
  $("step").disabled=stationActive()||!advanceable||busy||playing||previewBusy;
  $("send-comment").disabled=!active||posting||!!episode?.show?.finish_requested;
  $("export").disabled=!episode;
  $("new").disabled=!episode||busy||posting||settingUp;
  $("archive-new").disabled=busy||posting||settingUp;
  $("create").disabled=!!episode||settingUp||!config;
  $("create").textContent=settingUp&&setupAction==="episode"?($("mode").value==="live"&&$("source-mode").value==="podcast"?"Preparando guion con IA…":"Preparando episodio…"):"Preparar episodio";
  for(const id of ["title","guide","mode","source-mode","narrator","source-kind","genre","voice-direction","dynamic-create","turns-per-beat","podcast-rhythm","podcast-execution","audio-create","conversational-audio","autonomous-studio","audience-intelligence","automatic-moderation","continuous-show","audience-break-seconds","natural-turntaking","sound-create","sound-level","audience-mode","fluid-create","memory-create","idea-premise","propose-idea","generate-story"]) $(id).disabled=!!episode||settingUp;
  $("propose-idea").textContent=settingUp&&setupAction==="idea"?"Proponiendo idea…":"Proponer idea";
  $("generate-story").textContent=settingUp&&setupAction==="story"?"Generando historia…":"Generar historia";
  $("audience-mode").disabled=!!episode||settingUp||!$("sound-create").checked;
  $("sound-level").disabled=!!episode||settingUp||!$("sound-create").checked;
  $("sound-level-value").textContent=$("sound-level").value+"%";
  if(!episode&&!config?.elevenlabs_configured)$("audio-create").disabled=true;
  if(!config)$("mode").disabled=true;
  renderSourceControls();
  $("audio-toggle").checked=!!episode?.config.audio_enabled;
  $("audio-toggle").disabled=stationActive()||!episode||busy||previewBusy||(!config?.elevenlabs_configured&&!episode.config.audio_enabled);
  $("prefetch-toggle").checked=episode?.config.prefetch_enabled??true;
  $("prefetch-toggle").disabled=stationActive()||!episode||busy||episode.status==="finished";
  $("speed").disabled=!!episode?.config.audio_enabled;
  const turn=currentTurn();
  $("copy").disabled=!turn;
  $("turn-select").disabled=!episode?.turns.length;
  $("play-turn").disabled=stationActive()||!turn||busy||previewBusy||(!turn.audio&&!config?.elevenlabs_configured);
  $("play-turn").textContent=turn?.audio?"▶ Reproducir audio":"▶ Generar y escuchar";
  $("alignment").disabled=!turn?.audio;
  $("alignment").textContent=showAlignment?"Ver turno":"Ver tiempos";
  const status=$("status");const dot=el("span",undefined,"online-dot"+(playing||busy?" active":""));
  const stationState=stationActive()?({scheduled:"Programado",warming:"Preparando emisión",on_air:"Emisión servidor",recovering:"Recuperando reserva"}[station.state]):null;
  const label=stationState|| (settingUp?({idea:"Proponiendo idea…",story:"Generando historia…",episode:"Preparando episodio…"}[setupAction]||"Preparando…"):busy?"Generando…":awaiting?"Borrador":playing?"En vivo":episode?.status==="finished"?"Terminado":episode&&!episode.turns.length?"Guion aprobado":episode?"En pausa":"Sin episodio");
  status.replaceChildren(dot,document.createTextNode(label));
  renderStepStates();
  $("view-studio").classList.toggle("has-episode",!!episode);
  document.body.classList.toggle("on-air",!!playing||station?.state==="on_air"&&stationActive());
  const lamp=$("on-air-lamp");
  if(lamp)lamp.textContent=playing||station?.state==="on_air"&&stationActive()?"ON AIR":stationState?stationState.toUpperCase():episode?.status==="finished"?"FINALIZADO":episode?"EN PAUSA":"EN ESPERA";
  document.querySelectorAll(".profile-preview-button").forEach(b=>b.disabled=previewBusy||busy||!config?.elevenlabs_configured);
  document.querySelectorAll(".behavior-preview-button").forEach(b=>b.disabled=previewBusy||busy||!config?.novita_configured);
  $("server-start").disabled=!episode||!episode.config.audio_enabled||!episode.config.prefetch_enabled||stationActive()||busy||playing||awaiting||!advanceable;
  $("server-pause").disabled=!stationActive();$("server-listen").disabled=!stationActive();
  $("reopen-activity").disabled=!operationProgress.current;
  renderBuffer();updatePlanButtons();renderDelivery();
}
function audienceWaitLabel(show){
  if(show?.phase==="break")return "Descanso programado";
  if(show?.final_idle_remaining!=null)return "Última ronda · cierre en "+show.final_idle_remaining+" s sin comentarios";
  if(show?.finish_requested)return "Preparando despedida";
  if(show?.queued?.length)return "Ronda de audiencia · siguiente tema preparado";
  if(show?.producer_policy?.close_when_empty===false)return "Cabina abierta · cierre manual";
  return "Ronda de audiencia · esperando comentarios aprobados";
}
function renderBuffer(){
  const b=episode?.buffer||{status:"idle"};
  const enabled=episode?.config.prefetch_enabled??true;
  let text="En espera";
  if(episode?.status==="finished")text="Episodio finalizado";
  else if(b.status==="waiting_audience")text=audienceWaitLabel(b.show||episode?.show);
  else if(b.status==="awaiting_approval")text="Aprueba el guion antes de emitir";
  else if(b.status==="preparing")text=episode?.config.audio_enabled?"Preparando diálogo y voz…":"Preparando diálogo…";
  else if(b.status==="ready")text=(b.speaker?hostName(b.speaker)+" · ":"")+"Listo";
  else if(b.status==="text_ready")text="Texto listo · voz pendiente";
  else if(b.status==="failed")text="Se reintentará al avanzar";
  else if(episode&&!enabled)text="Anticipación desactivada";
  else if(episode&&playing)text="Esperando siguiente turno";
  const queued=b.kind==="queue";
  $("buffer-heading").textContent=queued?"Reserva de emisión":"Próxima intervención";
  $("buffer-chat").hidden=!queued||!b.chat_status||b.chat_status==="idle";
  const reserveError=b.generation_error||b.reserve_audio_error;
  $("buffer-work").hidden=!queued||(!b.generating_text&&!b.synthesizing&&!reserveError&&!b.dialogue_failures);
  $("buffer-work").textContent=[b.generating_text?"Texto en preparación":null,b.synthesizing?"Voz: "+b.synthesizing+" en proceso":null,reserveError?"Reserva: "+reserveError:null,b.dialogue_failures?"Toma conjunta no disponible · voz individual":null].filter(Boolean).join(" · ");
  if(queued){
    const chatLabels={pending:"Comentario en espera",preparing:"Preparando respuesta en segundo plano",ready:"Respuesta lista · entra en la próxima pausa",responding:"Atendiendo comentario",voice_error:"Respuesta pendiente de voz"};
    $("buffer-chat").textContent=chatLabels[b.chat_status]||"";
    if(episode?.status!=="finished"){
      const count=(b.ready_turns||0)+" listos · "+(b.ready_seconds||0).toFixed(1)+" s";
      text=(b.status==="waiting_audience"?audienceWaitLabel(b.show||episode?.show):b.status==="failed"?"Reserva con error":playing&&queueSession&&!queueSession.warmed?"Preparando arranque":b.head_ready?"Reserva lista":b.status==="preparing"?"Preparando reserva":"Reserva en espera")+" · "+count+" / "+(b.text_turns||0)+" textos";
    }
  }
  $("buffer-state").textContent=text;
  $("buffer-state").title=b.audio_error||reserveError||"";
  $("buffer-dot").className="buffer-dot "+b.status;
  $("metric-prefetch").textContent=episode?.metrics.prefetched_turns||0;
  $("metric-airing").textContent=episode?.turns.filter(t=>t.airing_completed_at).length||0;
  $("metric-reserve-target").textContent=(b.target_seconds||40)+" s";
  $("metric-gap").textContent=gapLast===null?"—":(gapLast/1000).toFixed(2)+" s";
  $("metric-gap-avg").textContent=gapCount?(gapTotal/gapCount/1000).toFixed(2)+" s":"—";
}
function resetBufferClient(){
  pauseQueue();prefetchJob=null;
  gapStart=null;gapExpected=null;gapLast=null;gapTotal=0;gapCount=0;
}
function rollingQueue(){return !!episode&&(episode.config.source_mode!=="podcast"||episode.plan?.approved);}
function pauseQueue(){
  clearTimeout(queuePollTimer);queuePollTimer=null;
  const job=queueSession;queueSession=null;
  if(job){job.cancelled=true;queuePausePromise=Promise.resolve(job.promise).catch(()=>{}).then(()=>api("/episodes/"+job.id+"/buffer/pause","POST")).catch(()=>{});}
}
function acceptQueue(job,data){
  if(queueSession!==job||job.cancelled||episode?.id!==job.id)return;
  episode.buffer=data;if(data.show&&data.show.topic_index===episode.show?.topic_index)episode.show=data.show;renderBuffer();renderShow();
}
function pollQueue(job){
  clearTimeout(queuePollTimer);
  if(queueSession!==job||job.cancelled||!playing||episode?.status==="finished")return;
  queuePollTimer=setTimeout(async()=>{
    if(queueSession!==job||job.cancelled)return;
    try{const data=await api("/episodes/"+job.id+"/buffer");acceptQueue(job,data);}catch{}
    pollQueue(job);
  },900);
}
function startQueue(retry=false){
  if(!rollingQueue()||episode.status==="finished"||!episode.config.prefetch_enabled)return null;
  if(queueSession?.id===episode.id)return queueSession;
  const job={id:episode.id,cancelled:false,warmed:false,promise:null};
  queueSession=job;
  job.promise=queuePausePromise.then(()=>job.cancelled?null:api("/episodes/"+job.id+"/buffer","POST",{retry})).then(data=>{
    if(job.cancelled||!data)return null;
    acceptQueue(job,data);pollQueue(job);return data;
  }).catch(error=>{
    if(queueSession===job){episode.buffer={kind:"queue",status:"failed",audio_error:error.message};renderBuffer();}
    throw error;
  });
  // A playback callback may start the queue without awaiting it.
  job.promise.catch(()=>{});
  return job;
}
async function waitQueue(manual=false){
  const job=startQueue(true);
  if(!job)return false;
  await job.promise;
  const initial=!job.warmed&&!manual;
  const deadline=performance.now()+(initial?150000:120000);
  while(queueSession===job&&!job.cancelled&&episode?.id===job.id&&(manual||playing)){
    const data=await api("/episodes/"+job.id+"/buffer");
    if(job.cancelled||queueSession!==job)return false;
    acceptQueue(job,data);
    if(data.head_ready&&(!initial||data.warmup_ready)){
      job.warmed=true;renderBuffer();return true;
    }
    if(data.status==="waiting_audience"){job.warmed=true;if(!manual&&playing)schedule(1200);return false;}
    if(initial&&(data.generation_error||data.reserve_audio_error))throw new Error("No se completó la precarga: "+(data.generation_error||data.reserve_audio_error));
    if(data.status==="failed"&&!data.head_ready)throw new Error(data.audio_error||data.generation_error||"No se pudo preparar la reserva.");
    if(performance.now()>=deadline)throw new Error("La precarga no alcanzó la reserva requerida a tiempo. Reintenta para completar la reserva.");
    await new Promise(resolve=>setTimeout(resolve,450));
  }
  return false;
}
function startPrefetch(force=false){
  if(!episode||(episode.plan&&!episode.plan.approved)||episode.status==="finished"||(!force&&(!playing||!episode.config.prefetch_enabled)))return null;
  if(rollingQueue()&&episode.config.prefetch_enabled){
    const job=startQueue();return job?.promise||null;
  }
  const id=episode.id,index=episode.turns.length+1;
  if(prefetchJob?.id===id&&prefetchJob.index===index)return prefetchJob.promise;
  if(!force&&(episode.buffer?.status==="ready"||
      (episode.buffer?.status==="text_ready"&&episode.buffer.audio_error)))return null;
  const job={id,index,promise:null};
  prefetchJob=job;
  episode.buffer={status:"preparing",index};renderBuffer();
  job.promise=api("/episodes/"+id+"/prepare","POST",{expected_index:index}).then(result=>{
    if(prefetchJob===job&&episode?.id===id&&episode.turns.length+1===index){episode.buffer=result;renderBuffer();}
    return result;
  }).catch(error=>{
    if(prefetchJob===job&&episode?.id===id&&episode.turns.length+1===index){episode.buffer={status:"failed",index,audio_error:error.message};renderBuffer();}
    return null;
  });
  return job.promise;
}
async function awaitPrefetch(){
  if(!episode||rollingQueue()&&episode.buffer?.kind==="queue")return;
  const index=episode.turns.length+1;
  if(prefetchJob?.id===episode.id&&prefetchJob.index===index)await prefetchJob.promise;
  else if(episode.buffer?.status==="preparing")await startPrefetch(true);
}
function effectiveAudience(c){
  const mode=c.audience_mode||"off",serious=["horror","debate"].includes(c.genre)||c.source_kind==="factual",literal=["story_read","story_adapt"].includes(c.source_mode);
  if(mode==="off"||!c.sound_enabled)return "off";
  if(mode==="auto")return serious?"off":literal||c.genre==="storytelling"||c.source_kind==="story"?"bookends":"live";
  return serious||literal||mode==="bookends"?"bookends":"live";
}
const audienceDescriptions={
  off:"Sin producción adicional de público: se conserva la dirección narrativa.",
  bookends:"Aplausos simulados con fundidos en la bienvenida y la despedida; sin reacciones durante el tema.",
  live:"Público simulado: aplausos iniciales y finales, ambiente discreto y reacciones justificadas. No representa espectadores reales."
};
function renderSourceControls(){
  const source=episode?.config.source_mode||$("source-mode").value;
  const podcast=source==="podcast",story=source==="story_read"||source==="story_adapt";
  const kind=$("source-kind").value;
  const mode=episode?.config.mode||$("mode").value;
  const modeNote=$("mode-note");
  modeNote.classList.toggle("warning",mode==="demo"||!config);
  if(!config)modeNote.textContent="Comprobando conexión…";
  else if(mode==="demo"){
    const missing=[!config.novita_configured?"NOVITA_API_KEY":null,!config.jev_configured?"JEV_API_KEY":null].filter(Boolean);
    modeNote.textContent="ENSAYO SIN IA: el guion usa extractos y plantillas, no interpreta la historia."+
      (missing.length?" Para usar IA real, configura "+missing.join(" y ")+".":" Selecciona IA real para generar un diálogo natural.");
  }else modeNote.textContent=settingUp&&setupAction==="episode"&&podcast?"El motor está preparando el guion. Si recibe una respuesta incompleta, intentará corregirla o reconstruirla por bloques. Esto puede tardar.":"IA real: el motor interpreta el material y revisa el resultado.";
  $("narrator-option").hidden=!(story||podcast);
  $("source-kind-option").hidden=!podcast;
  $("turns-option").hidden=story||podcast;
  $("podcast-rhythm-option").hidden=!podcast;
  $("podcast-execution-option").hidden=!podcast;
  $("agenda-options").hidden=!podcast;
  $("promotion-panel").hidden=!podcast;
  $("prep-hero").hidden=!!episode;
  $("extra-exchanges").disabled=!!episode||settingUp||$("podcast-execution").value!=="organic";
  $("target-minutes").disabled=!!episode||settingUp;
  $("add-promotion").disabled=!!episode||settingUp||$("promotion-fields").children.length>=2;
  for(const field of $("promotion-fields").querySelectorAll("input,textarea,select,button"))field.disabled=!podcast||!!episode||settingUp;
  const free=$("podcast-execution").value==="organic",autonomous=$("podcast-execution").value!=="scripted";
  $("execution-hint").textContent=free?(mode==="demo"?"Ensayo local: se leerá el respaldo, no se simula una conversación libre. Cambia a IA real.":"Los personajes reciben ideas y hechos, no el libreto. Pueden escuchar, reaccionar brevemente y cambiar de intención. JEV conserva la continuidad; ante fallos se usa el respaldo aprobado."):autonomous?(mode==="demo"?"En ensayo sin IA se usa el guion de respaldo. Cambia a IA real para decisiones autónomas.":"Cada personaje utiliza su ficha vigente para decidir la intención, redactar y actuar. JEV revisa cada adaptación. Usa más tokens y puede tardar más; la pauta aprobada sirve de respaldo."):"Las palabras aprobadas no cambian aunque modifiques las barras; solo cambia la actuación posible. Para escuchar cambios de personalidad en las palabras, elige Podcast autónomo o prepara una pauta nueva.";
  $("conversational-audio").closest("label").hidden=!(podcast&&free);
  $("natural-turntaking").closest("label").hidden=!(podcast&&free);
  $("autonomous-studio").closest("label").hidden=!(podcast&&free);
  const rhythm=$("podcast-rhythm").value;
  $("rhythm-hint").textContent=rhythm==="classic"?"Dos intervenciones principales por bloque.":rhythm==="dynamic"?"Cuatro réplicas ágiles por bloque. Se generan por lotes cuando hace falta.":"Seis réplicas por bloque para explorar más ideas; aumenta el número de síntesis de voz.";
  $("narrator-label").textContent=podcast?"Conductor principal · ambos conversan":"Narrador principal";
  for(const option of $("narrator").options)option.textContent=podcast?(option.value==="gizmito"?"Gizmito inicia":"Perlita inicia"):(option.value==="gizmito"?"Gizmito · Perlita reacciona":"Perlita · Gizmito reacciona");
  $("guide").required=!podcast||kind==="story";
  $("guide").minLength=$("guide").required?10:0;
  $("guide-label").textContent=story?"Texto completo del relato":podcast?"Material de referencia (opcional para un tema o titular)":"Texto guía";
  $("guide-hint").textContent=story?"Pega el cuento completo sin instrucciones al narrador.":podcast?(kind==="factual"?"Pega fuentes o datos con fecha si los tienes. Con solo el título, se prepara contexto general y preguntas; no hay búsqueda externa automática.":"Pega la historia, apuntes o datos. También puedes empezar con el título de un tema."):"Separa apartados con líneas en blanco. Para un podcast a dos voces con guion previo, elige Podcast dialogado.";
  $("source-mode-hint").textContent=source==="story_read"?"Se narra cada fragmento en orden; el compañero puede reaccionar.":source==="story_adapt"?"Adaptación de cada fragmento con narrador fijo y revisión de JEV.":podcast?(free?"Aprueba las ideas y los hechos de cada momento. Las palabras se deciden al conversar.":autonomous?"Aprueba una pauta de puntos narrativos; los personajes decidirán cómo expresarlos durante la emisión.":"Primero se genera un resumen y guion con los dos presentadores. Revísalo y apruébalo antes de emitir."):"El género define la actuación, no cómo se usa el texto.";
  const format=effectiveAudience(episode?.config||{audience_mode:$("audience-mode").value,sound_enabled:$("sound-create").checked,genre:$("genre").value,source_kind:kind,source_mode:source});
  $("audience-production-option").hidden=!(episode?.config.sound_enabled??$("sound-create").checked);
  $("audience-production-hint").textContent=audienceDescriptions[format];
  $("source-advice").hidden=!!episode||story||podcast||$("guide").value.length<800;
}
function updatePlanButtons(){
  const plan=episode?.plan,editable=!!plan&&!plan.approved&&!episode.turns.length;
  $("plan-review-btn").hidden=!editable||episode?.config.mode!=="live"||plan?.review==="grounded";
  $("plan-review-btn").disabled=!editable||planDirty||planBusy||busy;
  $("plan-save").disabled=!editable||!planDirty||planBusy||busy;
  $("plan-regenerate").disabled=!editable||planBusy||busy;
  $("plan-approve").disabled=!editable||planDirty||planBusy||busy;
  $("plan-save").hidden=!editable;$("plan-regenerate").hidden=!editable;$("plan-approve").hidden=!editable;
  $("plan-refine-btn").hidden=!editable;$("plan-refine").disabled=!editable||planBusy||busy;
  $("plan-refine-btn").disabled=!editable||planBusy||busy||!$("plan-refine").value.trim();
  const refineBox=document.querySelector(".plan-refine");if(refineBox)refineBox.hidden=!editable;
  $("plan-use-ai").hidden=!(plan&&episode.config.mode==="demo"&&config?.live_available);
  $("plan-use-ai").disabled=busy||planBusy||posting||settingUp;
}
function renderPlan(){
  const plan=episode?.plan,panel=$("plan-panel");panel.hidden=!plan;
  if(!plan){planRenderKey=null;planDraft=null;planDirty=false;return;}
  const key=episode.id+":"+plan.revision+":"+plan.approved;
  if(key===planRenderKey){updatePlanButtons();return;}
  planRenderKey=key;planDraft=structuredClone(plan.draft);planDirty=false;
  panel.open=!plan.approved;
  const edit=!plan.approved&&!episode.turns.length;
  const free=episode.config.podcast_execution==="organic",autonomous=episode.config.podcast_execution!=="scripted";
  $("plan-heading").textContent=free?"Agenda del estudio · conversación libre":autonomous?"Pauta editorial · conversación autónoma":"Guion editorial";
  $("plan-approve").textContent=autonomous?"Aprobar pauta":"Aprobar guion";
  const labels={grounded:"Revisión completada",needs_revision:"Hallazgos editoriales",unavailable:"Revisión técnica incompleta",demo:"Ensayo SIN IA"};
  $("plan-status").textContent=(plan.approved?(plan.approved_by_studio?"Validado automáticamente":"Aprobado"):"Borrador")+" · v"+plan.revision+" · "+labels[plan.review]+" · "+(plan.draft.segments.reduce((n,s)=>n+s.lines.length,0))+" intervenciones previstas";
  const root=$("plan-content");root.replaceChildren();
  const isDemo=episode.config.mode==="demo";
  const warning=el("div",isDemo?"ENSAYO SIN IA. Estas líneas son extractos y plantillas; no representan la capacidad de DeepSeek. "+(config?.live_available?"Usa «Rehacer esta pauta con IA» para obtener un guion interpretado.":"Configura Novita y JEV para preparar un guion real."):plan.review_note,
    "plan-review "+(isDemo||plan.review==="needs_revision"||plan.review==="unavailable"?"warning":""));
  root.append(warning);
  if(plan.character_bible){
    const versions=Object.entries(plan.character_bible).filter(([,p])=>p.profile_version).map(([who,p])=>hostName(who)+" v"+p.profile_version);
    if(versions.length){
      root.append(el("p","Fichas usadas al preparar: "+versions.join(" · ")+". Los cambios de personalidad requieren preparar una nueva pauta para modificar el guion escrito. La actuación autónoma, la conversación libre y la voz usan la ficha vigente.","hint"));
      const audit=el("details",undefined,"program-reference-panel");
      audit.append(el("summary","Directrices de personalidad enviadas a DeepSeek"));
      const labels={assertiveness:"Firmeza",empathy:"Empatía",playfulness:"Espíritu juguetón",openness:"Apertura",competitiveness:"Competitividad",initiative:"Iniciativa",impulsiveness:"Impulsividad",curiosity:"Curiosidad",fear_sensitivity:"Sensibilidad al miedo",patience:"Paciencia",interruptions:"Interrupciones"};
      for(const [who,p] of Object.entries(plan.character_bible)){
        if(!p.trait_direction)continue;
        audit.append(el("strong",hostName(who)));
        for(const [trait,direction] of Object.entries(p.trait_direction)){
          const value=p.cognition?.[trait]??p.interaction?.[trait];
          audit.append(el("p",(labels[trait]||trait)+": "+(/^\d+% · /.test(direction)?direction:Math.round((value??0)*100)+" % · "+direction),"hint"));
        }
      }
      root.append(audit);
    }
  }
  if(plan.review_checks?.length){
    const detail=el("div",undefined,"editorial-checks");
    const criteria={grounding:"Fidelidad al material",naturalness:"Naturalidad del diálogo"};
    const statuses={passed:"Sin hallazgos importantes",polish:"Pulido opcional",needs_revision:"Revisar contenido",unavailable:"No completado"};
    for(const check of plan.review_checks){
      const item=el("div",undefined,"editorial-check "+check.status);
      item.append(el("strong",criteria[check.criterion]||check.criterion),el("span",statuses[check.status]||check.status,"badge"));
      const prefix=check.block?"Bloque "+check.block+" · ":"";
      item.append(el("p",prefix+check.detail,"hint"));
      if(check.block){
        const jump=el("button","Ir al bloque "+check.block,"button outline");
        jump.type="button";jump.addEventListener("click",()=>document.getElementById("editorial-block-"+check.block)?.scrollIntoView({behavior:"smooth",block:"start"}));item.append(jump);
      }
      detail.append(item);
    }
    root.append(detail);
  }
  if(plan.preflight?.body_turns){
    const rehearsal=el("section",undefined,"plan-sonic-summary");
    rehearsal.append(el("strong","Ensayo estructural · sin generar voces"));
    for(const [who,stats] of Object.entries(plan.preflight.hosts||{}))
      rehearsal.append(el("p",hostName(who)+": "+Math.round((stats.word_share||0)*100)+" % de las palabras · "+stats.turns+" intervenciones · "+stats.questions+" preguntas","hint"));
    rehearsal.append(el("p",plan.preflight.intent_coverage+" intenciones anotadas · "+plan.preflight.consecutive_questions+" preguntas consecutivas como máximo","hint"));
    const follow=plan.preflight.question_followups;if(follow?.opportunities)rehearsal.append(el("p",follow.annotated+" de "+follow.opportunities+" preguntas anotadas seguidas de una intención de respuesta o aclaración. Es un indicador estructural.","hint"));
    const oral=plan.preflight.oral;if(oral)rehearsal.append(el("p",oral.short+" réplicas breves · "+oral.medium+" intercambios · "+oral.long+" desarrollos · "+oral.distinct_planned_pauses+" pausas distintas","hint"));
    for(const warning of plan.preflight.advisories||[])rehearsal.append(el("p",warning,"hint"));
    rehearsal.append(el("p","Indicadores orientativos del borrador guardado; no simulan la conversación ni certifican su calidad.","hint"));
    root.append(rehearsal);
  }
  if(episode.config.cross_episode_memory){
    const memory=el("details",undefined,"program-reference-panel");memory.open=!!plan.memory_context?.length;
    memory.append(el("summary","Memoria recuperada · "+(plan.memory_context?.length||0)+" fragmentos disponibles para el guion"));
    if(!plan.memory_context?.length)memory.append(el("p",episode.config.source_kind==="factual"?"En actualidad, los recuerdos no se usan como evidencia.":"No se encontraron recuerdos pertinentes o este episodio es un ensayo local.","hint"));
    for(const ref of plan.memory_context||[])memory.append(memoryCard(ref,false));
    const learning=plan.learning_context;
    if(learning?.episodes){
      memory.append(el("strong","Dirección aprendida · "+learning.episodes+" episodios del mismo género"));
      for(const [who,observed] of Object.entries(learning.hosts||{})){
        memory.append(el("p",hostName(who)+": "+observed.frequent_acting_emotions.map(e=>emotions[e]||e).join(", ")+" · participación media "+Math.round((observed.average_word_share||0)*100)+" % de las palabras","hint"));
      }
      for(const item of learning.operator_feedback||[])memory.append(el("p",hostName(item.speaker)+" · "+(item.direction||item.rating)+" ("+item.count+")","hint"));
      for(const advice of learning.suggestions||[])memory.append(el("p",advice,"hint"));
    }
    root.append(memory);
  }
  if(episode.config.sound_enabled){
    const body=planDraft.segments.filter(s=>s.phase==="body").flatMap(s=>s.lines);
    const all=planDraft.segments.flatMap(s=>s.lines);
    const cues=all.reduce((sum,l)=>sum+(l.sound_design?.length||0),0);
    const bodyCues=body.reduce((sum,l)=>sum+(l.sound_design?.length||0),0);
    const soundSummary=el("div",undefined,"plan-sonic-summary");
    soundSummary.append(el("strong","Dirección sonora prevista"),el("p",cues+" efectos · "+bodyCues+" durante el desarrollo · "+all.filter(l=>!l.sound_design?.length).length+" intervenciones limpias","hint"));
    const format=effectiveAudience(episode.config);
    if(format!=="off")soundSummary.append(el("p",audienceDescriptions[format]+" La dirección de cabina se añade al emitir, independientemente de las anotaciones narrativas.","hint"));
    if(edit)soundSummary.append(el("p","Marcas opcionales al editar el diálogo: [amb:rain] o [amb:rain_05] para iniciar lluvia; [sfx:knock_02] después de una frase; [amb:silencio] para terminar ambiente. Al guardar se separan del texto hablado.","hint"));
    root.append(soundSummary);
  }
  if(free)root.append(el("p","Agenda = lo que debe conocer el personaje. Respaldo = palabras que se usarán solo si falla la generación/revisión o baja la reserva. En una réplica de escucha no hay hechos nuevos obligatorios.","hint"));
  else if(autonomous)root.append(el("p","La pauta fija los puntos y el orden. En IA real, la intención y la respuesta se deciden durante el episodio; cada punto sirve de respaldo si la adaptación no se valida.","hint"));
  const dirty=()=>{planDirty=true;updatePlanButtons();$("plan-status").textContent="Cambios sin guardar · v"+plan.revision;};
  const field=(label,text,change,rows=2,max=600)=>{
    const group=el("label",label),input=el("textarea");input.rows=rows;input.maxLength=max;input.value=text;input.disabled=!edit;
    input.addEventListener("input",()=>{change(input.value);dirty();});group.append(input);return group;
  };
  root.append(field("Resumen editorial",planDraft.summary,v=>planDraft.summary=v,3,1600));
  if(planDraft.caveats.length){
    const list=el("ul",undefined,"plan-caveats");for(const c of planDraft.caveats)list.append(el("li",c));root.append(list);
  }
  for(const [index,seg] of planDraft.segments.entries()){
    const block=el("section",undefined,"plan-segment");block.id="editorial-block-"+(index+1);
    const heading=el("div",undefined,"plan-segment-head");heading.append(el("strong",String(index+1).padStart(2,"0")+" · "+seg.title),el("span",seg.phase==="opening"?"Apertura":seg.phase==="closing"?"Cierre":seg.phase==="commercial"?"Publicidad":seg.phase==="explore"?"Exploración":"Desarrollo","badge"));block.append(heading);
    if(["commercial","explore"].includes(seg.phase)){block.append(el("p",seg.objective,"hint"));for(const l of seg.lines)block.append(el("p",hostName(l.speaker)+": "+l.text));root.append(block);continue;}
    const arc=plan.narrative_map?.find(a=>a.block===index+1);
    if(arc){
      block.append(el("p","Dirección narrativa · "+arc.moment+" · intensidad objetivo "+Math.round(arc.intensity*100)+" % — "+arc.direction,"hint"));
      if(arc.entry&&arc.exit)block.append(el("p","Entrada: "+arc.entry+". Salida: "+arc.exit+".","hint"));
    }
    if(edit)block.append(field("Título del bloque",seg.title,v=>seg.title=v,1,120),field("Objetivo",seg.objective,v=>seg.objective=v,2,400));
    else block.append(el("p",seg.objective,"hint"));
    if(seg.source_index){
      const ref=el("details",undefined,"plan-source");ref.append(el("summary","Soporte original · bloque "+seg.source_index),el("p",plan.source_blocks[seg.source_index-1]||""));block.append(ref);
    }
    for(const l of seg.lines){
      const row=el("div",undefined,"script-line "+l.speaker);row.append(el("strong",hostName(l.speaker),"script-speaker"));
      if(free){
        const type=el("label","Función de este momento"),choose=el("select");
        for(const [value,label] of [["point","Aportar el punto"],["exchange","Escuchar y reaccionar"]]){const o=el("option",label);o.value=value;choose.append(o);}
        choose.value=l.agenda_kind||"point";choose.disabled=!edit||seg.phase!=="body";
        choose.addEventListener("change",()=>{l.agenda_kind=choose.value;dirty();});type.append(choose);
        row.append(type,field("Agenda · ideas o hechos (no se lee literalmente)",l.agenda||"",v=>{l.agenda=v;},2,600));
      }
      row.append(field(free?"Texto de respaldo":autonomous?"Punto aprobado / respaldo":"Intervención prevista",l.text,v=>{l.text=v;l.sound_design=null;l.memory_ref=null;},3,600));
      if(l.memory_ref){const ref=plan.memory_context?.find(r=>r.reference_id===l.memory_ref);if(ref)row.append(el("p","Callback previsto: "+ref.title+" · turnos "+ref.first_turn+"–"+ref.last_turn,"hint"));}
      const controls=el("div",undefined,"script-controls");
      for(const [label,key,map] of [["Tono","tone",tones],["Emoción","emotion",emotions]]){
        const g=el("label",label),select=el("select");for(const [value,display] of Object.entries(map)){const o=el("option",display);o.value=value;select.append(o);}
        select.value=l[key];select.disabled=!edit;select.addEventListener("change",()=>{l[key]=select.value;dirty();});g.append(select);controls.append(g);
      }
      const intention=el("label","Intención"),intentSelect=el("select");
      const none=el("option","Sin anotación");none.value="";intentSelect.append(none);
      for(const [value,display] of Object.entries(intentNames)){const o=el("option",display);o.value=value;intentSelect.append(o);}
      intentSelect.value=l.intent||"";intentSelect.disabled=!edit;
      intentSelect.addEventListener("change",()=>{l.intent=intentSelect.value||null;dirty();});
      intention.append(intentSelect);controls.append(intention);
      row.append(controls);
      const acting=el("details",undefined,"plan-source");
      acting.append(el("summary",l.reaction_text?"Interrupción prevista: "+l.reaction_text:"Ritmo y reacción opcional"));
      const timing=el("label","Pausa después (ms)"),pause=el("input");pause.type="number";pause.min=100;pause.max=2000;pause.step=10;pause.value=l.pause_after_ms;pause.disabled=!edit;
      pause.addEventListener("change",()=>{l.pause_after_ms=Math.min(2000,Math.max(100,Number(pause.value)||450));pause.value=l.pause_after_ms;dirty();});timing.append(pause);
      acting.append(timing,field("Réplica breve del oyente",l.reaction_text||"",v=>l.reaction_text=v,1,80),
        field("Frase exacta tras la cual interviene",l.reaction_anchor||"",v=>l.reaction_anchor=v,2,200));
      row.append(acting);
      if(episode.config.sound_enabled&&l.sound_design!==null&&l.sound_design!==undefined){
        const sound=el("div",undefined,"plan-sound");
        sound.append(el("strong","Dirección sonora"));
        if(!l.sound_design.length)sound.append(el("p","Sin nuevos efectos · el ambiente previo puede continuar","hint"));
        else for(const c of l.sound_design){
          const item=el("p",(soundNames[c.category]||c.category)+" · "+({after:"después",before:"antes",during:"durante"}[c.placement])+" de «"+c.anchor+"» · "+({subtle:"Suave",normal:"Normal",accent:"Acento"}[c.intensity]||"Normal"),"hint");
          if(c.mix&&c.mix!=="auto")item.append(" · "+(c.mix==="beat"?"Acento breve":"Bajo la conversación"));
          if(c.reason)item.title=c.reason;
          sound.append(item);
          if(edit&&c.scope!=="stop"){
            const control=el("label","Mezcla del efecto"),select=el("select");
            for(const [value,label] of [["auto","Automática (recomendada)"],["overlap","Bajo la conversación"],["beat","Acento breve si corresponde"]]){
              const option=el("option",label);option.value=value;select.append(option);
            }
            select.value=c.mix||"auto";
            select.addEventListener("change",()=>{c.mix=select.value;dirty();});
            control.append(select);sound.append(control);
          }
        }
        row.append(sound);
      }
      block.append(row);
    }
    root.append(block);
  }
  updatePlanButtons();
}
function applyIdea(data){
  $("title").value=data.title;
  $("idea-premise").value=data.premise;
  $("genre").value=data.genre;
  $("source-mode").value=data.source_mode;
  $("source-kind").value=data.source_kind;
  renderSourceControls();
  $("idea-status").textContent=(data.review_note||"Idea lista.")+" Puedes editarla y pulsar Generar historia.";
}
async function proposeIdea(){
  if(episode||settingUp)return;
  const live=$("mode").value==="live";
  if(live&&(!await confirmDialog("Proponer una idea con IA consume tokens. ¿Continuar?")||episode||settingUp))return;
  settingUp=true;setupAction="idea";clearError();refreshControls();
  $("idea-status").textContent=live?"Pidiendo una idea a DeepSeek…":"Cargando una idea de ensayo…";
  try{
    const data=await trackedApi("Proponer idea","/ideas","POST",{mode:$("mode").value,genre:$("genre").value,hint:$("idea-premise").value.trim()});
    applyIdea(data);toast(live?"Idea propuesta. Revísala antes de generar la historia.":"Idea de ensayo cargada.");
  }catch(error){showError(error);$("idea-status").textContent="";}
  finally{settingUp=false;setupAction=null;refreshControls();}
}
async function generateStory(){
  if(episode||settingUp)return;
  const premise=$("idea-premise").value.trim()||$("guide").value.trim();
  if(premise.length<10){showError("Escribe o propón una idea de al menos diez caracteres antes de generar la historia.");return;}
  const live=$("mode").value==="live";
  if(live&&(!await confirmDialog("Generar la historia con IA consume tokens. ¿Continuar?")||episode||settingUp))return;
  settingUp=true;setupAction="story";clearError();refreshControls();
  $("idea-status").textContent=live?"Escribiendo la historia con DeepSeek…":"Cargando una historia de ensayo…";
  try{
    const data=await trackedApi("Generar historia / pauta","/stories","POST",{mode:$("mode").value,title:$("title").value,premise,genre:$("genre").value,source_kind:$("source-kind").value,source_mode:$("source-mode").value});
    $("title").value=data.title;$("guide").value=data.guide;renderSourceControls();
    $("idea-status").textContent=(data.review_note||"Historia lista.")+" Revisa el texto y pulsa Preparar episodio.";
    toast(live?"Historia generada. Revísala antes de preparar el guion.":"Historia de ensayo cargada.");
  }catch(error){showError(error);$("idea-status").textContent="No se pudo generar la historia. Puedes revisar la idea y reintentar.";}
  finally{settingUp=false;setupAction=null;refreshControls();}
}
async function planAction(kind){
  if(!episode?.plan||planBusy||busy)return;
  const p=episode.plan;
  // The dialog does not block the page: recheck the draft after every answer.
  const stale=()=>planBusy||busy||episode?.plan!==p;
  let body={expected_revision:p.revision};
  if(kind==="save")body.draft=planDraft;
  if(kind==="approve"){
    if(planDirty)return;
    if(["needs_revision","unavailable"].includes(p.review)){
      const message=p.review==="unavailable"
        ?"La revisión técnica de JEV no se completó. El servicio no ha confirmado ni rechazado el contenido. Puedes volver a revisar sin generar otro guion. ¿Aprobar este borrador tras revisarlo manualmente?"
        :"Hay hallazgos editoriales pendientes. "+p.review_note+" ¿Has revisado esos puntos y deseas aprobar manualmente este guion?";
      if(!await confirmDialog(message)||stale())return;
      body.acknowledge_warning=true;
    }
  }
  if(kind==="review"&&planDirty)return;
  if(kind==="regenerate"&&planDirty&&(!await confirmDialog("¿Descartar los cambios del borrador?")||stale()))return;
  if(kind==="refine"){
    const instruction=$("plan-refine").value.trim();
    if(instruction.length<3){showError("Escribe una indicación de al menos tres caracteres para afinar el guion.");return;}
    if(planDirty&&(!await confirmDialog("¿Descartar los cambios del borrador y afinar el guion?")||stale()))return;
    if(episode.config.mode==="live"&&(!await confirmDialog("Afinar el guion con IA consume tokens. ¿Continuar?")||stale()))return;
    body.instruction=instruction;
  }
  planBusy=true;busy=true;clearError();refreshControls();
  try{
    const path="/episodes/"+episode.id+"/plan"+(kind==="save"?"":"/"+kind);
    const next=await trackedApi({save:"Guardar guion",approve:"Aprobar guion",regenerate:"Regenerar guion",refine:"Afinar guion",review:"Revisar con JEV"}[kind],path,kind==="save"?"PUT":"POST",body);
    planRenderKey=null;mergeSnapshot(next,false);toast(kind==="approve"?"Guion aprobado. Ya puedes emitir.":kind==="refine"?"Guion afinado. Revísalo antes de aprobar.":kind==="review"?"Revisión JEV actualizada. Consulta el diagnóstico.":"Guion actualizado");
  }catch(error){showError(error);}
  finally{planBusy=false;busy=false;refreshControls();}
}
function renderGuide(){
  const parent=$("beats");parent.replaceChildren();
  const progress=episode?.story_progress,planProgress=episode?.plan_progress;
  $("rundown-title").textContent="Escaleta";
  const storyProgress=$("story-progress"),details=$("agenda-metrics");storyProgress.hidden=!progress&&!planProgress;storyProgress.replaceChildren();details.replaceChildren();
  if(planProgress){
    storyProgress.append(el("strong",planProgress.lines_delivered+" / "+planProgress.lines_total+(episode.config.podcast_execution!=="scripted"?" puntos recorridos":" líneas del guion")),el("span","Gizmito: "+planProgress.gizmito_lines+" · Perlita: "+planProgress.perlita_lines));
    if(episode.config.podcast_execution!=="scripted")storyProgress.append(el("span",(episode.config.podcast_execution==="organic"?"Libres: ":"Autónomas: ")+(planProgress.autonomous_lines||0)+" · Respaldo: "+(planProgress.fallback_lines||0)));
    if(episode.config.natural_turntaking)details.append(el("span","Entradas anticipadas: "+(planProgress.cut_ins||0)+" · palabra conservada: "+(planProgress.floor_holds||0)+" · devueltas: "+(planProgress.floor_returns||0)+" · muletillas recortadas: "+(planProgress.filler_trimmed||0)));
    if(episode.studio_progress){const s=episode.studio_progress;details.append(el("span","Estudio autónomo · contexto: "+s.context_turns+" · ramas: "+s.branches+" · rutas de audiencia: "+(s.routes.explore_audience||0)+" · retornos: "+(s.routes.return_to_agenda||0)+" · sonido omitido por JEV: "+s.sound_omissions));}
    if(episode.config.podcast_execution==="organic")details.append(el("span","Complicidad: "+(planProgress.spark_used||0)+" / "+(planProgress.spark_offers||0)+" oportunidades · JEV: "+(planProgress.spark_confirmed||0)+" · recuerdos retomados: "+(planProgress.spark_callbacks||0)));
  }
  if(progress){
    const percent=Math.round(100*progress.source_chars_delivered/Math.max(1,progress.source_chars_total));
    storyProgress.append(el("strong",percent+"% del relato procesado"),el("span",hostName(episode.config.narrator)+" narra · "+progress.fragments_delivered+" de "+progress.fragments_total+" fragmentos"));
    if(progress.fallback_fragments)storyProgress.append(el("span",progress.fallback_fragments+" fragmentos leídos sin cambios para conservar detalles","story-fallback"));
    if(episode.config.source_mode==="story_adapt")storyProgress.append(el("span",progress.adapted_fragments+" adaptados · "+progress.literal_fragments+" leídos"));
  }
  if(!planProgress&&!progress)details.append(el("p","Prepara un episodio para consultar sus métricas.","hint"));
  if(!episode){parent.append(el("p","Los apartados aparecerán al preparar un episodio.","empty"));$("progress-fill").style.width="0%";$("progress-label").textContent="0 / 0";return;}
  $("progress-label").textContent=Math.min(episode.beat_index,episode.beats.length)+" / "+episode.beats.length;
  $("progress-fill").style.width=(progress?100*progress.source_chars_delivered/Math.max(1,progress.source_chars_total):episode.beat_index/episode.beats.length*100)+"%";
  episode.beats.forEach((beat,i)=>{
    const item=el("div",undefined,"beat"+(i<episode.beat_index?" done":i===episode.beat_index?" active":""));
    item.append(el("span",i<episode.beat_index?"✓":String(i+1),"beat-index"),el("div",beat));parent.append(item);
  });
}
function renderStage(){
  const latest=episode?.turns.at(-1);
  const sceneSounding=track?.kind==="scene"&&track.episodeId===episode?.id&&scene.running;
  const sounding=(track?.kind==="turn"&&track.episodeId===episode?.id&&!player.paused&&!player.ended)||sceneSounding;
  const last=sounding?episode?.turns.find(t=>t.index===track.index)||latest:latest;
  $("episode-title").textContent=episode?.config.title||"Gizmito & Perlita";
  const badge=$("mode-badge");
  badge.className="stage-label"+(playing?" live":"");
  badge.replaceChildren(el("span",undefined,"record-dot"),document.createTextNode(episode?.config.mode==="live"?(playing?"IA EN CABINA":"IA · ENSAYO"):"DEMO LOCAL"));
  $("episode-time").textContent=duration(episode?.metrics.timeline_duration_seconds??episode?.metrics.audio_duration_seconds)+" de audio";
  $("scene-mode").textContent=episode?.plan?(episode.config.podcast_execution==="organic"?"Estudio libre · ":episode.config.podcast_execution==="autonomous"?"Podcast autónomo · ":"Podcast dialogado · ")+(episode.plan.approved?"pauta aprobada":"borrador"):episode?.story_progress?hostName(episode.config.narrator)+" · "+sourceNames[episode.config.source_mode]:episode?.config.dynamic_enabled?genreNames[episode.config.genre]+" · dinámica":"Conversación clásica";
  $("metric-scenes").textContent=episode?.metrics.interaction_turns||0;
  const active=sceneSounding?scene.active:[];
  const voiced=active.filter(e=>e.channel);
  const floor=voiced.find(e=>e.channel==="listener"&&e.kind!=="backchannel")||voiced.find(e=>e.channel==="main")||voiced[0];
  const side=active.find(e=>e.channel==="listener"||e.kind==="gesture"||e.kind==="pause");
  const cueEnd=last?.timeline?.find(e=>e.channel==="listener"&&e.kind!=="backchannel")?.end_ms;
  const resumed=active.some(e=>e.kind==="resume")||(sceneSounding&&cueEnd!=null&&scene.position*1000>=cueEnd&&!voiced.some(e=>e.channel==="listener"));
  const state=side?.kind==="backchannel"?"Escucha activa · ambas voces":side?.kind==="cut_in"?"Interrupción natural · cambio de voz":side?interactionNames[last?.interaction?.kind]:resumed?"Narración retomada":sceneSounding?"Narración":last?.interaction?interactionNames[last.interaction.kind]:"Sin escena";
  const productionCue=sceneSounding?(last?.sound_cues||[]).find(c=>["opening","closing"].includes(c.production)&&scene.position*1000>=c.start_ms&&scene.position*1000<c.start_ms+c.duration_ms):null;
  $("scene-now").textContent=productionCue&&!floor?(productionCue.production==="opening"?"Bienvenida · público simulado":"Despedida · público simulado"):state||"En espera";
  const activeSounds=sceneSounding?scene.cueTelemetry.filter(t=>scene.cueState(t)==="signal").map(t=>t.cue):[];
  audioMonitor.update(scene,episode?.id,latest,stationActive());
  const missing=sceneSounding?(scene.turn?.sound_cues||[]).filter(c=>!scene.effectBuffers[c.asset_id]):[];
  const soundLive=$("sound-live");
  soundLive.textContent=activeSounds.length?"SEÑAL MEDIDA · "+activeSounds.map(c=>soundNames[c.category]||c.category).join(" + "):missing.length?"No se pudo cargar "+missing.map(c=>soundNames[c.category]||c.category).join(", "):last?.sound_cues?.length?"Preparado · "+last.sound_cues.map(c=>soundNames[c.category]||c.category).join(" + "):episode?.config.sound_enabled?"Sin efecto en este turno":"Dirección sonora desactivada";
  soundLive.classList.toggle("sound-active",!!activeSounds.length);
  $("metric-sounds").textContent=episode?.metrics.sound_ready??0;
  for(const name of ["gizmito","perlita"]){
    const isSpeaker=last?.speaker===name;
    const audible=sceneSounding?voiced.some(e=>e.character===name):isSpeaker&&sounding;
    $("host-"+name).classList.toggle("speaking",!!audible||(!sounding&&!!isSpeaker&&episode?.status!=="finished"));
    $("host-"+name).classList.toggle("audio-playing",!!audible);
    const reaction=active.find(e=>e.character===name);
    const emotion=reaction?.emotion||(last?(isSpeaker?last.dialogue.performance.emotion:last.dialogue.listener.emotion):null);
    $("emotion-"+name).textContent=emotion?((audible?"Hablando · ":isSpeaker&&!sounding?"Último turno · ":"Reacción · ")+(emotions[emotion]||emotion)):"En espera";
  }
  const line=$("current-line");line.replaceChildren();
  if(productionCue&&!floor&&productionCue.production==="opening"){
    line.append(el("span","Apertura del programa"),el("p","Aplausos de bienvenida · público simulado"));
  }else if(last){
    const reacting=side&&side.channel==="listener"&&side.kind!=="backchannel";
    const text=reacting?last.interaction.text:sceneSounding&&last.interaction?(resumed?textSlice(last.dialogue.text,last.interaction.after_char).trim():last.dialogue.text):last.dialogue.text;
    line.append(el("span",reacting?hostName(last.interaction.character)+" · "+interactionNames[last.interaction.kind]:hostName(last.speaker)+" · "+actions[last.action]),el("p",text));
    if(side?.kind==="backchannel")line.append(el("span",hostName(side.character)+" · "+last.interaction.text,"hint"));
  }
  else line.append(el("span",episode?"Pauta preparada":"La cabina está lista."),el("p",episode?"Inicia el modo automático o avanza turno a turno.":"Prepara el episodio para escuchar o leer la conversación."));
}
const intentNames={introduce:"Presentar",advance:"Avanzar",question:"Preguntar",challenge:"Cuestionar",interpret:"Interpretar",reassure:"Tranquilizar",humor:"Bromear",conclude:"Cerrar",answer:"Responder",clarify:"Aclarar",concede:"Conceder",reconcile:"Reconciliar",recall:"Recordar",transition:"Transición",acknowledge:"Reconocer"};
const scriptDeliveryNames={approved:"Guion",autonomous:"Autónomo",fallback:"Respaldo"};
function renderTranscript(scroll=false){
  const parent=$("transcript"),old=parent.scrollTop;parent.replaceChildren();
  if(!episode?.turns.length){parent.append(el("p","Aún no hay intervenciones.","empty"));return;}
  for(const turn of episode.turns){
    const button=el("button",undefined,"turn"+(turn.index===selected?" selected":""));button.type="button";button.dataset.index=turn.index;button.dataset.speaker=turn.speaker;
    const content=el("div",undefined,"turn-content"),heading=el("div",undefined,"turn-head");
    heading.append(el("strong",hostName(turn.speaker)),el("span",actions[turn.action]||turn.action,"badge"),el("span","#"+turn.index,"badge"));
    if(turn.audio)heading.append(el("span","Audio","badge answered"));
    if(turn.script)heading.append(el("span",(scriptDeliveryNames[turn.script.delivery]||"Guion")+" "+turn.script.segment_index+"."+turn.script.line_index,"badge"+(turn.script.delivery==="autonomous"?" answered":"")));
    if(turn.decision.intent)heading.append(el("span",intentNames[turn.decision.intent]||turn.decision.intent,"badge"));
    if(turn.story)heading.append(el("span","Relato "+turn.story.fragment_index+"/"+turn.story.fragment_total+" · "+deliveryNames[turn.story.delivery],"badge"));
    if(turn.interaction)heading.append(el("span",interactionNames[turn.interaction.kind],"badge"));
    if(turn.audience_recall?.returning)heading.append(el("span",turn.audience_recall.known_by_speaker?"Recuerdo propio":"Recuerdo compartido","badge answered"));
    content.append(heading);
    if(turn.interaction){
      const i=turn.interaction;
      content.append(el("p",textSlice(turn.dialogue.text,0,i.after_char)));
      content.append(el("div",hostName(i.character)+" · "+interactionNames[i.kind]+(i.text?" — "+i.text:"")+(i.status==="degraded"?" (audio no ejecutado)":""),"turn-reaction"));
      if(textSlice(turn.dialogue.text,i.after_char).trim())content.append(el("p",textSlice(turn.dialogue.text,i.after_char).trim()));
    }else content.append(el("p",turn.dialogue.text));
    const c=episode.comments.find(x=>x.id===turn.comment_id);
    if(c)content.append(el("p",c.name+" · "+c.text,"comment-ref"));
    const avatar=el("span",undefined,"bubble-avatar"+(turn.speaker==="perlita"?" perla":""));
    avatar.append(portraitImg(turn.speaker));
    button.append(avatar,content);
    parent.append(button);
  }
  parent.scrollTop=scroll?parent.scrollHeight:old;
}
function signal(label,value){const d=el("div",undefined,"signal");d.append(el("span",label),el("strong",String(value)));return d;}
const editorialLabels={excellent:"Intervención lograda",mechanical:"Suena mecánico",out_of_character:"Fuera de personalidad",repetitive:"Repite sin aportar",good_humor:"Humor oportuno",poor_interrupt:"Interrupción poco natural",good_contrast:"Buen desacuerdo",clear_answer:"Buena respuesta"};
let editorialSaving=false;
function renderEditorialFeedback(turn){
  const root=$("editorial-turn-feedback");root.replaceChildren();
  root.hidden=!turn||!!turn.comment_id||!["narrate","banter"].includes(turn.action);
  if(root.hidden)return;
  root.append(el("strong","Retroalimentación editorial"),el("p","Se aprovecha en futuros episodios terminados del mismo género cuando la memoria está activada.","hint"));
  const select=el("select");select.setAttribute("aria-label","Valorar intervención");
  const first=el("option","Sin valoración");first.value="";select.append(first);
  for(const [key,label] of Object.entries(editorialLabels)){const o=el("option",label);o.value=key;select.append(o);}
  select.value=turn.editorial_feedback||"";
  select.disabled=editorialSaving||!!(episode.config.track_playback&&episode.config.audio_enabled&&!turn.airing_completed_at);
  if(select.disabled&&!editorialSaving)root.append(el("p","Disponible después de emitir este turno.","hint"));
  select.addEventListener("change",async()=>{
    const id=episode.id,index=turn.index;editorialSaving=true;select.disabled=true;
    try{
      const result=await api("/episodes/"+id+"/turns/"+index+"/editorial-feedback","POST",{rating:select.value||null});
      if(episode?.id===id){const target=episode.turns.find(t=>t.index===index);if(target)target.editorial_feedback=result.rating;}
      toast("Valoración guardada");
    }catch(error){showError(error);}finally{editorialSaving=false;renderInspector();}
  });
  root.append(select);
}
function renderRelationship(){
  const root=$("relationship-state"),state=episode?.relationship_state;
  root.hidden=!state;root.replaceChildren();if(!state)return;
  root.append(el("h3","Dinámica entre hermanos"),el("p","Estado de actuación ficticia · "+state.observed_turns+" intervenciones del programa "+(state.basis==="confirmed"?"confirmadas":"publicadas"),"hint"));
  const grid=el("div",undefined,"relationship-grid");
  for(const [key,label] of [["complicity","Complicidad"],["trust","Confianza"],["rivalry","Rivalidad"],["tension","Tensión"]]){
    const row=el("div",undefined,"relationship-meter"),head=el("div",undefined,"slider-label"),meter=el("progress");
    const value=Math.round((state[key]||0)*100);head.append(el("span",label),el("strong",value+" %"));meter.max=100;meter.value=value;meter.setAttribute("aria-label",label);row.append(head,meter);grid.append(row);
  }
  root.append(grid);
  const listening=episode?.listening_state;
  if(listening){
    root.append(el("h3","Evolución emocional"),el("p","Dirección de actuación · "+(listening.basis==="confirmed"?"escenas con reproducción confirmada":"intervenciones publicadas")+"; no emociones reales.","hint"));
    const listeningGrid=el("div",undefined,"evaluation-grid");
    for(const [who,affect] of Object.entries(listening.hosts||{})){
      const host=el("div",undefined,"evaluation-host");host.append(el("strong",hostName(who)));
      for(const [key,label] of [["warmth","Calidez"],["curiosity","Curiosidad"],["fear","Inquietud"],["friction","Impaciencia"]]){
        const row=el("div",undefined,"relationship-meter"),head=el("div",undefined,"slider-label"),meter=el("progress");
        const n=Math.round((affect[key]||0)*100);head.append(el("span",label),el("strong",n+" %"));meter.max=100;meter.value=n;meter.setAttribute("aria-label",hostName(who)+" · "+label);row.append(head,meter);host.append(row);
      }
      listeningGrid.append(host);
    }
    root.append(listeningGrid);
  }
}
function renderNarrative(){
  const root=$("narrative-progress"),state=episode?.narrative_progress;
  root.hidden=!state;root.replaceChildren();if(!state)return;
  const heading=el("div",undefined,"section-head");heading.append(el("h3","Continuidad narrativa"),el("span",state.delivered+" / "+state.planned+" intervenciones","badge"));
  root.append(heading,el("p",state.basis==="confirmed"?"Progreso por reproducción confirmada; los audios precargados no cuentan como emitidos.":"Progreso por intervenciones publicadas; no constituye una auditoría semántica.","hint"));
  const list=el("div",undefined,"narrative-blocks");
  for(const block of state.blocks){
    const row=el("div",undefined,"narrative-item "+block.status),head=el("div",undefined,"narrative-item-head"),bar=el("progress");
    head.append(el("strong",block.title),el("span",block.delivered+"/"+block.planned,"hint"));row.append(head);
    bar.max=block.planned;bar.value=block.delivered;bar.setAttribute("aria-label",block.title);row.append(bar);
    if(block.status==="active")row.append(el("p",block.objective,"hint"));
    if(block.published>block.delivered)row.append(el("p",(block.published-block.delivered)+" publicadas pendientes de confirmar","hint"));
    list.append(row);
  }
  root.append(list);
}
function renderInspector(){
  const turn=currentTurn(),select=$("turn-select");select.replaceChildren();renderEditorialFeedback(turn);
  if(!episode?.turns.length) select.append(el("option","Sin intervenciones"));
  else for(const t of episode.turns){const o=el("option","#"+t.index+" · "+hostName(t.speaker)+" · "+actions[t.action]);o.value=t.index;select.append(o);}
  if(turn)select.value=String(turn.index);
  const parent=$("signal-cards");parent.replaceChildren();
  renderTimeline(turn);
  const source=$("story-source");source.replaceChildren();source.hidden=!turn?.story;
  if(turn?.story){
    const st=turn.story;
    source.append(el("strong","Fragmento original "+st.fragment_index+" / "+st.fragment_total),el("p",deliveryNames[st.delivery],"story-delivery"),el("p",st.source_text,"story-original"));
    if(st.delivery==="fallback_literal")source.append(el("p",st.fidelity_verdict==="unavailable"?"Revisión no disponible: se conserva el original.":"La adaptación no pasó la revisión; se conserva el original.","hint"));
  }
  if(!turn){parent.append(el("p","Selecciona un turno para ver sus señales.","empty"));$("json").textContent="Selecciona una intervención.";$("turn-label").textContent="—";return;}
  const d=turn.dialogue,recall=turn.audience_recall;
  parent.append(signal("Emoción",emotions[d.performance.emotion]||d.performance.emotion),signal("Tono",tones[d.voice.tone]||d.voice.tone),signal("Gesto",d.performance.gesture),
    signal("Intensidad",Math.round(d.performance.intensity*100)+" %"),signal("Oyente",emotions[d.listener.emotion]||d.listener.emotion),
    signal("Ritmo",d.voice.pace.toFixed(2)+"×"),signal("Perfil",turn.character_profile_version?"v"+turn.character_profile_version:"—"),
    signal("Decisión",turn.decision.provider.toUpperCase()),signal("Memoria",recall?(recall.known_by_speaker?"Propia · "+recall.speaker_replies+" respuestas":recall.returning?"Compartida":"Primera interacción"):"—"),
    signal("Audio",turn.audio?duration(turn.audio.duration_seconds):"No generado"));
  if(episode.config.sound_enabled){
    const sr=turn.sound_report;
    if(sr?.source&&sr.source!=="off")parent.append(signal("Director sonoro",soundSources[sr.source]||sr.source));
    parent.append(signal("Efectos",turn.sound_cues?.length?turn.sound_cues.map(c=>soundNames[c.category]||c.category).join(" + "):"Silencio"));
    if(turn.sound_policy_version==="scene_v2"&&sr)parent.append(signal("Mezcla natural",(sr.overlay_count||0)+" capas · "+(sr.carried_count||0)+" continuadas"),signal("Pausa dramática añadida",(sr.inserted_silence_ms||0)+" ms"));
  }
  if(turn.audio_render==="dialogue")parent.append(signal("Síntesis","Toma conjunta"+(turn.dialogue_join_next?" · transición incorporada":"")),signal("Ajustes acústicos","Interpretación del modelo conjunto; parámetros individuales no aplicados por la API."));
  if(turn.audio_render==="dialogue_fallback")parent.append(signal("Síntesis","Respaldo individual · toma conjunta no disponible"));
  if(turn.timeline?.some(e=>e.kind==="backchannel"))parent.append(signal("Escucha","Reacción suave superpuesta"));
  if(turn.timeline?.some(e=>e.kind==="cut_in"))parent.append(signal("Interrupción","Entrada anticipada · cede y retoma la palabra"));
  if(turn.script?.floor_reassigned)parent.append(signal("Turno libre",turn.script.floor_role==="return"?"Devolución al otro presentador":"Conservó la palabra para aportar otra idea"));
  if(turn.script?.fallback_line_index)parent.append(signal("Respaldo", "Intercambio aprobado "+turn.script.segment_index+"."+turn.script.fallback_line_index+" de la voz que recupera la palabra"));
  if(turn.script?.spark){
    const moves={tease:"Picardía",imagine:"Imaginación",literal:"Doble sentido",detail:"Detalle curioso",reconsider:"Cambio de postura",contagion:"Contagio emocional",callback:"Recuerdo del episodio",anticipate:"Entrada anticipada"};
    parent.append(signal("Complicidad",(moves[turn.script.spark]||turn.script.spark)+(turn.script.spark_used?(turn.script.spark_review==="used"?" · uso reconocido por JEV":" · uso declarado"):" · oportunidad opcional")+(turn.script.spark_ref?" · ref. "+turn.script.spark_ref:"")));
  }
  if(turn.dialogue?.filler_trimmed)parent.append(signal("Fluidez",turn.dialogue.filler_trimmed+" inicio(s) redundante(s) eliminado(s) antes de revisión"));
  if(turn.oral_delivery){const o=turn.oral_delivery,labels={quick:"Réplica",handoff:"Cesión de palabra",develop:"Desarrollo",reflection:"Reflexión",suspense:"Suspenso",closing:"Cierre"};parent.append(signal("Ritmo oral",(labels[o.kind]||o.kind)+" · "+(turn.dialogue_join_next?"pausa de la toma":o.pause_ms+" ms")),signal("Motivo de pausa",o.reason));}
  if(turn.voice_plan?.delivery_tag)parent.append(signal("Actuación vocal",turn.voice_plan.delivery_tag+" · "+turn.voice_plan.model_id));
  if(turn.script)parent.append(signal("Punto editorial",turn.script.segment_index+"."+turn.script.line_index+" · v"+turn.script.revision),signal("Entrega",scriptDeliveryNames[turn.script.delivery]||"Guion"));
  if(turn.decision.intent)parent.append(signal("Intención propia",(intentNames[turn.decision.intent]||turn.decision.intent)+(turn.decision.intent_confidence==null?"":" · "+Math.round(turn.decision.intent_confidence*100)+"%")));
  if(turn.decision.direction?.moment)parent.append(signal("Subdirector",turn.decision.direction.reason));
  if(turn.memory_references?.length)parent.append(signal("Memoria disponible",turn.memory_references.map(r=>r.title+" · turno "+r.first_turn).join(" / ")));
  if(turn.behavior_report?.profile_version){
    const b=turn.behavior_report,fit={fit:"Contraste observado",neutralized:"Respuesta genérica o rasgo atenuado",not_applicable:"Sin ocasión evaluable",not_run:"Sin evaluación de personalidad"};
    const source={approved:"Guion fijo: palabras aprobadas",autonomous:"Improvisación revisada",fallback:"Guion de respaldo: palabras aprobadas",novita:"Generación en vivo",demo:"Ensayo sin IA",script:"Guion"};
    parent.append(signal("Personalidad · ficha", "v"+b.profile_version),signal("Origen de las palabras",source[b.word_source]||b.word_source),signal("Contraste según JEV",fit[b.character_fit]||"Sin evaluación"),signal("Velocidad efectiva",Number(b.voice_speed??1).toFixed(2)+"×"));
    if(b.requirements?.length)parent.append(signal("Rasgos con oportunidad",b.requirements.map(r=>r.trait+" "+r.value+"%").join(" · ")));
    if(b.listener_opportunity?.strong)parent.append(signal("Réplica del oyente",b.spoken_listener?"Intervención prevista":"Oportunidad sin réplica audible"));
  }
  if(turn.script?.agenda_kind)parent.append(signal("Agenda de este momento",turn.script.agenda_kind==="exchange"?"Escucha / reacción":"Punto a transmitir"),signal("Ideas disponibles",turn.script.agenda||"—"));
  if(turn.script?.adaptation_note)parent.append(signal("Revisión de adaptación",turn.script.adaptation_note));
  if(turn.interaction)parent.append(signal("Interacción",interactionNames[turn.interaction.kind]),signal("Estado de escena",turn.interaction.status==="ready"?"Preparada":turn.interaction.status==="degraded"?"Voz alternativa":"Planificada"));
  $("turn-label").textContent="#"+turn.index+" · v"+turn.schema_version;
  if(!showAlignment){$("json-label").textContent="CONTRATO JSON";$("json").textContent=JSON.stringify(turn,null,2);}
}
function renderTimeline(turn){
  const parent=$("timeline");parent.replaceChildren();
  parent.hidden=!(turn&&(turn.interaction||episode?.config.sound_enabled||turn.sound_cues?.length));
  if(parent.hidden)return;
  const head=el("div",undefined,"timeline-heading");
  head.append(el("strong","Línea temporal · "+(turn.interaction?interactionNames[turn.interaction.kind]:"Dirección sonora")),el("span",turn.timeline_duration_ms?((turn.timeline_duration_ms+(turn.sound_tail_ms||0))/1000).toFixed(1)+" s":"Pendiente de audio"));
  parent.append(head);
  if(turn.timeline_duration_ms){
    for(const who of ["gizmito","perlita"]){
      const row=el("div",undefined,"timeline-row"),lane=el("div",undefined,"timeline-track");
      row.append(el("span",hostName(who)),lane);
      for(const e of turn.timeline.filter(x=>x.character===who)){
        const block=el("span",undefined,"timeline-segment "+who+" "+e.kind);
        block.style.left=100*e.start_ms/(turn.timeline_duration_ms+(turn.sound_tail_ms||0))+"%";
        block.style.width=100*(e.end_ms-e.start_ms)/(turn.timeline_duration_ms+(turn.sound_tail_ms||0))+"%";
        block.title=e.kind+" · "+(e.start_ms/1000).toFixed(2)+"–"+(e.end_ms/1000).toFixed(2)+" s";
        lane.append(block);
      }
      parent.append(row);
    }
    for(const bed of [false,true]){
      const cues=(turn.sound_cues||[]).filter(c=>!!c.bed===bed);if(!cues.length)continue;
      const row=el("div",undefined,"timeline-row"),lane=el("div",undefined,"timeline-track");
      row.append(el("span",bed?"Ambiente":"Efectos"),lane);
      for(const c of cues){const block=el("span",undefined,"timeline-segment sound-segment");block.style.left=100*c.start_ms/(turn.timeline_duration_ms+(turn.sound_tail_ms||0))+"%";block.style.width=100*c.duration_ms/(turn.timeline_duration_ms+(turn.sound_tail_ms||0))+"%";block.title=(soundNames[c.category]||c.category)+" · "+(c.start_ms/1000).toFixed(2)+" s"+(c.continuation?" · continuidad":"")+(c.mix_mode==="overlay"?" · bajo la voz":c.mix_mode==="beat"?" · acento breve":"");lane.append(block);}
      parent.append(row);
    }
  }else parent.append(el("p","La escena se sincroniza al generar sus voces.","hint"));
  if(turn.interaction?.error)parent.append(el("p",turn.interaction.error,"scene-warning"));
  const report=turn.sound_report;
  if(report&&report.source!=="off")parent.append(el("p",(soundSources[report.source]||report.source)+" · "+report.reason,"hint"));
  for(const warning of [...(report?.warnings||[]),...(report?.policy_notes||[])])parent.append(el("p",warning,"scene-warning"));
  for(const c of (turn.sound_cues||[])){
    const detail=el("div",undefined,"sound-detail"),info=el("div");
    info.append(el("strong",(soundNames[c.category]||c.category)+" · "+c.asset_id),el("p",c.anchor_text?"«"+c.anchor_text+"» · "+({before:"antes",during:"durante",after:"después"}[c.placement]||""):c.continuation?"Continuación del ambiente":"Ancla anterior","hint"),el("p",turn.audio?(c.start_ms/1000).toFixed(2)+" s · "+(c.duration_ms/1000).toFixed(2)+" s"+(c.hold_ms?" · pausa sonora "+(c.hold_ms/1000).toFixed(2)+" s":""):"Pendiente de voz","hint"));
    if(c.reason)info.append(el("p",c.reason,"hint"));
    detail.append(info);
    if(turn.audio){
      const select=el("select");select.setAttribute("aria-label","Evaluar "+(soundNames[c.category]||c.category));
      for(const [value,label] of Object.entries({"":"Evaluar efecto",correct:"Correcto",too_quiet:"Muy bajo",too_loud:"Muy fuerte",wrong_effect:"Efecto incorrecto",wrong_timing:"Momento incorrecto"})){const op=el("option",label);op.value=value;select.append(op);}
      select.value=turn.sound_feedback?.[c.asset_id]||"";
      select.addEventListener("change",async()=>{if(!select.value)return;try{const result=await api("/episodes/"+episode.id+"/turns/"+turn.index+"/sound-feedback","POST",{asset_id:c.asset_id,rating:select.value});turn.sound_feedback={...(turn.sound_feedback||{}),[c.asset_id]:result.rating};toast("Evaluación guardada; se usará como ejemplo futuro.");}catch(e){showError(e);}});
      detail.append(select);
    }
    parent.append(detail);
  }
  if(episode.config.sound_enabled){
    const missing=el("details",undefined,"sound-missing");missing.append(el("summary","Enseñar un efecto que faltó"));
    const form=el("div",undefined,"sound-detail"),category=el("select"),where=el("select"),anchor=el("input"),save=el("button","Guardar ejemplo","button outline");
    category.setAttribute("aria-label","Efecto que faltó");
    for(const [k,v] of Object.entries(soundNames)){const opt=el("option",v);opt.value=k;category.append(opt);}
    for(const [k,v] of Object.entries({after:"Después de la frase",during:"Durante la frase",before:"Antes de la frase"})){const opt=el("option",v);opt.value=k;where.append(opt);}
    const previous=turn.sound_missing_feedback;
    category.value=previous?.category||"footsteps";where.value=previous?.placement||"after";
    anchor.maxLength=240;anchor.placeholder="Copia una frase literal de la intervención";anchor.value=previous?.anchor||"";anchor.setAttribute("aria-label","Frase exacta");
    save.type="button";save.addEventListener("click",async()=>{try{if(!anchor.value.trim())throw new Error("Copia la frase exacta donde debería sonar.");
      const record=await api("/episodes/"+episode.id+"/turns/"+turn.index+"/sound-missing","POST",{category:category.value,anchor:anchor.value.trim(),placement:where.value,intensity:"normal",reason:"Ejemplo del operador"});
      turn.sound_missing_feedback=record;toast("Ejemplo guardado para futuras decisiones.");
    }catch(e){showError(e);}});
    form.append(category,where,anchor,save);missing.append(form,el("p","La evaluación mejora futuras decisiones del mismo género; no modifica el audio ya emitido.","hint"));parent.append(missing);
  }
}
const commentStatuses={pending:"En cola",answered:"Atendido",rejected:"Rechazado",skipped:"Omitido",review:"Por revisar",classifying:"Clasificando"};
const commentCategories={question:"Pregunta",opinion:"Opinión",greeting:"Saludo",suggestion:"Sugerencia",critique:"Crítica",other:"Otro",hate:"Odio / abuso",spam:"Spam",unsafe:"Inseguro",unknown:"Sin clasificar"};
function renderComment(c,parent,moderated=false){
  const row=el("article",undefined,"comment");row.dataset.public=String(c.status==="answered"||c.status==="pending"&&c.moderation==="approved");const head=el("div",undefined,"comment-head");
  head.append(el("strong",c.name),el("span",commentStatuses[c.status]||c.status,"badge "+c.status));row.append(head);
  row.append(el("p",c.text));
  if(c.moderation&&c.moderation!=="legacy")row.append(el("small",(commentCategories[c.category]||c.category)+" · "+(c.moderation_provider==="jev"?"JEV":c.moderation_provider==="demo"?"Ensayo local":c.moderation_provider==="operator"?"Productor":"Política")+" · "+(c.moderation_reason||"")+(c.moderation_confidence!=null?" · "+Math.round(c.moderation_confidence*100)+"%":"") ,"hint"));
  const replies=(episode?.turns||[]).filter(t=>t.comment_id===c.id&&["answer_comment","comment_followup"].includes(t.action));
  if(replies.length){
    const lead=replies[0],names=[...new Set(replies.map(t=>hostName(t.speaker)))].join(" y ");
    row.append(el("small","Respondió: "+names+" · "+replies.length+" de "+(lead.decision?.studio_chat_depth||2)+" intervención(es)"+(lead.decision?.chat_speaker?" · "+(lead.decision.provider==="jev"?"Selección JEV":lead.decision.provider==="demo"?"Ensayo local":"Selección de respaldo"):""),"hint"));
  }
  const priority=episode?.audience_queue?.top?.find(x=>x.id===c.id);
  if(priority)row.append(el("small","Pertinencia "+Math.round(priority.relevance*100)+"% · similares "+priority.similar_questions,"hint"));
  if(moderated&&c.status==="review"&&episode.status!=="finished"&&!["hate","spam","unsafe"].includes(c.category)){
    const actionsBox=el("div",undefined,"actions");
    for(const [approve,label] of [[true,"Aprobar"],[false,"Rechazar"]]){
      const button=el("button",label,"button outline small-button");button.type="button";button.addEventListener("click",()=>reviewComment(c.id,approve));actionsBox.append(button);
    }row.append(actionsBox);
  }
  parent.append(row);
}
let producerLoadedId=null,producerBusy=false;
function renderShow(){
  const show=episode?.show;
  $("show-controls").hidden=!show?.continuous;
  $("moderation-controls").hidden=!episode?.config.automatic_moderation;
  if(!show?.continuous)return;
  const phases={topic:"Tema en curso",audience:"Ronda de comentarios",waiting:"Cabina abierta · esperando comentarios o tema",break:"Descanso programado · emisión abierta",closing:"Cerrando emisión · preparando despedida",finished:"Emisión finalizada"};
  $("show-phase").textContent=show.phase==="waiting"?audienceWaitLabel(show):phases[show.phase]||show.phase;
  $("show-summary").textContent="Tema "+(show.topic_index+1)+" · "+show.topic_title+" · "+show.queued.length+" en cola · ventana "+show.audience_break_seconds+" s";
  $("next-topics").replaceChildren();
  for(const [index,t] of show.queued.entries()){
    const row=el("div",undefined,"producer-queue-row"),title=el("span","✓ "+t.title+" · preparado"+(t.promotions?" · "+t.promotions+" comercial(es)":"")+(t.priority?" · prioridad "+t.priority:""));
    const controls=el("div",undefined,"producer-queue-buttons");
    for(const [offset,label] of [[-1,"Subir"],[1,"Bajar"]]){
      const button=el("button",label,"button outline small-button");button.type="button";button.disabled=producerBusy||topicPreparing||show.finish_requested||index+offset<0||index+offset>=show.queued.length;
      button.addEventListener("click",()=>moveTopic(t.id,offset));controls.append(button);
    }
    const remove=el("button","Quitar","button outline small-button");remove.type="button";remove.disabled=producerBusy||show.finish_requested;remove.addEventListener("click",()=>dropTopic(t.id,t.title));
    controls.append(remove);row.append(title,controls);$("next-topics").append(row);
  }
  if(producerLoadedId!==episode.id){
    producerLoadedId=episode.id;$("program-drafts").replaceChildren();
    const p=show.producer_policy||{};$("producer-order").value=p.topic_order||"ordered";$("producer-round-limit").value=p.round_limit??6;
    $("producer-round-max").value=p.max_round_seconds??"";$("producer-break").value=p.break_seconds??0;
    $("producer-auto-close").checked=!!(p.close_when_empty??true);$("producer-close-grace").value=p.close_grace_seconds??15;
    $("producer-program-status").textContent="";
  }
  const dlabels={queued:"Temas preparados",policy:"Directrices guardadas",removed:"Tema retirado",reordered:"Orden actualizado",break:"Descanso",switch:"Siguiente tema",auto_close:"Cierre autónomo"};
  $("producer-decisions").replaceChildren(...(show.producer_decisions||[]).slice().reverse().map(d=>el("p",dlabels[d.kind]+(d.title?" · "+d.title:"")+(d.reason?" · "+d.reason:"")+(d.seconds?" · "+d.seconds+" s":""),"hint")));
  $("producer-policy-save").disabled=producerBusy||show.finish_requested||episode.status==="finished";
  $("producer-add-topic").disabled=producerBusy||show.finish_requested||show.topic_index+show.queued.length+$("program-drafts").children.length>=7;
  $("producer-prepare-program").disabled=producerBusy||show.finish_requested||!$("program-drafts").children.length;

  $("finish-show").disabled=show.finish_requested||episode.status==="finished";
  $("queue-next-topic").disabled=show.finish_requested||episode.status==="finished"||topicPreparing;
}
function renderComments(){
  const parent=$("comments");parent.replaceChildren();
  const comments=episode?.comments||[],auto=episode?.config.automatic_moderation;
  const counts=Object.fromEntries(Object.keys(commentStatuses).map(k=>[k,comments.filter(c=>c.status===k).length]));
  $("chat-count").textContent=counts.pending+" en cola";
  $("moderation-counts").textContent=counts.classifying+" clasificando · "+counts.review+" por revisar · "+counts.rejected+" rechazados";
  for(const [status,id] of [["review","review-comments"],["classifying","classifying-comments"],["rejected","rejected-comments"]]){
    const panel=$(id);panel.replaceChildren();
    const rows=auto?comments.filter(c=>c.status===status):[];
    if(!rows.length)panel.append(el("p","Sin comentarios","empty"));
    for(const c of rows.slice().reverse())renderComment(c,panel,true);
  }
  const visible=auto?comments.filter(c=>["pending","answered"].includes(c.status)):comments;
  if(!visible.length)parent.append(el("p","Los comentarios aprobados llegarán aquí.","empty"));
  for(const c of visible.slice().reverse())renderComment(c,parent);
  renderShow();
}
let showPolling=false,topicPreparing=false;
async function pollShow(){
  if(showPolling||!episode||(!episode.config.automatic_moderation&&!episode.config.continuous_show)||episode.status==="finished")return;
  const id=episode.id;showPolling=true;
  try{
    const data=await api("/episodes/"+id+"/show");
    if(episode?.id!==id||data.turn_count<episode.turns.length)return;
    const changed=JSON.stringify(episode.comments)!==JSON.stringify(data.comments)||JSON.stringify(episode.show)!==JSON.stringify(data.show);
    if(!changed)return;
    const recent=new Set(data.comments.map(c=>c.id));
    episode.comments=[...data.comments,...episode.comments.filter(c=>!recent.has(c.id))];
    episode.audience_queue=data.audience_queue;
    if(data.show.topic_index===episode.show?.topic_index)episode.show=data.show;
    renderComments();refreshControls();
  }catch{}finally{showPolling=false;}
}
async function reviewComment(id,approve){
  if(!episode)return;const episodeId=episode.id;
  try{const c=await api("/episodes/"+episodeId+"/comments/"+id+"/review","POST",{approve});if(episode?.id!==episodeId)return;
    episode.comments=episode.comments.map(x=>x.id===id?c:x);renderComments();toast(approve?"Comentario aprobado":"Comentario rechazado");}
  catch(error){showError(error);}
}
function render(scroll=false){
  const m=episode?.metrics;
  $("metric-turns").textContent=m?.turns||0;$("metric-answered").textContent=m?.answered||0;$("metric-recall").textContent=m?.returning_viewer_turns||0;$("metric-audio").textContent=m?.audio_turns||0;
  if($("publish-duration"))$("publish-duration").textContent=duration(episode?.metrics.timeline_duration_seconds??episode?.metrics.audio_duration_seconds);
  $("metric-novita").textContent=(m?.novita_input_tokens||0)+(m?.novita_output_tokens||0);$("metric-jev").textContent=(m?.jev_input_tokens||0)+(m?.jev_output_tokens||0);
  $("setup-caption").textContent=episode?episode.config.title:"Define qué se conversará hoy";
  renderGuide();renderPlan();renderStage();renderRelationship();renderNarrative();renderTranscript(scroll);renderInspector();renderComments();refreshControls();
}
function mergeSnapshot(next,scroll=true){
  const newEpisodeId=episode?.id!==next.id,approvedNow=!!episode?.plan&&!episode.plan.approved&&next.plan?.approved;
  if(episode?.id===next.id){
    const ids=new Set(next.comments.map(c=>c.id));
    next.comments.push(...episode.comments.filter(c=>!ids.has(c.id)));
    if(prefetchJob?.id===next.id&&prefetchJob.index===next.turns.length+1&&episode.buffer?.status!=="idle"){
      // A background response can arrive while an unrelated PATCH is in flight.
      next.buffer=episode.buffer;
    }
  }else resetBufferClient();
  if(prefetchJob&&prefetchJob.index<=next.turns.length)prefetchJob=null;
  episode=next;
  if(newEpisodeId||approvedNow){workspace.open(initialWorkspace(next),{user:true});if(operationProgress.current?.success){$("operation-progress").hidden=true;toast(next.plan&&!next.plan.approved?"Pauta por revisar":"Episodio preparado");}}
  if(followLatest){selected=episode.turns.at(-1)?.index??null;showAlignment=false;}
  render(scroll);
}
function applyAudioMetadata(turn,meta){
  const existing=episode.turns.find(t=>t.index===turn.index);
  if(existing&&!existing.audio){existing.audio=meta;episode.metrics.audio_turns=(episode.metrics.audio_turns||0)+1;
    episode.metrics.audio_duration_seconds=Math.round(((episode.metrics.audio_duration_seconds||0)+meta.duration_seconds)*100)/100;}
  render(false);
}
async function ensureAudio(turn){
  const needsScene=requiresScene(turn);
  if(turn.audio&&(!needsScene||turn.timeline?.length))return turn;
  const id=episode.id;
  if(!turn.audio){
    const meta=await api("/episodes/"+id+"/turns/"+turn.index+"/audio","POST");
    if(episode?.id!==id)throw new Error("El episodio cambió mientras se preparaba el audio.");
    applyAudioMetadata(turn,meta);
  }
  if(needsScene){
    const updated=await api("/episodes/"+id+"/turns/"+turn.index+"/scene");
    if(episode?.id!==id)throw new Error("El episodio cambió mientras se preparaba el audio.");
    const existing=episode.turns.find(t=>t.index===turn.index);
    Object.assign(existing,updated);
    episode.metrics.timeline_duration_seconds=episode.turns.reduce((sum,t)=>sum+(((t.timeline_duration_ms??((t.audio?.duration_seconds||0)*1000))+(t.sound_tail_ms||0))/1000),0);
    episode.metrics.reaction_audio_turns=episode.turns.filter(t=>t.interaction?.audio).length;
    render(false);return existing;
  }
  episode.metrics.timeline_duration_seconds=episode.turns.reduce((sum,t)=>sum+(((t.timeline_duration_ms??((t.audio?.duration_seconds||0)*1000))+(t.sound_tail_ms||0))/1000),0);
  return episode.turns.find(t=>t.index===turn.index);
}
function clearPreload(){
  clearTimeout(preloadTimer);preloadTimer=null;
  if(preload?.blobUrl)URL.revokeObjectURL(preload.blobUrl);
  preload=null;
}
async function preloadNextAudio(attempt=0){
  if(!playing||!episode?.config.audio_enabled||episode.status==="finished")return;
  const id=episode.id,index=episode.turns.length+1;

  try{
    const status=await api("/episodes/"+id+"/buffer");
    if(episode?.id===id)episode.buffer=status;
    if(preload?.episodeId===id&&preload.mediaId===status.media_id&&preload.mainBytes)return;
    if(!status.preload_audio_url||!status.media_id){
      if(attempt<24&&playing&&episode?.id===id)preloadTimer=setTimeout(()=>preloadNextAudio(attempt+1),350);
      return;
    }
    const bytes=async (url,optional=false)=>{if(!url)return null;const res=await fetch(url);if(!res.ok){if(optional)return null;throw new Error("preload");}return res.arrayBuffer();};
    await scene.unlock();
    for(const asset of status.sound_ids||[])void scene.effectBuffer(asset);
    const [mainBytes,reactionBytes]=await Promise.all([bytes(status.preload_audio_url),bytes(status.preload_reaction_url,true)]);
    if(!playing||episode?.id!==id||episode.turns.length+1!==index)return;
    const next={episodeId:id,index,mediaId:status.media_id,mainBytes,reactionBytes,blobUrl:URL.createObjectURL(new Blob([mainBytes],{type:"audio/mpeg"}))};
    await scene.unlock();
    [next.mainBuffer,next.reactionBuffer]=await Promise.all([scene.decodeBytes(mainBytes),reactionBytes?scene.decodeBytes(reactionBytes):Promise.resolve(null)]);
    if(!playing||episode?.id!==id||episode.turns.length+1!==index){URL.revokeObjectURL(next.blobUrl);return;}
    clearPreload();preload=next;
  }catch{
    if(attempt<8&&playing&&episode?.id===id)preloadTimer=setTimeout(()=>preloadNextAudio(attempt+1),400);
  }
}
function resetPlayer(){
  clearPreload();scene.reset();player.pause();player.removeAttribute("src");player.load();track=null;
  player.hidden=false;$("scene-controls").hidden=true;$("audio-label").textContent="Sin audio seleccionado";
}
async function waitHandoff(deadline,launchLead=0){
  const remaining=remainingHandoffMs(deadline,performance.now(),launchLead);
  if(remaining>0)await new Promise(resolve=>setTimeout(resolve,remaining));
}
async function playTurn(turn, shouldPlay=true, replay=false, requireAuto=false,deadline=null){
  scene.stopEffectPreview();
  turn=await ensureAudio(turn);
  const meta=turn.audio;
  // Even legacy single-voice turns use decoded audio for accurate waveform.
  // Keep persisted timelines untouched; only synthesize a local lane when absent.
  turn=singleVoiceScene(turn);
  const multichannel=Boolean(window.AudioContext||window.webkitAudioContext);
  if(!multichannel&&turn.sound_cues?.length)throw new Error("El navegador no admite mezcla de efectos multicanal.");
  const same=track?.episodeId===episode.id&&track.index===turn.index;
  const cached=preload&&preload.episodeId===episode.id&&turn.media_id&&preload.mediaId===turn.media_id?preload:null;
  if(multichannel){
    if(!same||replay||track?.kind!=="scene"||!scene.turn){
      player.pause();player.hidden=true;$("scene-controls").hidden=false;
      track={kind:"scene",episodeId:episode.id,index:turn.index,mediaId:turn.media_id,replay};
      $("audio-label").textContent=hostName(turn.speaker)+" · escena "+turn.index;
      const needsListener=turn.timeline.some(e=>e.channel==="listener");
      const prepared=cached?.mainBuffer&&(!needsListener||cached.reactionBuffer)?{main:cached.mainBuffer,...(cached.reactionBuffer?{listener:cached.reactionBuffer}:{})}:null;
      const loaded=await scene.load(turn,prepared);if(!loaded)return;
    }
    if(!shouldPlay||(requireAuto&&!playing))return;
    if(deadline!==null){await waitHandoff(deadline,45);if(requireAuto&&!playing)return;}
    try{await scene.play();}catch(error){stopAuto(false);showError("Escena preparada. Pulsa el control de escena para reproducirla.");}
    return;
  }
  if(!same||replay||track?.kind!=="turn"||player.ended){
    scene.reset();$("scene-controls").hidden=true;player.hidden=false;
    player.pause();track={kind:"turn",episodeId:episode.id,index:turn.index,mediaId:turn.media_id,replay};
    player.volume=(turn.voice_plan?.output_gain??1)*(meta.normalization_gain??1);player.src=cached?.blobUrl||meta.audio_url;player.load();$("audio-label").textContent=hostName(turn.speaker)+" · turno "+turn.index;
  }
  if(!shouldPlay||(requireAuto&&!playing))return;
  if(deadline!==null){await waitHandoff(deadline);if(requireAuto&&!playing)return;}
  try{await player.play();}catch(e){stopAuto(false);showError("El audio está preparado. Pulsa reproducir en el reproductor del estudio para escucharlo.");}
}
function updateScene(current){
  $("scene-position").max=current.length||1;
  $("scene-position").value=current.position;
  $("scene-clock").textContent=duration(current.position)+" / "+duration(current.length);
  $("scene-play").textContent=current.running?"Ⅱ Escena":"▶ Escena";
  if(track?.kind==="scene")renderStage();
}
function unlockScene(){
  if(episode?.config.audio_enabled||currentTurn()?.audio)scene.unlock().catch(()=>{});
}
function reportPlayback(event){
  const t=track;if(!t||t.replay||t.episodeId!==episode?.id||!episode.config.track_playback)return;
  const path="/episodes/"+t.episodeId+"/turns/"+t.index+"/playback";
  // Server receipts are idempotent and do not block the next audio.
  api(path,"POST",{event,media_id:t.mediaId||null}).then(data=>{
    if(episode?.id===t.episodeId){
      const v=episode.turns.find(x=>x.index===t.index);
      if(v){v.airing_started_at=data.started_at;v.airing_completed_at=data.completed_at;}
      if($("metric-airing"))$("metric-airing").textContent=episode.turns.filter(x=>x.airing_completed_at).length;
      if(data.relationship_state){episode.relationship_state=data.relationship_state;if(data.listening_state)episode.listening_state=data.listening_state;renderRelationship();}
      if(data.narrative_progress){episode.narrative_progress=data.narrative_progress;renderNarrative();}
      if(currentTurn()?.index===t.index)renderEditorialFeedback(v);
      if(data.post_evaluation){episode.post_evaluation=data.post_evaluation;renderEvaluation();}
    }
  }).catch(()=>{});
}
function playbackStarted(){
  pausePreviews();$("sfx-audio")?.pause();reportPlayback("started");
  if(gapStart!==null&&track?.episodeId===episode?.id&&track.index===gapExpected){
    gapLast=Math.round(performance.now()-gapStart);gapTotal+=gapLast;gapCount++;
    gapStart=null;gapExpected=null;renderBuffer();
  }
  if(playing){startPrefetch();preloadNextAudio();}
  renderStage();
}
function finishTrack(endedAt){
  if(track&&track.episodeId===episode?.id){
    markHeard(track.index);reportPlayback("ended");
    const t=episode.turns.find(x=>x.index===track.index);
    if(playing&&episode.status!=="finished"){
      gapStart=typeof endedAt==="number"?endedAt:performance.now();gapExpected=track.index+1;
      if(episode.config.podcast_execution==="organic"&&episode.config.prefetch_enabled&&rollingQueue()){
        // Request the next already-prepared turn at the beginning of the
        // natural pause. Wait only the unused portion before starting audio.
        const deadline=handoffDeadline(gapStart,t);
        clearTimeout(timer);timer=setTimeout(()=>advance(false,deadline),0);
      }else schedule(Math.max(0,turnPauseMs(t)-(t?.sound_tail_ms||0)));
    }else stopAuto(false);
  }
  renderStage();refreshControls();
}
function schedule(delay){clearTimeout(timer);if(playing)timer=setTimeout(()=>advance(false),delay);}
function scheduleSilent(){
  if(!playing||episode?.status==="finished"){stopAuto(false);return;}
  const last=episode.turns.at(-1),words=last?.dialogue.text.split(/\s+/).length||0,pace=last?.dialogue.voice.pace||1,pause=last?.oral_delivery?turnPauseMs(last):(last?.dialogue.voice.pause_after_ms||400);
  schedule($("speed").value==="fast"?1000:Math.max(1200,Math.min(16000,words*400/pace+pause)));
}
async function advance(manual=false,deadline=null){
  if(!episode||busy||previewBusy)return;
  if(episode.status==="finished"&&!pendingAudio()){stopAuto(false);return;}
  clearTimeout(timer);timer=null;clearError();pausePreviews();busy=true;refreshControls();
  try{
    const pending=pendingAudio();
    if(pending){
      if(!manual&&playing){
        const job=rollingQueue()?startQueue(true):null;
        if(job)job.warmed=true;else startPrefetch();
      }
      await playTurn(pending,manual||playing,false,!manual,deadline);return;
    }
    if(episode.status==="finished"){stopAuto(false);return;}
    const queued=rollingQueue()&&episode.config.prefetch_enabled&&(!manual||episode.buffer?.kind==="queue");
    let next;const previousCount=episode.turns.length;
    if(queued){
      if(!await waitQueue(manual))return;
      // Only the ready head is committed; the background worker is free
      // to keep filling later slots. Idempotent index prevents double steps.
      if(!manual&&!playing)return;
      const id=episode.id,expected_index=episode.turns.length+1;
      try{next=await api("/episodes/"+id+"/buffer/step","POST",{expected_index});}
      catch(error){
        if(error.status!==409||!await waitQueue(manual))throw error;
        next=await api("/episodes/"+id+"/buffer/step","POST",{expected_index});
      }
    }else{
      await awaitPrefetch();
      if(!manual&&!playing)return;
      next=await api("/episodes/"+episode.id+"/step","POST");
    }
    mergeSnapshot(next);
    if(episode.turns.length===previousCount){if(!manual&&playing)schedule(1200);return;}
    const t=episode.turns.at(-1);
    if(!manual&&playing)startPrefetch();
    if(episode.config.audio_enabled){
      if(manual||playing)await playTurn(t,true,false,!manual,deadline);
    }else{scheduleSilent();}
  }catch(error){showError(error);stopAuto();}
  finally{if(manual)pauseQueue();busy=false;renderStage();refreshControls();}
}
player.addEventListener("playing",playbackStarted);
player.addEventListener("pause",()=>{if(track?.kind==="turn"&&playing&&!player.ended&&!busy)stopAuto(false);renderStage();});
player.addEventListener("ended",()=>{if(track?.kind==="turn")finishTrack();});
$("scene-play").addEventListener("click",async()=>{
  if(!scene.turn||busy)return;
  if(scene.running){stopAuto();return;}
  try{await scene.unlock();await scene.play();}catch(error){showError(error);}
});
player.addEventListener("error",()=>{if(track){stopAuto(false);showError("No se pudo reproducir el audio guardado. Puedes reintentar desde el turno.");}});
for(const id of ["source-mode","source-kind","mode","genre","podcast-rhythm","podcast-execution","audience-mode"])$(id).addEventListener("change",renderSourceControls);
$("guide").addEventListener("input",renderSourceControls);
$("plan-review-btn").addEventListener("click",()=>planAction("review"));
$("plan-approve").addEventListener("click",()=>planAction("approve"));
$("plan-save").addEventListener("click",()=>planAction("save"));
$("plan-regenerate").addEventListener("click",()=>planAction("regenerate"));
$("plan-refine").addEventListener("input",updatePlanButtons);
$("plan-refine-btn").addEventListener("click",()=>planAction("refine"));
$("propose-idea").addEventListener("click",proposeIdea);
$("generate-story").addEventListener("click",generateStory);
$("plan-use-ai").addEventListener("click",async()=>{
  if(!episode?.plan||episode.config.mode!=="demo"||!config?.live_available||busy||posting||settingUp)return;
  const source=episode;
  if(planDirty&&(!await confirmDialog("Hay cambios de guion sin guardar. ¿Deseas preparar una nueva versión con IA usando la pauta original?")||episode!==source||busy||posting||settingUp))return;
  loadSetup(episode.config);newEpisode();$("mode").value="live";renderSourceControls();
  toast("Pauta conservada. Pulsa Preparar episodio para generar el guion con IA.");
});
$("setup").addEventListener("submit",async e=>{
  e.preventDefault();if(episode||settingUp)return;clearError();settingUp=true;setupAction="episode";refreshControls();
  try{
    const next=await trackedApi($("source-mode").value==="podcast"?"Preparar guion":"Preparar episodio","/episodes","POST",readEpisodeRequest());
    followLatest=true;selected=null;showAlignment=false;sessionStorage.setItem("gp-episode",next.id);mergeSnapshot(next);$("setup-panel").open=false;
  }catch(error){showError(error);}finally{settingUp=false;setupAction=null;refreshControls();}
});
$("play").addEventListener("click",()=>{if(playing){stopAuto();return;}if(busy||previewBusy)return;unlockScene();playing=true;refreshControls();if(rollingQueue()&&episode.config.prefetch_enabled)startQueue(true);advance(false);});
$("step").addEventListener("click",()=>{unlockScene();advance(true);});
$("audio-toggle").addEventListener("change",async()=>{
  if(!episode||busy)return;const enabled=$("audio-toggle").checked;stopAuto();busy=true;refreshControls();
  try{await awaitPrefetch();mergeSnapshot(await api("/episodes/"+episode.id+"/audio-mode","PATCH",{enabled}),false);toast(enabled?"Voces activadas":"Continuarás sin síntesis de audio");}
  catch(error){showError(error);}finally{busy=false;refreshControls();}
});
$("prefetch-toggle").addEventListener("change",async()=>{
  if(!episode||busy)return;
  const enabled=$("prefetch-toggle").checked,id=episode.id;
  try{
    const next=await api("/episodes/"+id+"/prefetch-mode","PATCH",{enabled});
    if(episode?.id!==id)return;
    // This control changes only the configuration; do not overwrite a turn
    // that might have just been committed in the background.
    episode.config.prefetch_enabled=next.config.prefetch_enabled;
    if(enabled&&playing)startPrefetch();
    if(!enabled)pauseQueue();
    refreshControls();toast(enabled?"Anticipación activada":"No se prepararán nuevos turnos");
  }catch(error){showError(error);refreshControls();}
});
function newEpisode(){
  if(busy||posting||settingUp)return;stopAuto();resetPlayer();resetBufferClient();episode=null;selected=null;followLatest=true;showAlignment=false;
  sessionStorage.removeItem("gp-episode");sessionStorage.removeItem("podcast-episode");
  if(config)$("mode").value=config.live_available?"live":"demo";
  $("memory-create").checked=true;$("continuous-show").checked=true;$("automatic-moderation").checked=true;$("conversational-audio").checked=true;$("natural-turntaking").checked=true;
  $("setup-panel").open=true;workspace.open("prepare");render();switchView("studio");clearError();
}
$("new").addEventListener("click",newEpisode);$("archive-new").addEventListener("click",newEpisode);
$("comment-form").addEventListener("submit",async e=>{
  e.preventDefault();if(!episode||posting)return;posting=true;refreshControls();
  try{const c=await api("/episodes/"+episode.id+"/comments","POST",{name:$("comment-name").value,text:$("comment-text").value});if(!episode.comments.some(x=>x.id===c.id))episode.comments.push(c);
    $("comment-text").value="";renderComments();}
  catch(error){showError(error);}finally{posting=false;refreshControls();}
});
function chooseTurn(index){selected=index;followLatest=index===episode?.turns.at(-1)?.index;showAlignment=false;renderTranscript(false);renderInspector();refreshControls();}
$("transcript").addEventListener("click",e=>{const t=e.target.closest(".turn");if(t)chooseTurn(Number(t.dataset.index));});
$("turn-select").addEventListener("change",e=>chooseTurn(Number(e.target.value)));
$("play-turn").addEventListener("click",async()=>{
  const turn=currentTurn();if(!turn||busy||previewBusy)return;unlockScene();stopAuto();pausePreviews();clearError();busy=true;refreshControls();
  try{await playTurn(turn,true,true);}catch(error){showError(error);}finally{busy=false;refreshControls();}
});
$("alignment").addEventListener("click",async()=>{
  const turn=currentTurn();if(!turn?.audio)return;const identity=selected;
  if(showAlignment){showAlignment=false;$("alignment").textContent="Ver tiempos";renderInspector();return;}
  try{const res=await api("/episodes/"+episode.id+"/turns/"+turn.index+"/audio/alignment");if(selected!==identity)return;
    showAlignment=true;$("json-label").textContent="SINCRONIZACIÓN DE CARACTERES";$("json").textContent=JSON.stringify(res,null,2);$("alignment").textContent="Ver turno";
  }catch(error){showError(error);}
});
$("copy").addEventListener("click",async()=>{try{await navigator.clipboard.writeText($("json").textContent);toast("JSON copiado");}catch{showError("No se pudo copiar. Selecciona el JSON manualmente.");}});
function finishedText(labeled=true){
  if(!episode)return "";
  const entries=[];
  for(const t of episode.turns){
    const i=t.interaction;
    if(i?.text&&i.audio&&t.timeline?.some(e=>e.channel==="listener")){
      const cut=i.after_char,chars=Array.from(t.dialogue.text);
      entries.push([t.speaker,chars.slice(0,cut).join("")],[i.character,i.text],[t.speaker,chars.slice(cut).join("")]);
    }else entries.push([t.speaker,t.dialogue.text]);
  }
  return entries.filter(([,txt])=>txt.trim()).map(([who,txt])=>(labeled?hostName(who)+": ":"")+txt.trim()).join("\n\n")+"\n";
}
function renderListeningReview(root){
  if(!episode?.id||episode.config.podcast_execution!=="organic"||!episode.turns?.some(t=>t.audio))return;
  const id=episode.id,label=(episode.config.title||"Episodio")+" · "+id.slice(0,8);
  let store;try{store=window.localStorage;}catch{root.append(el("p","No se puede guardar la audición en este navegador.","hint"));return;}
  const values=readReviews(store),scores={...(values.find(x=>x.id===id)?.ratings||{})};
  const section=el("div",undefined,"evaluation-host"),status=el("p","Sin puntuar no significa cero. Las notas se guardan únicamente en este navegador.","hint");
  section.append(el("h3","Audición humana (A/B)"),el("p","Escucha primero sin mirar los avatares. Puntúa únicamente los aspectos que hayas podido escuchar (1 = débil, 5 = natural).","hint"));
  const previous=el("select");previous.setAttribute("aria-label","Comparar con otra audición");
  const opt=el("option","Sin comparación");opt.value="";previous.append(opt);
  for(const entry of values.filter(x=>x.id!==id)){const option=el("option",entry.label);option.value=entry.id;previous.append(option);}
  const comparison=el("p", "", "hint");
  const refresh=()=>{
    const base=readReviews(store).find(x=>x.id===previous.value);if(!base){comparison.textContent="";return;}
    const delta=compareRatings(base.ratings,scores);comparison.textContent=Object.keys(delta).length?"Diferencia frente a la audición seleccionada: "+listeningAxes.filter(([k])=>k in delta).map(([k,l])=>l+" "+(delta[k]>0?"+":"")+delta[k]).join(" · "):"Aún no hay aspectos puntuados en ambas audiciones.";
  };
  for(const [key,title] of listeningAxes){
    const row=el("label",undefined,"slider-label"),select=el("select");row.append(el("span",title));select.setAttribute("aria-label",title);
    const blank=el("option","Sin puntuar");blank.value="";select.append(blank);
    for(let n=1;n<=5;n++){const option=el("option",String(n));option.value=String(n);select.append(option);}
    select.value=scores[key]==null?"":String(scores[key]);
    select.addEventListener("change",()=>{if(select.value)scores[key]=Number(select.value);else delete scores[key];
      status.textContent=saveReview(store,{id,label,ratings:scores})?"Audición guardada en este navegador.":"No se pudo guardar la audición.";refresh();});
    row.append(select);section.append(row);
  }
  previous.addEventListener("change",refresh);section.append(el("p","Comparar con otra audición guardada:","hint"),previous,comparison,status);root.append(section);
}
function renderEvaluation(){
  const root=$("post-evaluation");root.replaceChildren();
  const v=episode?.post_evaluation;
  root.append(el("h3","Evaluación postepisodio"));
  if(!v){root.append(el("p","Pendiente de confirmar la reproducción completa para aprender de lo emitido.","hint"));return;}
  const grid=el("div",undefined,"evaluation-grid");
  for(const [name,value] of Object.entries(v.hosts||{})){
    const host=el("div",undefined,"evaluation-host");
    host.append(el("strong",hostName(name)),el("p",value.turns+" intervenciones · "+value.words+" palabras","hint"));
    const meter=el("progress");meter.max=1;meter.value=value.word_share??0;meter.setAttribute("aria-label","Participación de "+hostName(name));host.append(meter,el("span",value.word_share==null?"Sin datos":Math.round(value.word_share*100)+" % de palabras","hint"));
    host.append(el("p","Emociones: "+Object.entries(value.emotions).sort((a,b)=>b[1]-a[1]).slice(0,3).map(([e,n])=>(emotions[e]||e)+" ("+n+")").join(", "),"hint"));grid.append(host);
  }
  root.append(grid);
  const metrics=el("div",undefined,"evaluation-grid");
  const values=[["Repeticiones",v.repetitions],["Pausa prevista",v.planned_pause_ms==null?"—":v.planned_pause_ms+" ms"],["Espera observada",v.observed_gap_ms==null?"Sin medición":(v.observed_gap_ms/1000).toFixed(2)+" s · "+v.observed_gap_samples+" muestras"],["Reacciones con voz",v.spoken_reactions],["Momentos de contraste",v.contrast_intentions??0],["Intercambios cálidos",v.warm_exchanges??0]];
  if(v.complicity_signals&&episode?.config.podcast_execution==="organic"){const c=v.complicity_signals;values.push(["Complicidad reconocida por JEV",c.reviewed_used+" / "+c.offered],["Recuerdos retomados",c.callbacks],["Devoluciones de palabra",c.returns+" / "+c.holds],["Respaldos en desarrollo",c.fallbacks]);}
  if(v.listening_signals&&episode?.config.podcast_execution==="organic"){
    const l=v.listening_signals,r=l.review||{},c=l.continuations||{};
    values.push(["Escucha: conexión revisada",(r.connected||0)+" / "+((r.connected||0)+(r.weak||0))+" aplicables"],
      ["Sin veredicto de escucha",(r.not_run||0)+(r.uncertain||0)],
      ["Interrupciones con continuación revisada",(c.responsive||0)+" / "+((c.responsive||0)+(c.ignored||0))+" aplicables"],
      ["Audio confirmado",l.confirmed_audio_turns+" / "+l.audio_turns],
      ["Escenas con réplica vocal confirmada",l.confirmed_listener_scenes],
      ["Espera p90",l.gap_p90_ms==null?"Sin medición":l.gap_p90_ms+" ms · "+l.gap_samples+" muestras"]);
    root.append(el("p","Las métricas describen texto revisado y recibos de reproducción, no certifican naturalidad acústica. Escucha el MP3 o mezcla en vivo sin mirar avatares: ¿se entienden las ideas, se distinguen las personalidades y cambia la respuesta cuando interrumpe el otro?","hint"));
  }
  for(const [key,val] of values){const item=el("div",undefined,"evaluation-host");item.append(el("span",key,"hint"),el("strong",String(val)));metrics.append(item);}
  root.append(metrics,el("p",v.measurement,"hint"));
  if(v.suggestions?.length){root.append(el("strong","Sugerencias para futuros episodios"));for(const tip of v.suggestions)root.append(el("p",tip,"hint"));}
  renderListeningReview(root);
}
function renderDelivery(){
  const done=episode?.status==="finished",panel=$("episode-delivery"),pending=$("publish-pending");
  panel.hidden=!done;
  if(pending){
    pending.hidden=!episode||done;
    const copy=$("publish-pending-copy");
    if(copy&&episode&&!done){
      const awaiting=!!episode.plan&&!episode.plan.approved;
      copy.textContent=awaiting?"Aprueba el guion y termina la emisión en En vivo para descargar el episodio.":episode.status==="paused"?"La emisión está en pausa. Vuelve a En vivo para continuar y terminar el episodio.":"El episodio sigue en En vivo. Termina la emisión para descargar el MP3 y la transcripción.";
    }
  }
  if(!done)return;
  renderEvaluation();
  const count=episode.turns.length,missing=episode.turns.filter(t=>!t.audio).length;
  const status=count+" intervenciones · "+(count-missing)+"/"+count+" audios guardados";
  $("delivery-status").textContent=status;
  const text=finishedText();
  if($("final-transcript").value!==text)$("final-transcript").value=text;
  $("download-mp3").disabled=busy||playing||previewBusy||!!missing||!config?.audio_export_available;
  $("download-live-mix").disabled=$("download-mp3").disabled;
  $("complete-voices").hidden=!missing||!config?.elevenlabs_configured;
  $("complete-voices").disabled=busy||playing||previewBusy;
  $("complete-voices").textContent="Generar "+missing+" voces faltantes";
  $("delivery-hint").textContent=!config?.audio_export_available?"Para exportar MP3 instala FFmpeg o reconstruye el contenedor. El TXT ya está disponible.":
    missing?"Puedes descargar el texto sin gastar créditos. Generar las voces pendientes usa ElevenLabs; el MP3 reutiliza todas las pistas guardadas.":"MP3 limpio: voces y reacciones en secuencia, sin hablar encima. Mezcla en vivo: conserva las superposiciones de la emisión. Ambas reutilizan los audios existentes.";
}
async function downloadEpisode(kind){
  if(!episode||episode.status!=="finished"||busy)return;
  const id=episode.id,isAudio=kind.startsWith("audio-completo"),liveMix=kind.includes("mix=live"),audioButton=$(liveMix?"download-live-mix":"download-mp3");
  clearError();
  if(isAudio){busy=true;refreshControls();audioButton.textContent="Mezclando MP3…";}
  try{
    const blob=await api("/episodes/"+id+"/"+kind,"GET",undefined,true);
    const url=URL.createObjectURL(blob),a=el("a");a.href=url;a.download="episodio-"+id+(isAudio?(liveMix?"-en-vivo.mp3":"-limpio.mp3"):".txt");document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1500);
  }catch(error){showError(error);}
  finally{if(isAudio){busy=false;audioButton.textContent=liveMix?"Descargar MP3":"MP3 solo voces";refreshControls();}}
}
$("download-txt").addEventListener("click",()=>downloadEpisode("transcript?style=dialogue"));
$("download-plain").addEventListener("click",()=>downloadEpisode("transcript?style=plain"));
$("download-mp3").addEventListener("click",()=>downloadEpisode("audio-completo?mix=clean"));
$("download-live-mix").addEventListener("click",()=>downloadEpisode("audio-completo?mix=live"));
$("copy-transcript").addEventListener("click",async()=>{
  try{await navigator.clipboard.writeText(finishedText());toast("Diálogo completo copiado");}
  catch(error){$("final-transcript").focus();$("final-transcript").select();showError("Copia el texto seleccionado manualmente.");}
});
$("complete-voices").addEventListener("click",async()=>{
  if(!episode||busy||playing)return;
  const missing=episode.turns.filter(t=>!t.audio);
  const source=episode;
  if(!missing.length||!await confirmDialog("Se generarán "+missing.length+" voces principales pendientes con ElevenLabs. También pueden generarse reacciones previstas. Se consumirán créditos. ¿Continuar?")||episode?.id!==source.id||busy||playing)return;
  busy=true;clearError();refreshControls();
  try{
    for(let i=0;i<missing.length;i++){
      $("delivery-hint").textContent="Generando audio "+(i+1)+" de "+missing.length+"…";
      await ensureAudio(missing[i]);
    }
    toast("Todas las voces están guardadas.");
  }catch(error){showError(error);}
  finally{busy=false;refreshControls();}
});
$("export").addEventListener("click",()=>{
  if(!episode)return;const blob=new Blob([JSON.stringify({...episode,playback_metrics:{last_gap_ms:gapLast,average_gap_ms:gapCount?Math.round(gapTotal/gapCount):null,samples:gapCount}},null,2)],{type:"application/json"});const url=URL.createObjectURL(blob);
  const a=el("a");a.href=url;a.download="episodio-"+episode.id+".json";document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
});

// Character editor
const profileFields=[["identity","Biografía e identidad"],["personality","Personalidad y comportamiento"],["speaking_style","Forma de hablar"],["relationship","Relación entre hermanos y audiencia"],["boundaries","Límites y reglas"],["preferences","Gustos y preferencias"],["positions","Opiniones y posturas habituales"]];
const interactionFields=[["impulsiveness","Impulsividad"],["curiosity","Curiosidad"],["fear_sensitivity","Sensibilidad al miedo"],["patience","Paciencia"],["interruptions","Tendencia a interrumpir"]];
const cognitiveFields=[["assertiveness","Firmeza"],["empathy","Empatía"],["playfulness","Espíritu juguetón"],["openness","Apertura a otras ideas"],["competitiveness","Competitividad"],["initiative","Iniciativa propia"]];
const voiceFields=[
  ["stability","Estabilidad",0,1,.01,"Más variable","Más constante","Cuánto varía la interpretación vocal; no es la paciencia del personaje."],
  ["similarity_boost","Similitud de voz",0,1,.01,"Menos parecida","Más fiel al timbre","Acerca la voz al timbre original de ElevenLabs."],
  ["style","Expresividad",0,1,.01,"Más neutra","Más expresiva","Intensifica el estilo de interpretación según el modelo."],
  ["speed","Velocidad base",.7,1.2,.01,"Más lenta (0.70)","Más rápida (1.20)","1.00 es velocidad normal; no cambia la personalidad."],
  ["dramatic_intensity","Intensidad dramática",0,1,.01,"Más contenida","Más dramática","Controla el contraste de actuación expresiva cuando está habilitada."]
];
function scaleEnds(low,high){
  const ends=el("span",undefined,"slider-ends");
  ends.append(el("span",low),el("span",high));return ends;
}
function updateTrait(form,key){
  const input=form.elements[key],group=input.dataset.traitGroup;
  const level=describeTrait(traitCatalog,group,key,Number(input.value));
  const out=form.querySelector("output[data-key='"+key+"']");
  out.textContent=level.text;
  form.querySelector("[data-direction='"+key+"']").textContent=level.direction;
  input.setAttribute("aria-valuetext",level.text);
}
function traitSlider(form,groupKey,key){
  const scale=traitCatalog.groups[groupKey][key],group=el("label",undefined,"trait-slider");
  const head=el("span",undefined,"slider-label"),label=el("span",scale.label);
  const out=el("output");out.dataset.key=key;head.append(label,out);
  const input=el("input");input.type="range";input.name=key;input.min=0;input.max=1;input.step=.01;
  input.dataset.traitGroup=groupKey;
  input.setAttribute("aria-label",scale.label);
  const description=el("span",undefined,"trait-direction");
  description.id=form.dataset.character+"-"+key+"-direction";description.dataset.direction=key;
  input.setAttribute("aria-describedby",description.id);
  input.addEventListener("input",()=>updateTrait(form,key));
  group.append(head,input,scaleEnds("0% · "+scale.levels[0].label,"100% · "+scale.levels.at(-1).label),description);
  return group;
}
function loadDraft(form,settings){
  for(const [key] of profileFields)form.elements[key].value=settings[key]??"";
  form.elements.voice_id.value=settings.voice_id;
  for(const [key] of interactionFields){form.elements[key].value=settings.interaction[key];updateTrait(form,key);}
  for(const [key] of cognitiveFields){form.elements[key].value=settings.cognition?.[key]??.5;updateTrait(form,key);}
  for(const [key] of voiceFields){form.elements[key].value=settings.voice[key];form.querySelector("output[data-key='"+key+"']").textContent=Number(settings.voice[key]).toFixed(2);}
  form.elements.use_speaker_boost.checked=settings.voice.use_speaker_boost;
  form.elements.adapt_emotion.checked=settings.voice.adapt_emotion;
}
function readDraft(form){
  const settings={};
  for(const [key] of profileFields)settings[key]=form.elements[key].value;
  settings.voice_id=form.elements.voice_id.value;
  settings.interaction={};for(const [key] of interactionFields)settings.interaction[key]=Number(form.elements[key].value);
  settings.cognition={};for(const [key] of cognitiveFields)settings.cognition[key]=Number(form.elements[key].value);
  settings.voice={};for(const [key] of voiceFields)settings.voice[key]=Number(form.elements[key].value);
  settings.voice.use_speaker_boost=form.elements.use_speaker_boost.checked;settings.voice.adapt_emotion=form.elements.adapt_emotion.checked;
  return settings;
}
function button(text,cls,type="button"){const b=el("button",text,"button "+cls);b.type=type;return b;}
function profileDisclosure(title,description){
  const details=el("details",undefined,"profile-disclosure");const summary=el("summary"),label=el("span");label.append(el("strong",title),el("small",description));summary.append(label,el("span","＋","disclosure-plus"));details.append(summary);return details;
}
function profileCard(character){
  const profile=profiles[character],card=el("article",undefined,"paper profile-card"+(character==="perlita"?" perla":""));
  card.id="profile-"+character;
  const banner=el("div",undefined,"profile-banner"),name=el("div");
  name.append(el("h2",hostName(character)),el("p",(character==="gizmito"?"Hermano mayor":"Hermana menor")+" · Ficha v"+profile.version));
  const symbol=el("div",undefined,"profile-symbol");
  symbol.append(portraitImg(character));
  banner.append(symbol,name);
  const form=el("form",undefined,"profile-form");form.dataset.character=character;
  const state=el("span","Perfil guardado","profile-state");
  const identity=profileDisclosure("Identidad y forma de hablar","Biografía, preferencias, opiniones y estilo");
  for(const [key,label] of profileFields){
    const group=el("label",label),input=el("textarea");input.name=key;input.rows=3;input.required=!["preferences","positions"].includes(key);input.maxLength=1500;group.append(input);identity.append(group);
  }
  form.append(identity);
  const dynamicSection=profileDisclosure("Dinámica conversacional","Paciencia, energía, miedo, interrupciones y curiosidad");
  dynamicSection.append(el("h3","Dinámica conversacional"),el("p","Izquierda = menos intensidad del rasgo; derecha = más. El indicador describe cómo debería comportarse en una situación relevante.", "hint"));
  const dynamicSliders=el("div",undefined,"slider-grid trait-grid");
  for(const [key] of interactionFields)dynamicSliders.append(traitSlider(form,"interaction",key));
  dynamicSection.append(dynamicSliders,el("p","Impulsividad = rapidez de su propia reacción. Paciencia = tolerancia a los tiempos del otro. Interrupción = posibilidad de una réplica breve en un punto natural. Pueden ser altas a la vez.", "hint"));form.append(dynamicSection);
  const cognitionSection=profileDisclosure("Personalidad cognitiva","Iniciativa, apertura, empatía, humor y estilo de pensamiento");
  cognitionSection.append(el("h3","Personalidad cognitiva"),el("p","Los rasgos actuales prevalecen sobre descripciones de conducta contradictorias. Guárdalos para que DeepSeek y JEV los reciban.", "hint"));
  const cognitionSliders=el("div",undefined,"slider-grid trait-grid");
  for(const [key] of cognitiveFields)cognitionSliders.append(traitSlider(form,"cognition",key));
  cognitionSection.append(cognitionSliders);
  cognitionSection.append(el("p","Guion aprobado: genera una nueva pauta para cambiar las palabras. Modo autónomo o Estudio libre: se aplica a las nuevas intervenciones; los guiones de respaldo no se reescriben. Probar voz solo comprueba la síntesis.", "profile-application-note hint"));
  form.append(cognitionSection);
  const behaviorSection=profileDisclosure("Laboratorio de personalidad","Ensaya una situación antes de emitir");
  behaviorSection.append(el("h3","Probar personalidad"),el("p","Compara a los dos con la misma situación. Usa los ajustes actuales, incluso sin guardar. Genera una respuesta con DeepSeek y, si eliges audio, con ElevenLabs. Consume créditos; no añade recuerdos ni modifica el episodio.", "hint"));
  const scenarioLabel=el("label","Situación de prueba"),scenario=el("select");
  for(const [value,label] of [["threat","Susto · un golpe detrás de la puerta"],["delay","Paciencia · explicación larga"],["disagreement","Desacuerdo · elegir un camino"]]){const opt=el("option",label);opt.value=value;scenario.append(opt);}
  scenarioLabel.append(scenario);behaviorSection.append(scenarioLabel);
  const audioLabel=el("label",undefined,"switch-line"),withAudio=el("input");withAudio.type="checkbox";withAudio.checked=!!config?.elevenlabs_configured;withAudio.disabled=!config?.elevenlabs_configured;
  audioLabel.append(withAudio,el("span","Generar voz con ElevenLabs"));behaviorSection.append(audioLabel);
  const tryBehavior=button("Probar personalidad","outline behavior-preview-button"),behaviorResult=el("div",undefined,"trait-direction"),behaviorAudio=el("audio",undefined,"profile-preview-audio");
  behaviorAudio.controls=true;behaviorAudio.hidden=true;behaviorAudio.preload="none";
  behaviorSection.append(tryBehavior,behaviorResult,behaviorAudio);form.append(behaviorSection);
  tryBehavior.addEventListener("click",async()=>{
    if(previewBusy||busy||!form.reportValidity())return;
    stopAuto();pausePreviews();previewBusy=true;refreshControls();clearError();
    tryBehavior.textContent="Generando reacción…";behaviorResult.replaceChildren();behaviorAudio.hidden=true;
    const key=character+":behavior";
    if(previewUrls.has(key)){URL.revokeObjectURL(previewUrls.get(key));previewUrls.delete(key);}
    try{
      const r=await api("/characters/"+character+"/behavior-preview?scenario="+encodeURIComponent(scenario.value)+"&audio="+withAudio.checked,"POST",readDraft(form));
      behaviorResult.append(el("p","Situación: "+r.anchor),el("p","El otro: "+r.previous),el("strong",hostName(character)+": "+r.text),
        el("p","Intención: "+(intentNames[r.intent]||r.intent)+" · "+(emotions[r.performance.effective.emotion]||r.performance.effective.emotion)+" · Voz "+Number(r.voice_speed).toFixed(2)+"×"));
      if(r.requirements?.length)behaviorResult.append(el("p","Rasgos dirigidos: "+r.requirements.map(x=>x.trait+" "+x.value+"%").join(" · ")));
      if(r.audio_error)behaviorResult.append(el("p","No se pudo sintetizar el audio: "+r.audio_error));
      if(r.audio_base64){
        const bytes=Uint8Array.from(atob(r.audio_base64),c=>c.charCodeAt(0));
        const url=URL.createObjectURL(new Blob([bytes],{type:"audio/mpeg"}));previewUrls.set(key,url);behaviorAudio.src=url;behaviorAudio.hidden=false;
        try{await behaviorAudio.play();}catch{toast("Pulsa reproducir para escuchar la reacción");}
      }
    }catch(error){showError(error);}finally{previewBusy=false;tryBehavior.textContent="Probar personalidad";refreshControls();}
  });
  behaviorAudio.addEventListener("playing",()=>{stopAuto();for(const a of document.querySelectorAll(".profile-preview-audio"))if(a!==behaviorAudio)a.pause();});
  const voiceSection=profileDisclosure("Voz de ElevenLabs","Identificador, estabilidad, velocidad y expresión");
  const voiceId=el("label","Identificador de voz"),voiceInput=el("input");voiceInput.name="voice_id";voiceInput.required=true;voiceInput.pattern="[A-Za-z0-9_\\-]{10,100}";voiceId.append(voiceInput);
  const voiceLink=el("a","Abrir la voz en ElevenLabs","profile-voice-link");voiceLink.href="https://elevenlabs.io/voices/"+encodeURIComponent(profile.settings.voice_id);voiceLink.target="_blank";voiceLink.rel="noreferrer";
  voiceSection.append(voiceId,voiceLink);
  const sliders=el("div",undefined,"slider-grid");
  for(const [key,label,min,max,step,low,high,description] of voiceFields){
    const group=el("label",undefined,"voice-slider"),head=el("span",label,"slider-label"),output=el("output");output.dataset.key=key;head.append(output);
    const input=el("input");input.type="range";input.name=key;input.min=min;input.max=max;input.step=step;
    input.setAttribute("aria-label",label);
    input.addEventListener("input",()=>output.textContent=Number(input.value).toFixed(2));
    group.append(head,input,scaleEnds(low,high),el("span",description,"trait-direction"));sliders.append(group);
  }
  voiceSection.append(sliders);
  for(const [key,label] of [["use_speaker_boost","Refuerzo de la voz"],["adapt_emotion","Adaptar estabilidad y expresividad a la emoción"]]){
    const group=el("label",undefined,"switch-line"),input=el("input");input.type="checkbox";input.name=key;group.append(input,el("span",label));voiceSection.append(group);
  }
  const previewGroup=el("label","Interpretación de muestra"),previewStyle=el("select");
  for(const [value,label] of [["normal","Voz habitual"],["whisper","Terror · susurro v4"],["tense","Terror · tensión v4"],["excited","Entusiasmo v4"]]){const opt=el("option",label);opt.value=value;previewStyle.append(opt);}
  previewGroup.append(previewStyle);voiceSection.append(previewGroup);
  const preview=button("▶ Probar voz","outline profile-preview-button"),reset=button("Restaurar ficha","outline"),save=button("Guardar ficha","primary","submit");
  const buttons=el("div",undefined,"profile-buttons");buttons.append(preview,reset,save);
  const audio=el("audio",undefined,"profile-preview-audio");audio.controls=true;audio.hidden=true;audio.preload="none";
  voiceSection.append(el("p","Velocidad, estabilidad, estilo e intensidad orientan la actuación y la síntesis según el modelo. Similitud, refuerzo e ID son acústicos, no cambian las palabras. La prueba consume créditos de ElevenLabs.","hint"),audio);
  form.append(voiceSection,buttons,state);card.append(banner,form);loadDraft(form,profile.settings);
  form.addEventListener("input",e=>{if(e.target===scenario||e.target===withAudio||e.target===previewStyle)return;state.textContent="Cambios sin guardar";voiceLink.href="https://elevenlabs.io/voices/"+encodeURIComponent(form.elements.voice_id.value);});
  form.addEventListener("submit",async e=>{
    e.preventDefault();if(previewBusy)return;save.disabled=true;clearError();
    try{profiles[character]=await api("/characters/"+character,"PUT",{expected_version:profile.version,settings:readDraft(form)});
      audio.pause();behaviorAudio.pause();
      for(const key of [character,character+":behavior"]){const oldUrl=previewUrls.get(key);if(oldUrl){URL.revokeObjectURL(oldUrl);previewUrls.delete(key);}}
      card.replaceWith(profileCard(character));refreshControls();toast("Ficha de "+hostName(character)+" guardada");}
    catch(error){showError(error);}finally{save.disabled=false;}
  });
  reset.addEventListener("click",()=>{loadDraft(form,defaults[character].settings);voiceLink.href="https://elevenlabs.io/voices/"+encodeURIComponent(defaults[character].settings.voice_id);state.textContent="Valores iniciales cargados. Guarda para aplicar.";});
  preview.addEventListener("click",async()=>{
    if(previewBusy||busy||!form.reportValidity())return;stopAuto();pausePreviews();previewBusy=true;refreshControls();clearError();
    const label=preview.textContent;preview.textContent="Generando muestra…";
    try{
      const choice=previewStyle.value;
      const query=choice==="normal"?"":"?expressive=true&tone="+choice+"&genre="+(choice==="excited"?"comedy":"horror");
      const blob=await api("/characters/"+character+"/preview"+query,"POST",readDraft(form),true);
      if(previewUrls.has(character))URL.revokeObjectURL(previewUrls.get(character));
      const url=URL.createObjectURL(blob);previewUrls.set(character,url);audio.src=url;audio.hidden=false;
      try{await audio.play();}catch{toast("Pulsa reproducir para escuchar la muestra");}
    }catch(error){showError(error);}finally{previewBusy=false;preview.textContent=label;refreshControls();}
  });
  audio.addEventListener("playing",()=>{stopAuto();for(const other of document.querySelectorAll(".profile-preview-audio"))if(other!==audio)other.pause();});
  return card;
}
function focusProfile(value){
  $("profiles").dataset.focus=value;
  document.querySelectorAll("[data-profile-focus]").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.profileFocus===value)));
}
document.querySelectorAll("[data-profile-focus]").forEach(b=>b.addEventListener("click",()=>focusProfile(b.dataset.profileFocus)));
focusProfile(window.matchMedia("(max-width:760px)").matches?"gizmito":"both");
async function loadProfiles(){
  if(profiles)return;
  try{[profiles,defaults,traitCatalog]=await Promise.all([api("/characters"),api("/characters/defaults"),api("/characters/traits")]);$("profiles").replaceChildren(profileCard("gizmito"),profileCard("perlita"));refreshControls();}
  catch(error){showError(error);}
}

for(const method of ["single","joint"]){
  const audio=$("audition-audio-"+method);
  audio.addEventListener("playing",()=>{stopAuto();for(const other of document.querySelectorAll(".profile-preview-audio"))if(other!==audio)other.pause();});
  $("audition-"+method).addEventListener("click",async()=>{
    if(previewBusy||busy||!config?.elevenlabs_configured)return;
    stopAuto();pausePreviews();previewBusy=true;refreshControls();
    $("audition-single").disabled=$("audition-joint").disabled=true;
    const status=$("audition-status");status.textContent="Generando "+(method==="single"?"A · voces separadas":"B · diálogo conjunto")+"…";
    try{
      const blob=await api("/studio/dialogue-preview?method="+method,"POST",undefined,true);
      const key="dialogue-"+method;if(previewUrls.has(key))URL.revokeObjectURL(previewUrls.get(key));
      const url=URL.createObjectURL(blob);previewUrls.set(key,url);audio.src=url;audio.hidden=false;
      status.textContent=(method==="single"?"A":"B")+" · listo. Los audios aparecen en orden A, B.";
      try{await audio.play();}catch{}
    }catch(error){status.textContent="No se pudo generar la opción "+(method==="single"?"A":"B")+": "+error.message;}
    finally{previewBusy=false;$("audition-single").disabled=$("audition-joint").disabled=false;refreshControls();}
  });
}

// Audience memory
function renderViewers(){
  const parent=$("viewers");parent.replaceChildren();const q=$("viewer-search").value.trim().toLowerCase();
  const list=viewers.filter(v=>v.name.toLowerCase().includes(q));
  $("viewer-count").textContent=viewers.length+" espectadores";
  if(!list.length){parent.append(el("p",q?"No hay coincidencias.":"No hay recuerdos en este modo todavía.","empty"));return;}
  for(const v of list){
    const b=el("button",undefined,"viewer-item"+(v.viewer_key===viewerKey?" selected":""));b.type="button";
    const detail=el("div");detail.append(el("strong",v.name),el("small",v.comments+" comentarios · "+dateLabel(v.last_seen)));
    const counts=el("div",undefined,"viewer-counts");counts.append(el("span","G · "+v.gizmito_replies),el("span","P · "+v.perlita_replies));b.append(detail,counts);
    b.addEventListener("click",()=>openViewer(v));parent.append(b);
  }
}
async function loadAudience(){
  const seq=++audienceRequest,mode=$("audience-memory-mode").value;viewerKey=null;++historyRequest;
  $("viewer-title").textContent="Historial de conversaciones";$("forget-viewer").disabled=true;$("viewer-history").replaceChildren(el("p","Selecciona un espectador.","empty"));
  try{const list=await api("/audience?mode="+mode);if(seq!==audienceRequest)return;viewers=list;renderViewers();}
  catch(error){showError(error);}
}
async function openViewer(v){
  viewerKey=v.viewer_key;renderViewers();$("viewer-title").textContent=v.name;
  const seq=++historyRequest,mode=$("audience-memory-mode").value;$("forget-viewer").disabled=true;
  try{
    const list=await api("/audience/history?mode="+mode+"&key="+encodeURIComponent(v.viewer_key));
    if(seq!==historyRequest)return;
    const parent=$("viewer-history");parent.replaceChildren();
    if(!list.length)parent.append(el("p","No hay respuestas guardadas.","empty"));
    for(const r of list){
      const entry=el("article",undefined,"history-entry");
      const forget=el("button","Olvidar este recuerdo","button outline small-button history-forget");forget.type="button";
      forget.addEventListener("click",()=>forgetReply(r));
      entry.append(el("div",r.episode_title+" · "+dateLabel(r.created_at),"history-meta"),el("p",r.viewer_name+" · "+r.comment_text,"quote"),el("strong",hostName(r.speaker)),el("p",r.response_text),forget);parent.append(entry);
    }
    $("forget-viewer").disabled=false;
  }catch(error){showError(error);}
}
$("audience-memory-mode").addEventListener("change",loadAudience);$("viewer-search").addEventListener("input",renderViewers);
async function forgetReply(reply){
  if(!viewerKey||!reply?.episode_id||!reply?.turn_index)return;
  const mode=$("audience-memory-mode").value,key=viewerKey;
  if(!await confirmDialog("¿Olvidar este recuerdo? El resto de la memoria de esta persona se conservará.")||viewerKey!==key)return;
  try{
    await api("/audience/reply?mode="+mode+"&key="+encodeURIComponent(key)+"&episode_id="+encodeURIComponent(reply.episode_id)+"&turn_index="+reply.turn_index,"DELETE");
    await loadAudience();
    const viewer=viewers.find(v=>v.viewer_key===key);
    if(viewer)await openViewer(viewer);
    else $("viewer-title").textContent="Historial de conversaciones";
    toast("Recuerdo eliminado");
  }catch(error){showError(error);}
}
$("forget-viewer").addEventListener("click",async()=>{
  if(!viewerKey)return;const name=$("viewer-title").textContent,key=viewerKey;
  if(!await confirmDialog("¿Olvidar a "+name+"? Se borra toda su memoria. Las transcripciones de episodios se conservarán.")||viewerKey!==key)return;
  try{await api("/audience?mode="+$("audience-memory-mode").value+"&key="+encodeURIComponent(viewerKey),"DELETE");await loadAudience();toast("Memoria de "+name+" eliminada");}catch(error){showError(error);}
});

// Episode archive and local program memory
function memoryCard(ref,open=true){
  const card=el("article",undefined,"memory-card");card.append(el("strong",ref.title),el("p",ref.kind+" · turnos "+ref.first_turn+"–"+ref.last_turn,"hint"));
  for(const l of ref.lines||[]){const p=el("p");p.append(el("strong",hostName(l.speaker)+": "),document.createTextNode(l.text));card.append(p);}
  if(open){const b=el("button","Abrir episodio","button outline small-button");b.type="button";b.addEventListener("click",()=>openEpisode(ref.episode_id));card.append(b);}
  return card;
}
let memoryRequest=0;
async function loadProgramMemory(){
  const token=++memoryRequest,root=$("program-memory-results"),mode=$("program-memory-mode").value,query=$("program-memory-query").value.trim();
  root.replaceChildren(el("p","Buscando recuerdos emitidos…","hint"));
  try{
    const data=await api("/program-memory?mode="+encodeURIComponent(mode)+"&q="+encodeURIComponent(query));
    if(token!==memoryRequest)return;
    $("program-memory-count").textContent=data.count+" fragmentos · "+data.episodes+" episodios";
    root.replaceChildren();
    if(!data.references.length)root.append(el("p",query?"No hay recuerdos relacionados.":"Termina un episodio para construir la memoria del podcast.","empty"));
    for(const ref of data.references)root.append(memoryCard(ref));
  }catch(error){if(token===memoryRequest)root.replaceChildren(el("p","No se pudo consultar la memoria: "+error.message,"hint"));}
}
$("program-memory-form").addEventListener("submit",e=>{e.preventDefault();loadProgramMemory();});
$("program-memory-mode").addEventListener("change",loadProgramMemory);

function loadSetup(c){
$("title").value=c.title;$("guide").value=c.guide;$("mode").value=c.mode;$("turns-per-beat").value=c.turns_per_beat;$("audio-create").checked=c.audio_enabled;$("genre").value=c.genre||"casual";$("dynamic-create").checked=!!c.dynamic_enabled;$("source-mode").value=c.source_mode||"guide";$("narrator").value=c.narrator||"gizmito";$("source-kind").value=c.source_kind||"topic";$("voice-direction").value=c.voice_direction||"classic";$("podcast-rhythm").value=c.podcast_rhythm||"classic";$("podcast-execution").value=c.podcast_execution||"scripted";$("conversational-audio").checked=!!c.conversational_audio;$("natural-turntaking").checked=!!c.natural_turntaking;$("audience-intelligence").checked=!!c.audience_intelligence;$("automatic-moderation").checked=!!c.automatic_moderation;$("continuous-show").checked=!!c.continuous_show;$("audience-break-seconds").value=c.audience_break_seconds??15;loadAgenda(c);$("autonomous-studio").checked=!!c.autonomous_studio;$("fluid-create").checked=!!c.fluid_dialogue;$("sound-create").checked=!!c.sound_enabled;$("audience-mode").value=c.audience_mode||"off";$("sound-level").value=Math.round((c.sound_level??1)*100);$("sound-level-value").textContent=$("sound-level").value+"%";$("memory-create").checked=!!c.cross_episode_memory;
}
async function openEpisode(id){
  if(busy||posting||settingUp)return;stopAuto();resetPlayer();resetBufferClient();clearError();
  try{
    const next=await api("/episodes/"+id);
    followLatest=true;showAlignment=false;sessionStorage.setItem("gp-episode",id);
    loadSetup(next.config);
    mergeSnapshot(next);$("setup-panel").open=false;switchView("studio");
  }catch(error){showError(error);}
}
async function loadArchive(){
  try{
    const list=await api("/episodes");const parent=$("archive-list");parent.replaceChildren();
    if(!list.length){parent.append(el("p","Aún no hay episodios guardados.","empty"));return;}
    for(const entry of list){
      const row=el("button",undefined,"archive-row");row.type="button";
      const detail=el("div");detail.append(el("strong",entry.title),el("small",dateLabel(entry.updated_at)+" · "+(entry.mode==="live"?"IA real":"Demo")));
      row.append(detail,el("span",entry.status==="finished"?"Terminado":"En pausa","badge"+(entry.status==="finished"?" answered":"")),el("span","Abrir →","count"));
      row.addEventListener("click",()=>openEpisode(entry.id));parent.append(row);
    }
  }catch(error){showError(error);}
}
function switchView(next){
  if(!["studio","characters","audience","archive","engine"].includes(next))return;
  if(view==="characters"&&next!=="characters")pausePreviews();
  view=next;
  closeMoreMenu();
  document.querySelectorAll(".view").forEach(s=>s.hidden=s.id!=="view-"+next);
  document.querySelectorAll(".nav-btn").forEach(b=>{
    if(!b.dataset.view)return;
    b.classList.toggle("active",b.dataset.view===next);
    if(b.dataset.view===next)b.setAttribute("aria-current","page");else b.removeAttribute("aria-current");
  });
  const more=$("nav-more");
  if(more)more.classList.toggle("active",next==="audience"||next==="engine");
  window.scrollTo({top:0,behavior:"instant"});
  if(next==="characters")loadProfiles();
  if(next==="audience"){if(episode)$("audience-memory-mode").value=episode.config.mode;loadAudience();}
  if(next==="archive"){loadArchive();if(episode)$("program-memory-mode").value=episode.config.mode;loadProgramMemory();}
  if(next==="engine"){if(episode){refreshCosts();refreshQuality();}else{resetCosts();resetQuality();}}
}
function openArchiveTab(id){
  const library=id!=="memory";
  $("archive-library").hidden=!library;
  $("archive-memory").hidden=library;
  document.querySelectorAll("[data-archive-tab]").forEach(tab=>{
    const on=tab.dataset.archiveTab===(library?"library":"memory");
    tab.classList.toggle("active",on);
    tab.setAttribute("aria-selected",String(on));
  });
}
document.querySelectorAll("[data-archive-tab]").forEach(tab=>tab.addEventListener("click",()=>openArchiveTab(tab.dataset.archiveTab)));
document.querySelectorAll(".nav-btn").forEach(b=>b.addEventListener("click",()=>{if(b.dataset.view)switchView(b.dataset.view);}));
document.querySelector(".brand").addEventListener("click",e=>{e.preventDefault();switchView("studio");});
$("nav-more")?.addEventListener("click",e=>{e.stopPropagation();toggleMoreMenu();});
document.addEventListener("keydown",e=>{if(e.key==="Escape"&&document.querySelector(".nav")?.classList.contains("more-open")){e.preventDefault();closeMoreMenu();$("nav-more")?.focus({preventScroll:true});}});
document.addEventListener("click",e=>{if(!e.target.closest?.(".nav"))closeMoreMenu();});
$("dismiss-error").addEventListener("click",clearError);
async function init(){
  render();
  try{config=await api("/config");$("api-status").textContent=(config.live_available?"IA lista":"Demo local")+" · "+(config.elevenlabs_configured?"Voz configurada":"Sin voz");
    $("api-dot").classList.add(config.live_available&&config.elevenlabs_configured?"active":"warning");$("mode").querySelector('option[value="live"]').disabled=!config.live_available;
    $("mode").value=config.live_available?"live":"demo";}
  catch(error){$("api-status").textContent="Servidor no disponible";showError(error);}
  const id=sessionStorage.getItem("gp-episode")||sessionStorage.getItem("podcast-episode");
  if(id){try{await openEpisode(id);}catch{sessionStorage.removeItem("gp-episode");switchView("archive");}}
  else switchView("archive");
  refreshControls();
}
init();

// Preview the local sound catalog (no provider calls) and mix the monitor.
const sfxPreview=$("sfx-audio");
let sfxCatalog=[];
function populateVariants(){
  const category=sfxCatalog.find(c=>c.id===$("sfx-category").value);
  $("sfx-variant").replaceChildren();
  for(const [i,a] of (category?.assets||[]).entries()){
    const opt=el("option","Variante "+(i+1)+(a.scene_loop?" · ambiente continuo":""));opt.value=a.url;$("sfx-variant").append(opt);
  }
}
async function loadSoundCatalog(){
  try{
    const data=await api("/sounds");sfxCatalog=data.categories.filter(c=>c.assets.length);
    $("sfx-category").replaceChildren();
    for(const c of sfxCatalog){const o=el("option",c.label);o.value=c.id;$("sfx-category").append(o);}
    populateVariants();
    $("sfx-count").textContent=sfxCatalog.reduce((n,c)=>n+c.assets.length,0)+" efectos locales";
  }catch{$("sfx-count").textContent="Biblioteca no disponible";}
}
$("sfx-category").addEventListener("change",populateVariants);
$("sfx-preview").addEventListener("click",async()=>{
  if(stationActive()||playing||scene.running||!player.paused){toast("Pausa la emisión para escuchar una variante.");return;}
  const category=sfxCatalog.find(c=>c.id===$("sfx-category").value),asset=category?.assets.find(a=>a.url===$("sfx-variant").value);if(!asset)return;
  try{await scene.previewEffect(asset.id,asset.preview_gain??1);}catch{toast("No se pudo reproducir el efecto.");}
});
for(const name of ["gizmito","perlita","effects","ambience"]){
  $("mix-"+name).addEventListener("input",()=>{
    const input=$("mix-"+name);scene.setMix(name,Number(input.value)/100);
    const readout=$("mix-value-"+name);if(readout)readout.textContent=input.value+"%";
  });
}
loadSoundCatalog();
$("sound-level").addEventListener("input",()=>{$("sound-level-value").textContent=$("sound-level").value+"%";});
$("sound-create").addEventListener("change",refreshControls);

const listener=new StationListener($("server-player"),{station:()=>station?{id:station.episodeId,url:station.stream_url,active:stationActive()}:null,onState:(state,attempt)=>{
  $("server-listener-status").textContent=({idle:"Sin escucha local.",connecting:"Conectando a la emisión…",listening:"Escuchando emisión en directo.",waiting:"Esperando audio del servidor…",reconnecting:"Reconectando al punto en vivo (intento "+(attempt+1)+")…",blocked:"El navegador requiere pulsar Escuchar de nuevo.",draining:"Finalizando el audio recibido…"}[state]||state);
  $("server-listen").textContent=listener.wanted?"Detener escucha":"Escuchar emisión";
}});
const stationLabels={idle:"Sin emisión",scheduled:"Programada",warming:"Cargando reserva",on_air:"Al aire",recovering:"Recuperando reserva",paused:"En pausa",finished:"Finalizada",error:"Error"};
async function pollStation(){
  if(stationPolling)return;
  const id=episode?.id;
  if(!id){if(station)listener.stop();station=null;$("server-state").textContent="Sin emisión";return;}
  stationPolling=true;
  try{
    const next=await api("/episodes/"+id+"/broadcast");
    if(episode?.id!==id)return;
    if(station?.episodeId!==id)listener.stop();
    const wasActive=stationActive();
    station={...next,episodeId:id};
    $("server-state").textContent=(stationLabels[next.state]||next.state)+(next.detail?" · "+next.detail:"")+(next.state==="scheduled"&&next.scheduled_at?" · "+dateLabel(next.scheduled_at):"");
    if(stationActive()&&next.retries)$("server-state").textContent+=" · "+next.retries+" reintentos";
    if(stationActive()&&playing)stopAuto();
    if(stationActive()||wasActive){const snapshot=await api("/episodes/"+id);if(episode?.id===id)mergeSnapshot(snapshot,false);}
    if(!stationActive()&&wasActive){if(next.state==="finished")listener.finish();else listener.stop();}
    listener.tick();
    refreshControls();
  }catch{listener.tick();}finally{stationPolling=false;}
}
$("server-start").addEventListener("click",async()=>{
  if(!episode||stationActive())return;
  const id=episode.id;scene.stopEffectPreview();stopAuto();await queuePausePromise;clearError();
  try{
    const date=$("server-schedule").value;
    const next=await api("/episodes/"+id+"/broadcast/start","POST",date?{scheduled_at:new Date(date).toISOString()}:{});
    station={...next,episodeId:id};refreshControls();await pollStation();
  }catch(error){showError(error);}
});
$("server-pause").addEventListener("click",async()=>{
  if(!episode)return;
  try{await api("/episodes/"+episode.id+"/broadcast/pause","POST");await pollStation();}catch(error){showError(error);}
});
$("server-listen").addEventListener("click",async()=>{
  if(listener.wanted){listener.stop();return;}
  if(stationActive())await listener.start();
});
setInterval(pollStation,1500);
setInterval(pollShow,1400);
$("load-topic-archive").addEventListener("click",async()=>{
  try{const list=await api("/episodes");const select=$("next-topic-archive");select.replaceChildren();const empty=el("option","Escribir o pegar material");empty.value="";select.append(empty);
    for(const item of list.filter(x=>x.id!==episode?.id)){const o=el("option",item.title);o.value=item.id;select.append(o);}
  }catch(error){showError(error);}
});
$("queue-next-topic").addEventListener("click",async()=>{
  if(!episode||topicPreparing)return;const id=episode.id,source=$("next-topic-archive").value;
  topicPreparing=true;renderShow();$("queue-topic-status").textContent="Preparando y validando el siguiente tema…";
  try{const next=await api("/episodes/"+id+"/show/topics","POST",source?{source_episode_id:source}:{title:$("next-topic-title").value,guide:$("next-topic-guide").value,source_kind:$("next-topic-kind").value});
    if(episode?.id!==id)return;
    if(next.show.topic_index===episode.show?.topic_index)episode.show=next.show;
    $("queue-topic-status").textContent="Tema validado e incorporado a la programación.";
    $("next-topic-title").value="";$("next-topic-guide").value="";$("next-topic-archive").value="";
  }catch(error){$("queue-topic-status").textContent=error.message;showError(error);}
  finally{topicPreparing=false;renderShow();}
});
function readProducerPolicy(){
  const max=$("producer-round-max").value;
  const numberField=(id,min,max)=>{const raw=$(id).value,n=Number(raw);if(!raw||!Number.isInteger(n)||n<min||n>max)throw new Error("Revisa "+$(id).closest("label").textContent.trim());return n;};
  return {topic_order:$("producer-order").value,round_limit:numberField("producer-round-limit",1,20),
    max_round_seconds:max===""?null:numberField("producer-round-max",10,600),break_seconds:numberField("producer-break",0,120),
    close_when_empty:$("producer-auto-close").checked,close_grace_seconds:numberField("producer-close-grace",5,600)};
}
function applyProgram(newShow,id){
  if(episode?.id!==id)return;
  if(newShow.topic_index===episode.show?.topic_index)episode.show=newShow;
  renderShow();
}
async function programMutation(method,path,body){
  if(!episode||producerBusy)return false;
  const id=episode.id;producerBusy=true;renderShow();
  try{const data=await api("/episodes/"+id+path,method,body);applyProgram(data.show,id);return episode?.id===id;}
  catch(e){if(episode?.id===id)$("producer-program-status").textContent=e.message;return false;}
  finally{producerBusy=false;renderShow();}
}
async function moveTopic(id,offset){
  const order=episode.show.queued.map(x=>x.id),i=order.indexOf(id);
  if(i<0||i+offset<0||i+offset>=order.length)return;
  [order[i],order[i+offset]]=[order[i+offset],order[i]];
  await programMutation("PATCH","/show/program",{order});
}
async function dropTopic(id,title){
  if(await confirmDialog("Quitar de la programación: "+title+"? El trabajo ya generado puede haber consumido créditos."))await programMutation("DELETE","/show/topics/"+id);
}
$("producer-policy-save").addEventListener("click",async()=>{
  try{if(await programMutation("PATCH","/show/program",{policy:readProducerPolicy()}))$("producer-program-status").textContent="Directrices del productor guardadas.";}
  catch(e){$("producer-program-status").textContent=e.message;}
});
function addProgramDraft(){
  const box=$("program-drafts");
  if(!episode?.show||episode.show.topic_index+episode.show.queued.length+box.children.length>=7)return;
  const row=el("section",undefined,"program-topic-draft");
  const field=(tag,key,label,options=[])=>{
    const l=el("label",label),n=el(tag);n.dataset.field=key;
    if(tag==="textarea")n.rows=3;
    if(tag==="select")for(const [value,text] of options){const o=el("option",text);o.value=value;n.append(o);}
    l.append(n);row.append(l);return n;
  };
  const title=field("input","title","Título");title.maxLength=140;title.placeholder="Una historia más";
  field("select","source_kind","Tipo",[["topic","Tema"],["story","Historia"],["factual","Factual"]]);
  field("select","priority","Prioridad",[["0","Normal"],["1","Media"],["2","Alta"],["3","Muy alta"]]);
  const guide=field("textarea","guide","Material preparado");guide.maxLength=12000;
  const ad=el("details",undefined,"program-promo");ad.append(el("summary","Pauta comercial autorizada (opcional)"));
  for(const [key,label,limit] of [["product","Producto",100],["phrase","Frase exacta",260],["benefits","Beneficios autorizados",260],["call_to_action","Llamada a la acción",100]]){
    const l=el("label",label),input=el("input");input.dataset.field=key;input.maxLength=limit;l.append(input);ad.append(l);}
  const l=el("label","Momento"),select=el("select");select.dataset.field="placement";
  for(const [k,t] of [["early","Inicio"],["middle","Mitad"],["late","Antes del cierre"]]){const o=el("option",t);o.value=k;select.append(o);}select.value="middle";l.append(select);ad.append(l);row.append(ad);
  if(episode.config.source_mode!=="podcast")ad.hidden=true;
  const remove=el("button","Quitar borrador","button outline small-button");remove.type="button";remove.addEventListener("click",()=>{row.remove();renderShow();});row.append(remove);
  box.append(row);renderShow();title.focus();
}
$("producer-add-topic").addEventListener("click",addProgramDraft);
$("producer-prepare-program").addEventListener("click",async()=>{
  try{
    const rows=[...$("program-drafts").children],topics=rows.map((row,i)=>{
      const read=k=>row.querySelector('[data-field="'+k+'"]').value.trim();
      const title=read("title"),guide=read("guide");if(!title||guide.length<10)throw new Error("Completa el título y material del tema "+(i+1)+".");
      const promotions=[];
      if(episode.config.source_mode==="podcast"&&["product","phrase","benefits","call_to_action"].some(k=>read(k))){
        if(!read("product")||!read("phrase")||!read("benefits"))throw new Error("Pauta comercial incompleta en tema "+(i+1)+".");
        promotions.push(Object.fromEntries(["product","phrase","benefits","call_to_action","placement"].map(k=>[k,read(k)])));
      }
      return {title,guide,priority:Number(read("priority")),source_kind:read("source_kind"),promotions};
    });
    const policy=readProducerPolicy();
    $("producer-program-status").textContent="Preparando y validando "+topics.length+" temas; esto puede tardar.";
    if(await programMutation("POST","/show/program",{topics,policy})){
      $("program-drafts").replaceChildren();$("producer-program-status").textContent="Programación validada e incorporada.";renderShow();
    }
  }catch(e){$("producer-program-status").textContent=e.message;}
});
$("finish-show").addEventListener("click",async()=>{
  if(!episode||episode.show?.finish_requested)return;
  if(!await confirmDialog("Cerrar la emisión después del tema actual y de los comentarios aprobados pendientes. Los temas en cola no se emitirán. ¿Continuar?"))return;
  const id=episode.id;
  try{const next=await api("/episodes/"+id+"/show/finish","POST");if(episode?.id===id)mergeSnapshot(next,false);}
  catch(error){showError(error);}
});

// Production costs: read only; refreshing consumes no provider credits.
let costReport=null,costEpisodeId=null,costLoading=false;
const moneyUSD=n=>Number.isFinite(n)?new Intl.NumberFormat("en-US",{style:"currency",currency:"USD",minimumFractionDigits:2,maximumFractionDigits:6}).format(n):"—";
const costNumber=n=>Number.isFinite(n)?new Intl.NumberFormat("es-PE").format(n):"—";
function rateText(r){
  let bits=[];
  if("per_1k_chars" in r)bits.push(moneyUSD(r.per_1k_chars)+" / 1.000 caracteres");
  else{bits.push("Entrada "+moneyUSD(r.input_per_m)+" / 1M","Salida "+moneyUSD(r.output_per_m)+" / 1M");
    if("cache_per_m" in r)bits.push("Caché "+moneyUSD(r.cache_per_m)+" / 1M");}
  return bits.join(" · ")+(r.custom?" · Personalizada":"");
}
function costProjection(){
  const mins=Number($("cost-minutes").value),estimate=costReport?.projected_hour_usd;
  $("cost-projected").textContent=costEpisodeId===episode?.id&&Number.isFinite(estimate)&&Number.isFinite(mins)&&mins>=1&&mins<=1440?moneyUSD(estimate*mins/60):"—";
}
function resetCosts(){
  costReport=null;costEpisodeId=null;
  $("cost-total").textContent=$("cost-duration").textContent=$("cost-projected").textContent="—";
  $("cost-coverage").textContent="Prepara o abre un episodio.";
  $("cost-aired").textContent="Duración de las escenas guardadas";
  $("cost-status").textContent="El cálculo no requiere llamadas a los proveedores.";
  $("cost-provider-totals").replaceChildren();$("cost-providers").replaceChildren();$("cost-rates").replaceChildren();$("cost-note").textContent="";$("cost-plan").textContent="";
}
function renderCosts(d){
  $("cost-total").textContent=moneyUSD(d.known_cost_usd);
  $("cost-coverage").textContent=d.calls?(`${d.calls} llamadas registradas · ${d.unrated_calls} sin valoración completa`):"Sin consumo de API registrado";
  $("cost-duration").textContent=duration(d.audio_seconds);
  $("cost-aired").textContent=duration(d.confirmed_audio_seconds)+" reproducidos confirmados · "+d.audio_turns+"/"+d.published_turns+" con audio";
  $("cost-status").textContent=d.partial?"Estimación parcial: faltan datos o tarifas; no representa todo lo pagado."
    :d.mode==="demo"&&!d.calls?"Modo demo sin uso registrado. No es una muestra válida de gasto real."
    :d.projected_hour_usd==null?"La proyección se habilita cuando hay consumo valorable y al menos un minuto de audio guardado."
    :"Proyección lineal a partir del audio guardado y todo el consumo valorado del episodio; puede variar con audiencia, reintentos y pausas.";
  if(d.partial&&d.projected_hour_usd!=null)$("cost-status").textContent+=" La proyección también es parcial.";
  costProjection();
  $("cost-provider-totals").replaceChildren(...d.provider_totals.map(p=>{
    const node=el("div",undefined,"cost-provider-total");
    const usage=p.provider==="ElevenLabs"?costNumber(p.characters)+" caracteres":costNumber(p.input_tokens+p.output_tokens)+" tokens registrados";
    node.append(el("span",p.provider+" · "+usage),el("strong",moneyUSD(p.estimated_usd)+(p.unrated_calls?" *":"")));return node;
  }));
  const blocks=d.groups.map(g=>{
    const card=el("article",undefined,"cost-provider");
    const head=el("div",undefined,"cost-provider-head");
    const title=el("div");title.append(el("strong",g.provider),el("small",g.model||"Modelo no registrado (histórico)"));head.append(title,el("strong",moneyUSD(g.estimated_usd),"cost-provider-money"));
    card.append(head,el("p",rateText(g.rate),"hint"));
    const observed=(n,samples)=>samples?costNumber(n)+(samples<g.calls?" · parcial":""):"No informado";
    const rows=g.provider==="ElevenLabs"
      ?[["Caracteres registrados",costNumber(g.characters)],["Medidor character-cost (API)",g.character_cost_samples?costNumber(g.character_cost):"No informado"]]
      :[["Tokens entrada",observed(g.input_tokens,g.input_samples)],["Tokens salida",observed(g.output_tokens,g.output_samples)],["Tokens totales registrados",costNumber(g.input_tokens+g.output_tokens)],...(g.provider==="Novita"?[["Entrada en caché",costNumber(g.cached_tokens)+(g.cache_unknown?" · "+g.cache_unknown+" sin desglose":"")]]:[])];
    rows.push(["Llamadas / intentos",g.calls+" / "+g.attempts],["Sin valoración completa",costNumber(g.unrated_calls)]);
    const metrics=el("dl",undefined,"cost-metrics");for(const [k,v] of rows){const item=el("div");item.append(el("dt",k),el("dd",v));metrics.append(item);}card.append(metrics);return card;
  });
  $("cost-providers").replaceChildren(...blocks);
  const rates=d.configured_rates.map(g=>{
    const node=el("div",undefined,"cost-rate");
    const line=el("strong",g.provider+" · "+g.model);node.append(line,el("span",rateText(g)));
    if(g.source){const ref=el("a","Fuente oficial");ref.href=g.source;ref.target="_blank";ref.rel="noopener noreferrer";node.append(ref);}
    return node;
  });
  $("cost-rates").replaceChildren(...rates);
  const a=d.voice_plan_allocation;
  $("cost-plan").textContent=a?"Tu plan ElevenLabs (prorrateo de unidades reportadas): "+moneyUSD(a.allocated_usd)+(a.partial?" · parcial":"")+"; equivalente por hora "+moneyUSD(a.projected_hour_usd)+". No se suma al total de lista y no representa un cobro adicional. Configura las unidades del plan según el panel del proveedor.":"Opcional: configura el precio y los créditos mensuales de ElevenLabs en .env para ver también un prorrateo independiente de tu plan.";
  $("cost-note").textContent="Catálogo consultado "+d.catalog_date+". "+d.note+" Reutilizaciones de voz en caché: "+d.voice_cache_hits+" (sin sumar otra solicitud).";
}
async function refreshCosts(){
  if(!episode){resetCosts();return;}
  const id=episode.id;
  if(costLoading)return;costLoading=true;
  if(id!==costEpisodeId)resetCosts();
  try{
    const d=await api("/episodes/"+id+"/costs");if(episode?.id!==id)return;
    costReport=d;costEpisodeId=id;renderCosts(d);
  }catch(e){if(episode?.id===id)$("cost-status").textContent="No se pudo actualizar el costo: "+e.message;}
  finally{costLoading=false;}
}
$("cost-refresh").addEventListener("click",refreshCosts);
$("cost-minutes").addEventListener("input",costProjection);
function pollCosts(){
  if(costEpisodeId&&costEpisodeId!==episode?.id)resetCosts();
  if(episode&&view==="engine"&&!$("view-engine").hidden)refreshCosts();
}
setInterval(pollCosts,4000);

// Operational quality is descriptive: missing samples are not zeros.
let qualityId=null,qualityLoading=false;
const msLabel=x=>Number.isFinite(x)?(x>=1000?(x/1000).toFixed(2)+" s":Math.round(x)+" ms"):"—";
function metricCard(label,value,extra){
  const d=el("div",undefined,"cost-provider-total");d.append(el("span",label),el("strong",value));
  if(extra)d.append(el("span",extra));return d;
}
function resetQuality(){
  qualityId=null;
  for(const id of ["quality-audience","quality-providers","quality-phases","quality-transport"])$(id).replaceChildren();
  $("quality-status").textContent="Prepara o abre un episodio.";$("quality-note").textContent="";
}
function renderQuality(q){
  const a=q.audience;
  $("quality-status").textContent=(q.mode==="demo"?"Modo demo · conversación simulada":"Modo real · datos registrados")+" · "+a.received+" comentarios · "+(a.states.answered||0)+" atendidos";
  $("quality-audience").replaceChildren(...[
    ["Moderación desde recepción",a.moderation],["Revisión humana",a.operator_review],["Primera respuesta publicada",a.first_publication],
    ["Primera voz iniciada",a.first_airing],["Última voz confirmada",a.last_airing]
  ].map(([label,m])=>metricCard(label,msLabel(m.p90_ms),"p90 · "+m.samples+" muestras")));
  const s=q.station||q.station_history.at(-1);
  if(s){
    $("quality-transport").replaceChildren(...[
      ["Espera intencional · sin voz",duration(s.wait_seconds||0)],["Tiempo recuperando",duration(s.recovery_seconds||0)],
      ["Reintentos / faltantes de reserva",(s.retries??"—")+" / "+(s.underruns??"—")],["Deriva máxima del reloj",msLabel(s.max_lag_ms)],
      ["Oyentes lentos desconectados",String(s.disconnected_listeners??"—")],["Costo valorado / h",moneyUSD(q.projected_hour_usd)+(q.partial_cost?" *":"")]
    ].map(([label,value])=>metricCard(label,value)));
  }else $("quality-transport").replaceChildren(metricCard("Transporte de servidor","Sin sesión registrada"),metricCard("Costo valorado / h",moneyUSD(q.projected_hour_usd)+(q.partial_cost?" *":"")));
  $("quality-providers").replaceChildren(...q.providers.map(g=>{
    const card=el("article",undefined,"cost-provider");
    card.append(el("strong",g.provider+" · "+(g.model||"Modelo no registrado")),el("p",g.calls+" llamadas · "+g.attempts+" intentos · "+g.errors+" errores · "+g.cancelled+" canceladas","hint"));
    const dl=el("dl",undefined,"cost-metrics");
    for(const [label,value] of [["p50",msLabel(g.latency.p50_ms)],["p90",msLabel(g.latency.p90_ms)],["p95",msLabel(g.latency.p95_ms)],["p90 exitosas",msLabel(g.successful_latency.p90_ms)],["Muestras",g.latency.samples]]){
      const d=el("div");d.append(el("dt",label),el("dd",value));dl.append(d);
    }
    card.append(dl);return card;
  }));
  $("quality-phases").replaceChildren(...q.phases.map(m=>metricCard(m.phase,msLabel(m.p90_ms),"p90 · "+m.samples+" muestras")));
  $("quality-note").textContent=q.note;
}
async function refreshQuality(){
  if(!episode)return resetQuality();
  if(qualityLoading)return;qualityLoading=true;
  const id=episode.id;if(qualityId!==id)resetQuality();
  try{const q=await api("/episodes/"+id+"/quality");if(episode?.id!==id)return;qualityId=id;renderQuality(q);}
  catch(e){if(episode?.id===id)$("quality-status").textContent="No se pudieron obtener las métricas: "+e.message;}
  finally{qualityLoading=false;}
}
$("quality-refresh").addEventListener("click",refreshQuality);
setInterval(()=>{if(qualityId&&qualityId!==episode?.id)resetQuality();if(episode&&view==="engine"&&!$("view-engine").hidden)refreshQuality();},8000);

$("refresh-diagnostics").addEventListener("click",async()=>{
  const panel=$("engine-diagnostics");if(!episode){panel.textContent="Prepara un episodio.";return;}
  const id=episode.id;
  try{
    const d=await api("/episodes/"+id+"/diagnostics");if(episode?.id!==id)return;
    const lines=Object.entries(d.providers).map(([name,p])=>name+": "+p.calls+" llamadas · "+p.attempts+" intentos · "+p.errors+" errores · p90 "+(p.p90_ms??"—")+" ms · "+p.input_tokens+"/"+p.output_tokens+" tokens · "+p.characters+" caracteres");
    panel.textContent=[...lines,"Publicados: "+d.published+" · respaldo: "+d.fallbacks+" · borradores descartados: "+d.discarded_drafts,"Cache voz: "+(d.cache_hits||0)+" · coste estimado: "+(d.cost_usd==null?"No completo":d.cost_usd+" USD"),d.cost_note,...d.recent_decisions.map(x=>"#"+x.turn+" "+x.action+" · "+x.delivery+" · "+x.reason)].join("\n");
  }catch(e){panel.textContent=e.message;}
});


function addPromotion(value={}){
  const box=$("promotion-fields");if(box.children.length>=2)return;
  const row=el("div",undefined,"paper");row.classList.add("promotion-entry");
  const fields=[["product","Producto",100],["phrase","Frase exacta a mencionar",260],["benefits","Beneficios autorizados",260],["call_to_action","Llamada a la acción (opcional)",100]];
  for(const [key,label,max] of fields){const l=el("label",label),input=el(key==="benefits"?"textarea":"input");input.dataset.field=key;input.maxLength=max;input.value=value[key]||"";input.required=key!=="call_to_action";l.append(input);row.append(l);}
  const label=el("label","Momento"),select=el("select");select.dataset.field="placement";
  for(const [k,t] of [["early","Después del primer bloque"],["middle","Mitad del programa"],["late","Antes del cierre"]]){const o=el("option",t);o.value=k;select.append(o);}select.value=value.placement||"middle";label.append(select);row.append(label);
  const remove=el("button","Quitar");remove.type="button";remove.addEventListener("click",()=>{row.remove();renderSourceControls();});row.append(remove);
  box.append(row);
}
function loadAgenda(c){$("target-minutes").value=c.target_minutes??"";$("extra-exchanges").value=c.extra_exchanges??0;$("promotion-fields").replaceChildren();for(const p of c.promotions||[])addPromotion(p);}
$("add-promotion").addEventListener("click",()=>{addPromotion();renderSourceControls();});

let qualityEpisode=null,qualityNext=1;
$("audio-quality-run").addEventListener("click",async()=>{
  if(!episode)return;
  const id=episode.id,btn=$("audio-quality-run"),panel=$("audio-quality-report");
  if(qualityEpisode!==id){qualityEpisode=id;qualityNext=1;panel.textContent="";}
  btn.disabled=true;
  try{
    const r=await api("/episodes/"+id+"/audio-quality?start="+qualityNext+"&limit=12");
    if(episode?.id!==id)return;
    const rows=r.turns.map(t=>"#"+t.turn+" "+t.speaker+" · "+(t.mix?.status||t.status)+" · pico "+(t.mix?.sample_peak_dbfs??"—")+" dBFS · silencio máx "+(t.mix?.longest_quiet_ms??"—")+" ms · "+(t.warnings.join("; ")||"sin advertencias de reloj"));
    panel.textContent+=rows.join("\n")+"\n"+r.note+"\n";
    qualityNext=r.next_start||1;btn.textContent=r.next_start?"Analizar siguientes 12 turnos":"Repetir análisis";
  }catch(error){panel.textContent+=error.message;}finally{btn.disabled=false;}
});

$("jump-live-chat").addEventListener("click",()=>{openLiveTab("chat");$("live-chat").scrollIntoView({behavior:"smooth",block:"start"});$("comment-name").focus({preventScroll:true});});
$("publish-engine")?.addEventListener("click",()=>switchView("engine"));
document.querySelectorAll("[data-live-tab]").forEach(tab=>{
  tab.addEventListener("click",()=>openLiveTab(tab.dataset.liveTab));
  tab.addEventListener("keydown",e=>{
    const tabs=[...document.querySelectorAll("[data-live-tab]")];
    const i=tabs.indexOf(tab);let next=null;
    if(e.key==="ArrowRight")next=(i+1)%tabs.length;
    if(e.key==="ArrowLeft")next=(i-1+tabs.length)%tabs.length;
    if(e.key==="Home")next=0;if(e.key==="End")next=tabs.length-1;
    if(next!==null){e.preventDefault();openLiveTab(tabs[next].dataset.liveTab);tabs[next].focus();}
  });
});
document.querySelectorAll("[data-mod-filter]").forEach(btn=>btn.addEventListener("click",()=>setModFilter(btn.dataset.modFilter)));
$("producer-batch-open")?.addEventListener("click",()=>{
  const dialog=$("producer-batch");
  if(dialog&&!dialog.open)dialog.showModal();
});
$("audio-drawer-close")?.addEventListener("click",closeAudioDrawer);
document.addEventListener("keydown",e=>{
  if(e.key!=="Escape")return;
  if($("producer-batch")?.open)return;
  if(!$("workspace-audio")?.hidden){e.preventDefault();closeAudioDrawer();}
});
openLiveTab("chat");
setModFilter("approved");
$("reopen-activity").addEventListener("click",()=>{if(operationProgress.current)$("operation-progress").hidden=false;});
