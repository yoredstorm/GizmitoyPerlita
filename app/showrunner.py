"""Deterministic creative direction; signals, not psychological facts.

All state can be reconstructed from emitted turns. Forecasts may use the
projected sequence for generation, but only confirmed program speech updates
published relationship state or cross-episode learning.
"""
import re
from collections import Counter

HOSTS=("gizmito","perlita")
BASE={"complicity":.72,"trust":.82,"rivalry":.24,"tension":.08}
WARM={"happy","amused","tender","relieved"}
STANCE={"challenge","interpret","concede","answer","clarify","reconcile"}

def value(t,key,default=None):
    return t.get(key,default) if isinstance(t,dict) else getattr(t,key,default)

def path(t,*keys,default=None):
    for key in keys:
        t=value(t,key)
        if t is None:return default
    return t

def program(turns,confirmed=False):
    return [t for t in turns if not value(t,"comment_id") and value(t,"action") in {"narrate","banter"}
            and value(t,"speaker") in HOSTS and (not confirmed or bool(value(t,"airing_completed_at")))]

def clamp(v,lo=0.,hi=1.):return min(hi,max(lo,v))

def relationship_state(turns,seed=None,*,confirmed=False):
    """Slow, bounded fictional performance gauges; disagreement alone is not hostility."""
    base=BASE.copy()
    if seed:
        # Long-term affinity carries only a small influence; tension starts fresh.
        for key in ("complicity","trust","rivalry"):
            v=seed.get(key)
            if isinstance(v,(int,float)):base[key]=.8*BASE[key]+.2*clamp(v)
    state=base.copy();prior=None
    ts=program(turns,confirmed)
    for t in ts[-40:]:
        for key in state:state[key]+=.12*(base[key]-state[key])
        emotion=path(t,"dialogue","performance","emotion",default="neutral")
        intent=path(t,"decision","intent")
        speaker=value(t,"speaker")
        intensity=clamp(path(t,"dialogue","performance","intensity",default=.5))
        opposing=prior is not None and prior!=speaker
        if emotion=="annoyed":
            state["tension"]+=.10*intensity
            state["rivalry"]+=.05*intensity
        if intent=="challenge" and opposing:
            state["rivalry"]+=.055
            if emotion=="annoyed":state["tension"]+=.04
        if emotion in WARM and opposing:
            state["complicity"]+=.045*intensity
            state["tension"]-=.034*intensity
        if intent in {"reassure","concede","reconcile"}:
            state["trust"]+=.055
            state["complicity"]+=.04
            state["tension"]-=.12
        if intent=="humor" and emotion in WARM:state["complicity"]+=.025
        # Keep stage conflict comfortably bounded: these are siblings.
        state["complicity"]=clamp(state["complicity"],.25,.98)
        state["trust"]=clamp(state["trust"],.45,.98)
        state["rivalry"]=clamp(state["rivalry"],.05,.82)
        state["tension"]=clamp(state["tension"],0,.72)
        prior=speaker
    return {**{k:round(v,3) for k,v in state.items()},"observed_turns":len(ts),
            "basis":"confirmed" if confirmed else "published_or_projected",
            "note":"Estado de actuación ficticia, no diagnóstico ni sentimientos reales."}

def cognitive_state(turns):
    """Literal recent remarks, not invented beliefs. Only the immediately
    preceding program question creates a pending response; no stale chat."""
    ts=program(turns)[-12:]
    state={}
    for who in HOSTS:
        mine=[t for t in ts if value(t,"speaker")==who]
        prior=next((t for t in reversed(mine) if path(t,"decision","intent") in STANCE),None)
        state[who]={"recent_stance":({"turn":value(prior,"index"),"text":path(prior,"dialogue","text",default="")[:300],
                  "intent":path(prior,"decision","intent")} if prior else None),
                    "recent_intents":[path(t,"decision","intent") for t in mine[-3:] if path(t,"decision","intent")]}
    last=turns[-1] if turns else None
    # The last published/projected turn must itself be a program turn.
    question=None
    if last is not None and program([last]):
        text=path(last,"dialogue","text",default="").strip()
        if text.endswith("?"):
            matches=re.findall(r"¿[^?]+\?",text)
            question={"speaker":value(last,"speaker"),"turn":value(last,"index"),"text":(matches[-1] if matches else text[-240:])[:300]}
    return {"characters":state,"pending_question":question}

GENRE_ARCS={
    "horror":[("Contexto inquietante",.30,"Construir ambiente con un detalle ya disponible; no adelantar pistas."),
              ("Tensión",.62,"Escuchar e interpretar el detalle actual; alternar calma y pausa."),
              ("Revelación permitida",.88,"Dar peso a lo que el bloque realmente revela, sin inventar giros.")],
    "comedy":[("Preparación",.45,"Identificar una situación concreta y el contraste entre los hermanos."),
              ("Contraste",.72,"Responder con picardía respetuosa; no repetir el mismo chiste."),
              ("Remate",.82,"Recoger una idea anterior si encaja, sin forzar humor.")],
    "debate":[("Posturas",.42,"Distinguir las perspectivas y sus razones."),
              ("Contraste razonado",.68,"Responder a la idea anterior con razones; permitir desacuerdo."),
              ("Síntesis",.48,"Reconocer puntos válidos y diferencias sin fingir consenso.")],
    "storytelling":[("Contexto",.35,"Establecer circunstancias del bloque y punto de vista."),
                    ("Desarrollo",.60,"Añadir pistas o acciones del texto en el orden correcto."),
                    ("Resolución",.72,"Explicar el desenlace disponible sin inventar sucesos.")],
    "casual":[("Contexto vivo",.35,"Empezar por un detalle cotidiano y una reacción propia."),
              ("Intercambio",.54,"Alternar iniciativa, curiosidad, humor y respuesta."),
              ("Conexión",.46,"Recuperar una idea del tema y cerrar la conversación concreta.")],
    "audience":[("Contexto",.4,"Presentar un punto concreto que permita conversar."),
                ("Participación",.6,"Invitar a aportar sin inventar público o comentarios."),
                ("Recapitulación",.45,"Cerrar el punto y dejar espacio a preguntas reales.")],
}

def narrative_map(genre,body_count):
    curve=GENRE_ARCS.get(genre,GENRE_ARCS["casual"])
    opening={"block":1,"moment":"Gancho","intensity":.23,"direction":"Presentar el tema con curiosidad. No adelantar el desenlace.", "purpose":"hook","entry":"Gancho concreto","exit":"Dejar una pregunta o expectativa pertinente"}
    body=[]
    for i in range(body_count):
        # A single block must still protect the source; no fake climax.
        stage=min(2,int(i*3/max(1,body_count))) if i<body_count-1 else 2 if body_count>1 else 1
        label,intensity,direction=curve[stage]
        body.append({"block":i+2,"moment":label,"intensity":intensity,"direction":direction,
                     "purpose":("context","develop","payoff")[stage],
                     "entry":"Recoger una idea concreta del bloque anterior",
                     "exit":"Cerrar una idea local; enlazar sin revelar un detalle futuro"})
    return [opening,*body,{"block":body_count+2,"moment":"Cierre","intensity":.25,
            "direction":"Recoger lo ya conversado, despedirse sin añadir datos ni fabricar consenso.", "purpose":"closing","entry":"Recuperar una idea de la apertura ya emitida","exit":"Despedida específica y sin preguntas pendientes nuevas"}]

FEEDBACK={
    "excellent":"Intervención lograda: conservar esta variedad y conexión cuando proceda.",
    "mechanical":"Evitar una lectura mecánica; responder a un detalle concreto.",
    "out_of_character":"Volver a las preferencias y forma de hablar de su propia ficha.",
    "repetitive":"No reformular lo que ya dijo el otro; aportar algo nuevo.",
    "good_humor":"Conservar humor situado y oportuno, sin repetir bromas.",
    "poor_interrupt":"Dejar terminar ideas; usar reacciones cortas solo cuando aporten.",
    "good_contrast":"Preservar discrepancias razonadas y respetuosas.",
    "clear_answer":"Responder la pregunta anterior antes de abrir otra."
}

def preflight(draft):
    """Deterministic advisory report, not a fake semantic quality score."""
    lines=[l for s in draft.segments if s.phase=="body" for l in s.lines]
    counts={h:{"turns":0,"words":0,"questions":0} for h in HOSTS}
    acts=Counter();consecutive=longest=0;pauses=[]
    for l in lines:
        host=counts[l.speaker];host["turns"]+=1;host["words"]+=len(l.text.split())
        q="?" in l.text
        host["questions"]+=int(q)
        consecutive=consecutive+1 if l.text.rstrip().endswith("?") else 0;longest=max(longest,consecutive)
        if l.intent:acts[l.intent]+=1
        pauses.append(l.pause_after_ms)
    total=sum(h["words"] for h in counts.values())
    for h in counts.values():h["word_share"]=round(h["words"]/total,3) if total else None
    warnings=[]
    if total and len(lines)>=4 and min(h["word_share"] for h in counts.values())<.3:
        warnings.append("Participación desbalanceada por palabras; comprobar si ambas voces aportan ideas propias.")
    if longest>=3:warnings.append("Tres o más preguntas consecutivas: comprobar que haya respuestas y no un interrogatorio.")
    if len(lines)>=6 and acts and len(acts)==1:warnings.append("Una sola intención anotada: comprobar variedad de conversación.")
    followups=0;opportunities=0
    all_lines=[l for segment in draft.segments for l in segment.lines]
    for a,b in zip(all_lines,all_lines[1:]):
        if a.speaker!=b.speaker and a.intent=="question" and b.intent:
            opportunities+=1
            if b.intent in {"answer","clarify","concede","interpret","reassure"}:followups+=1
    if opportunities>=3 and followups/opportunities<.5:
        warnings.append("Varias preguntas anotadas no tienen una réplica de respuesta o aclaración anotada; revisa el intercambio.")
    from . import oral
    signals=oral.plan_signals(all_lines)
    if signals['repeated_starts']:warnings.append('Algunos comienzos de frase se repiten; revisar si suenan como muletillas.')
    if signals['mechanical_findings']:warnings.append('Se detectaron fórmulas de lectura, acotaciones o frases sustancialmente repetidas; revisar antes de emitir.')
    return {"oral":signals,"question_followups":{"annotated":followups,"opportunities":opportunities},"body_turns":len(lines),"hosts":counts,"annotated_intents":dict(acts),
            "intent_coverage":sum(acts.values()),"consecutive_questions":longest,
            "planned_pause_ms":round(sum(pauses)/len(pauses),1) if pauses else None,
            "advisories":warnings,"note":"Ensayo local, sin voces; métricas estructurales y sugerencias, no certificación semántica."}
