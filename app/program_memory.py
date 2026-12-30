"""Local retrieval-augmented continuity, based on *published* program exchanges.

No chat database, embeddings provider, or model calls are required. References
are evidence of what was said, not independently verified facts.
"""
import re
import unicodedata
from collections import Counter
from . import showrunner
from datetime import datetime

HOSTS=("gizmito","perlita")
STOP=set("a al algo ante aqui asi aun cada como con contra cual cuando de del desde donde dos el ella ellas ellos en entre era es esa ese eso esta estaba estamos estan estas este esto fue ha hacia hay hasta hoy la las le les lo los mas me mi mis mucho muy nada ni no nos nosotros o otra otro para pero poca poco por porque que quien se sea ser si sin sobre solo su sus tambien te ten tiene tienen todo todos tu tus un una unas unos va vamos vez ya yo gizmito perlita episodio podcast tema historia relato programa conversar conversacion parte hablar dijo dice".split())
# Small transparent concept expansion; not an embedding or a learned semantic model.
CONCEPTS=(("paseo","pasear","paseando","caminar","caminata","excursion","salida","paseos","viaje","viajar"),
          ("juguete","juguetes","jugar","pelota","osito","juego"),
          ("moto","motocicleta","motocicletas","copiloto"),
          ("miedo","temor","terror","susto","asustado","asustada","pesadilla"),
          ("comida","comer","hambre","alimento","premio","premios"),
          ("lluvia","llover","lloviendo","precipitacion","tormenta"),
          ("calor","temperatura","caluroso","calurosa","verano"))
CONCEPT_MAP={word:f"concepto{i}" for i,group in enumerate(CONCEPTS) for word in group}

def words(text):
    folded="".join(c for c in unicodedata.normalize("NFKD",text.casefold()) if not unicodedata.combining(c))
    return re.findall(r"[a-z0-9]+",folded)

def terms(text):
    result=[]
    for word in words(text):
        if len(word)<3 or word in STOP or word.isdigit():continue
        # Light plural normalization, with explicit concept aliases.
        norm=word[:-2] if len(word)>5 and word.endswith("es") else word[:-1] if len(word)>4 and word.endswith("s") else word
        result.append(norm)
        alias=CONCEPT_MAP.get(word) or CONCEPT_MAP.get(norm)
        if alias:result.append(alias)
    return list(dict.fromkeys(result))

def query_terms(text):
    # Preserve the most discriminating title/current-point terms; bound queries.
    return terms(text)[:48]

def eligible(checkpoint):
    cfg=checkpoint.get("config",{})
    ts=checkpoint.get("turns",[])
    if checkpoint.get("status")!="finished" or not ts:return False
    if cfg.get("track_playback") and cfg.get("audio_enabled"):
        return all(t.get("airing_completed_at") for t in ts)
    if cfg.get("track_playback"):
        return all(not t.get("audio") or t.get("airing_completed_at") for t in ts)
    return True

def program_turns(checkpoint):
    """Never index audience answers, chat messages, or explicit chat bridges."""
    result=[]
    after_chat=False
    for t in checkpoint.get("turns",[]):
        if t.get("comment_id") or t.get("action") in {"answer_comment","comment_followup","resume_guide"}:
            after_chat=True
            continue
        if after_chat:
            after_chat=False
            continue
        if t.get("action") not in {"narrate","banter"}:continue
        if t.get("speaker") not in HOSTS:continue
        if t.get("dialogue",{}).get("text","").strip():result.append(t)
    return result

def chunks(checkpoint):
    cfg=checkpoint["config"]
    ts=program_turns(checkpoint)
    # Separate blocks; two consecutive published turns provide real context.
    groups=[]
    for t in ts:
        if not groups or len(groups[-1])>=2 or groups[-1][-1].get("topic_index",0)!=t.get("topic_index",0) or groups[-1][-1].get("beat_index")!=t.get("beat_index") or t["index"]!=groups[-1][-1]["index"]+1:
            groups.append([])
        groups[-1].append(t)
    history={x["index"]:x["config"] for x in checkpoint.get("show_checkpoint",{}).get("topic_history",[])}
    for group in groups:
        cfg=history.get(group[0].get("topic_index",0),checkpoint["config"])
        lines=[{"speaker":t["speaker"],"turn":t["index"],"text":t["dialogue"]["text"],"emotion":t["dialogue"]["performance"]["emotion"],
                "intent":t.get("decision",{}).get("intent")} for t in group]
        excerpt=" ".join(l["text"] for l in lines)
        if not terms(excerpt):continue
        yield {"episode_id":checkpoint["id"],"title":cfg["title"],"source_kind":cfg.get("source_kind","topic"),"genre":cfg.get("genre","casual"),
               "first_turn":group[0]["index"],"last_turn":group[-1]["index"],"lines":lines,
               "kind":"relato ficticio emitido" if cfg.get("source_kind","topic")=="story" else "conversación previa, no hechos verificados",
               "terms":" ".join(terms(excerpt)),"title_terms":" ".join(terms(cfg["title"]))}

def average(values):
    return round(sum(values)/len(values),2) if values else None

def timestamp(value):
    try:return datetime.fromisoformat(value).timestamp()
    except (ValueError,TypeError,OverflowError):return None

def evaluate(checkpoint):
    if not eligible(checkpoint):return None
    ts=program_turns(checkpoint)
    hosts={h:{"turns":0,"words":0,"questions":0,"repetitions":0,"emotions":{},"intents":{},"longest_words":0} for h in HOSTS}
    seen=[];repeat=0;pauses=[];gaps=[];last=None;reactions=0;adapted=0;contrast=0;warm_exchanges=0
    for t in ts:
        d=t["dialogue"];h=hosts[t["speaker"]];spoken=d["text"];w=words(spoken);n=len(w)
        h["turns"]+=1;h["words"]+=n;h["questions"]+=int("?" in spoken);h["longest_words"]=max(h["longest_words"],n)
        emotion=d["performance"]["emotion"];h["emotions"][emotion]=h["emotions"].get(emotion,0)+1
        intent=t.get("decision",{}).get("intent")
        if intent:h["intents"][intent]=h["intents"].get(intent,0)+1
        if intent=="challenge":contrast+=1
        if last and last["speaker"]!=t["speaker"] and last["dialogue"]["performance"]["emotion"] in {"happy","amused","tender","relieved"} and emotion in {"happy","amused","tender","relieved"}:warm_exchanges+=1
        tok=set(w)
        if len(tok)>=5 and any(len(p)>=5 and len(p&tok)/len(p|tok)>=.82 for p in seen[-16:]):
            repeat+=1;h["repetitions"]+=1
        seen.append(tok)
        pause=d.get("voice",{}).get("pause_after_ms")
        if isinstance(pause,(int,float)):pauses.append(pause)
        if last and last["index"]+1==t["index"]:
            end=timestamp(last.get("airing_completed_at"));start=timestamp(t.get("airing_started_at"))
            if end is not None and start is not None and start>=end:gaps.append(round((start-end)*1000))
        last=t
        if t.get("interaction",{} ) and t["interaction"].get("status")=="ready" and t["interaction"].get("audio"):reactions+=1
        if (t.get("script") or {}).get("delivery")=="autonomous":adapted+=1
    total=sum(h["words"] for h in hosts.values())
    for h in hosts.values():
        h["word_share"]=round(h["words"]/total,3) if total else None
        h["average_words"]=average([h["words"]/h["turns"]]) if h["turns"] else None
    suggestions=[]
    if len(ts)>=4 and total:
        for who,h in hosts.items():
            if h["word_share"]<.32:suggestions.append(f"{who.capitalize()}: darle más aportes concretos y oportunidades de iniciar una idea.")
            if h["repetitions"]:suggestions.append(f"{who.capitalize()}: reducir reformulaciones repetidas; introducir detalles nuevos.")
            if h["turns"]>=4 and h["questions"]/h["turns"]>.6:suggestions.append(f"{who.capitalize()}: variar preguntas con respuestas, interpretaciones y opiniones.")
    if any(h["longest_words"]>65 for h in hosts.values()) and checkpoint["config"].get("source_mode","guide")=="podcast":
        suggestions.append("Alternar intervenciones largas con réplicas breves sustantivas.")
    if gaps and average(gaps)>1800:suggestions.append("Revisar la reserva de audio y las pausas manuales; hubo esperas observadas superiores al objetivo conversacional.")
    scripts=[t.get("script") or {} for t in ts]
    # Structural observations only. A reviewer accepting a move is not
    # evidence that the audience found it funny or that a laugh was audible.
    complicity={"offered":sum(bool(s.get("spark")) for s in scripts),
                "used":sum(bool(s.get("spark_used")) for s in scripts),
                "reviewed_used":sum(bool(s.get("spark_used") and s.get("spark_review")=="used") for s in scripts),
                "callbacks":sum(bool(s.get("spark")=="callback" and s.get("spark_used")) for s in scripts),
                "holds":sum(s.get("floor_role")=="hold" for s in scripts),
                "returns":sum(s.get("floor_role")=="return" for s in scripts),
                "fallbacks":sum(s.get("delivery")=="fallback" for s in scripts)}
    # Count only accepted spontaneous turns; fallback speech was not the
    # reviewed proposal. Unreported optional JEV answers are not failures.
    reviewed=Counter(s.get("listening_review", "not_run") for s in scripts
                     if s.get("listening_mode") and s.get("delivery")=="autonomous" and s.get("adaptation_review")=="accepted")
    modes=Counter(s.get("listening_mode") for s in scripts if s.get("listening_mode") and s.get("delivery")=="autonomous")
    audio_cues=sum(bool(t.get("airing_completed_at") and t.get("interaction") and
        t["interaction"].get("status")=="ready" and t["interaction"].get("audio") and
        any(e.get("channel")=="listener" for e in t.get("timeline",[]))) for t in ts)
    # A reviewed continuation is textual, not proof of cue playback. Count
    # only the final accepted scene with a non-degraded interjection.
    continuations=Counter((t.get("script") or {}).get("continuation_review","not_run") for t in ts
        if (t.get("script") or {}).get("delivery")=="autonomous" and
        (t.get("script") or {}).get("adaptation_review")=="accepted" and
        t.get("interaction") and t["interaction"].get("kind") in {"interrupt","overlap"} and
        t["interaction"].get("status")!="degraded")
    sorted_gaps=sorted(gaps)
    listening_signals={"modes":dict(modes),"review":dict(reviewed),"continuations":dict(continuations),
        "confirmed_audio_turns":sum(bool(t.get("airing_completed_at") and t.get("audio")) for t in ts),
        "audio_turns":sum(bool(t.get("audio")) for t in ts),"confirmed_listener_scenes":audio_cues,
        "gap_p90_ms":sorted_gaps[max(0,(9*len(sorted_gaps)+9)//10-1)] if sorted_gaps else None,
        "gap_samples":len(gaps),"acoustic_naturalness":"not_measured"}
    if reviewed["weak"]>=2 and reviewed["weak"]>reviewed["connected"]:
        suggestions.insert(0,"Varias réplicas revisadas no conectan con la idea anterior; escuchar el audio y comprobar qué se dijo, sin asumir que la voz es el problema.")
    return {"version":2,"program_turns":len(ts),"listening_signals":listening_signals,"hosts":hosts,"repetitions":repeat,"planned_pause_ms":average(pauses),
            "complicity_signals":complicity,
            "observed_gap_ms":average(gaps),"observed_gap_samples":len(gaps),"longest_gap_ms":max(gaps) if gaps else None,
            "spoken_reactions":reactions,"autonomous_turns":adapted,"contrast_intentions":contrast,"warm_exchanges":warm_exchanges,"suggestions":suggestions[:5],
            "relationship_state":checkpoint.get("relationship_state") or showrunner.relationship_state(ts),
            "measurement":"Se evalúa el diálogo del programa sin apertura, cierre ni respuestas/puentes de chat. Pausas planificadas y esperas observadas se distinguen; las esperas incluyen pausas manuales. Emociones e intenciones son señales de actuación, no rasgos reales."}

def evolution(evaluations):
    # Recent evidence changes performance suggestions, never editable profiles.
    evaluations=[e for e in evaluations if e.get("program_turns",0)]
    if not evaluations:return {}
    state={"episodes":len(evaluations),"hosts":{},"suggestions":[],
           "relationship_signals":{"contrast_intentions":sum(e.get("contrast_intentions",0) for e in evaluations),"warm_exchanges":sum(e.get("warm_exchanges",0) for e in evaluations)}}
    samples=[e["relationship_state"] for e in evaluations if e.get("relationship_state")]
    if samples:
        state["relationship_baseline"]={k:average([r[k] for r in samples if isinstance(r.get(k),(int,float))]) for k in ("trust","complicity","rivalry")}
        state["relationship_baseline"]={k:v for k,v in state["relationship_baseline"].items() if v is not None}
    for host in HOSTS:
        emotions=Counter();intents=Counter();shares=[]
        for i,e in enumerate(evaluations):
            h=e["hosts"][host];weight=1/(1+i*.25)
            emotions.update({k:v*weight for k,v in h["emotions"].items()})
            intents.update({k:v*weight for k,v in h["intents"].items()})
            if h["word_share"] is not None:shares.append(h["word_share"])
        state["hosts"][host]={"frequent_acting_emotions":[k for k,_ in emotions.most_common(3)],
             "frequent_intentions":[k for k,_ in intents.most_common(3)],"average_word_share":average(shares)}
    for e in evaluations:
        for s in e["suggestions"]:
            if s not in state["suggestions"]:state["suggestions"].append(s)
    state["suggestions"]=state["suggestions"][:5]
    state["note"]="Patrones de actuación observados en emisiones previas; adapta la complicidad y distribución de iniciativa sin cambiar la identidad editable ni fingir recuerdos."
    return state
