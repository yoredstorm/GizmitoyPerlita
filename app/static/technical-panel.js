// Metrics and diagnostics are read-only UI concerns, independent of the episode engine.
const $=id=>document.getElementById(id);
export function createTechnicalPanel({getEpisode,getView,api,el,duration}){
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
  $("cost-projected").textContent=costEpisodeId===getEpisode()?.id&&Number.isFinite(estimate)&&Number.isFinite(mins)&&mins>=1&&mins<=1440?moneyUSD(estimate*mins/60):"—";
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
  if(!getEpisode()){resetCosts();return;}
  const id=getEpisode().id;
  if(costLoading)return;costLoading=true;
  if(id!==costEpisodeId)resetCosts();
  try{
    const d=await api("/episodes/"+id+"/costs");if(getEpisode()?.id!==id)return;
    costReport=d;costEpisodeId=id;renderCosts(d);
  }catch(e){if(getEpisode()?.id===id)$("cost-status").textContent="No se pudo actualizar el costo: "+e.message;}
  finally{costLoading=false;}
}
$("cost-refresh").addEventListener("click",refreshCosts);
$("cost-minutes").addEventListener("input",costProjection);
function pollCosts(){
  if(costEpisodeId&&costEpisodeId!==getEpisode()?.id)resetCosts();
  if(getEpisode()&&getView()==="engine"&&!$("view-engine").hidden)refreshCosts();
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
  if(!getEpisode())return resetQuality();
  if(qualityLoading)return;qualityLoading=true;
  const id=getEpisode().id;if(qualityId!==id)resetQuality();
  try{const q=await api("/episodes/"+id+"/quality");if(getEpisode()?.id!==id)return;qualityId=id;renderQuality(q);}
  catch(e){if(getEpisode()?.id===id)$("quality-status").textContent="No se pudieron obtener las métricas: "+e.message;}
  finally{qualityLoading=false;}
}
$("quality-refresh").addEventListener("click",refreshQuality);
setInterval(()=>{if(qualityId&&qualityId!==getEpisode()?.id)resetQuality();if(getEpisode()&&getView()==="engine"&&!$("view-engine").hidden)refreshQuality();},8000);

$("refresh-diagnostics").addEventListener("click",async()=>{
  const panel=$("engine-diagnostics");if(!getEpisode()){panel.textContent="Prepara un episodio.";return;}
  const id=getEpisode().id;
  try{
    const d=await api("/episodes/"+id+"/diagnostics");if(getEpisode()?.id!==id)return;
    const lines=Object.entries(d.providers).map(([name,p])=>name+": "+p.calls+" llamadas · "+p.attempts+" intentos · "+p.errors+" errores · p90 "+(p.p90_ms??"—")+" ms · "+p.input_tokens+"/"+p.output_tokens+" tokens · "+p.characters+" caracteres");
    panel.textContent=[...lines,"Publicados: "+d.published+" · respaldo: "+d.fallbacks+" · borradores descartados: "+d.discarded_drafts,"Cache voz: "+(d.cache_hits||0)+" · coste estimado: "+(d.cost_usd==null?"No completo":d.cost_usd+" USD"),d.cost_note,...d.recent_decisions.map(x=>"#"+x.turn+" "+x.action+" · "+x.delivery+" · "+x.reason)].join("\n");
  }catch(e){panel.textContent=e.message;}
});


let qualityEpisode=null,qualityNext=1;
$("audio-quality-run").addEventListener("click",async()=>{
  if(!getEpisode())return;
  const id=getEpisode().id,btn=$("audio-quality-run"),panel=$("audio-quality-report");
  if(qualityEpisode!==id){qualityEpisode=id;qualityNext=1;panel.textContent="";}
  btn.disabled=true;
  try{
    const r=await api("/episodes/"+id+"/audio-quality?start="+qualityNext+"&limit=12");
    if(getEpisode()?.id!==id)return;
    const rows=r.turns.map(t=>"#"+t.turn+" "+t.speaker+" · "+(t.mix?.status||t.status)+" · pico "+(t.mix?.sample_peak_dbfs??"—")+" dBFS · silencio máx "+(t.mix?.longest_quiet_ms??"—")+" ms · "+(t.warnings.join("; ")||"sin advertencias de reloj"));
    panel.textContent+=rows.join("\n")+"\n"+r.note+"\n";
    qualityNext=r.next_start||1;btn.textContent=r.next_start?"Analizar siguientes 12 turnos":"Repetir análisis";
  }catch(error){panel.textContent+=error.message;}finally{btn.disabled=false;}
});


  return {refresh(){if(getEpisode()){refreshCosts();refreshQuality();}else{resetCosts();resetQuality();}}};
}
