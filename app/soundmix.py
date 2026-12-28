"""Voice-first sound policy v2. All decisions are deterministic and local.

The dialogue model supplies semantic anchors; the mixer owns duration,
headroom, timing and continuity. A gain envelope is persisted on the cue
and rendered identically by Web Audio and the server/export.
"""
import re

OVERLAY_MAX_MS=20000
BEAT_MAX_MS=450
STUDIO_BED_MAX_MS=120000
SCENE_BED_MAX_MS=60000
SUSTAINED={"footsteps","rain","wind","heartbeat","clock","forest","night","traffic","motor","suspense","audience_room"}
FOREGROUND={"knock","door_close","object_drop","thunder","switch","creak"}
SENSITIVE=re.compile(r"\b(?:muerte|falleci[a-zó]*|accidente|enferm[a-zó]*|tragedia|desastre|duelo|dolor|violencia|víctima[s]?|abuso|suicidio)\b",re.I)
TRANSITION=re.compile(r"\b(?:al día siguiente|horas después|días después|mucho más tarde|en otro lugar|cambiando de tema|volvamos al estudio)\b",re.I)
MENTION=re.compile(r"\b(?:la palabra|la expresión|el término|el efecto de sonido|el sonido de ejemplo|un ejemplo de|se llama|significa|metáfora|lluvia de ideas|paso a paso)\b",re.I)
UNREALIZED=re.compile(r"\b(?:mañana|más tarde|va a|van a|iba a|está por|estaba por|podría|podrían|tal vez|quizá|ojalá|si acaso)\b",re.I)
HEARD=re.compile(r"\b(?:se oyó|oímos|escuchamos|escuché|oyeron|sonó|resonó|empezó|comenzó|seguía|continuaba|suena|se oía)\b",re.I)


def modern(turn):
    return getattr(turn,"sound_policy_version",None) in {"scene_v1","scene_v2"}


def v2(turn):
    return getattr(turn,"sound_policy_version",None)=="scene_v2"


def safe_studio(turn):
    """A simulated room is presence, not a reaction to news or distress."""
    return (getattr(turn,"studio_audience","off")=="live" and
            turn.genre in {"casual","comedy","audience","storytelling"} and
            turn.dialogue.performance.emotion not in {"sad","afraid","worried","annoyed"} and
            not SENSITIVE.search(turn.dialogue.text))


def semantic_guard(turn,p,source_kind,patterns):
    # Preserve explicitly edited operator annotations (other safety and
    # literal-anchor checks still apply). Don't invent sound for metalinguistic
    # mentions or unrealized actions. Refuse vague topical suggestions.
    if p.reason=="Marca manual del operador" or p.category not in patterns or p.scope=="stop":
        return None
    anchor=p.anchor
    if MENTION.search(anchor):
        return "Mención de una palabra o ejemplo, no un acontecimiento audible"
    if UNREALIZED.search(anchor) and not HEARD.search(anchor):
        return "Evento futuro o hipotético; aún no debe sonar"
    if anchor.rstrip().endswith("?") and not HEARD.search(anchor):
        return "Pregunta sin acontecimiento audible confirmado"
    if source_kind=="topic" and not re.search(patterns[p.category],anchor,re.I) and not HEARD.search(anchor):
        return "Sin acción audible concreta en el ancla del tema"
    return None


def concrete_local(category,text,match):
    fragment=text[max(0,match.start()-65):match.end()+65]
    # Broad lexical matches are insufficient for fallback. The inline
    # semantic model can still select a concrete indirect action.
    evidence={
        "footsteps":r"\b(?:pasos? (?:sonaban|se oían|resonaron|se acercaban)|pisadas|camin[a-zóí]*|corri[a-zóí]*|trota[a-zóí]*|uñas (?:contra|en|sobre)|tic[.… ]+tic)\b",
        "rain":r"\b(?:llov[ií][a-z]*|lluvia (?:caía|golpeaba|sonaba|repicaba)|aguacero|tormenta rugía|gotera[s]?)\b",
        "wind":r"\b(?:viento (?:soplaba|silbaba|rugía|golpeaba)|ráfaga (?:de viento|golpeó)|ventarrón)\b",
        "thunder":r"\b(?:trueno[s]? (?:estalló|retumb[a-zó]*|reson[a-zó]*)|estruendo de la tormenta)\b",
    }.get(category)
    return not evidence or bool(HEARD.search(fragment) or re.search(evidence,fragment,re.I))


def mode(turn,p,scene_bed):
    if scene_bed:return "bed"
    if p.category.startswith("audience_") or p.category in {"laughter","applause"}:
        return "overlay"
    requested=p.mix
    # Even a proposed foreground beat is restricted to a true reveal and
    # a natural post-phrase boundary. The model never controls silence length.
    if (p.placement=="after" and (p.anchor.rstrip().endswith((".","!","?","…")) or
          turn.dialogue.text.endswith(p.anchor)) and
          turn.genre in {"horror","storytelling"} and
          (p.reason=="Marca manual del operador" or p.category in FOREGROUND) and
          (requested=="beat" or requested=="auto" and p.intensity=="accent")):
        return "beat"
    return "overlay"


def bed_limit(turn,cue):
    if not v2(turn):return 30000
    return STUDIO_BED_MAX_MS if cue.category=="audience_room" else SCENE_BED_MAX_MS


def _merge(intervals,gap=0):
    out=[]
    for lo,hi in sorted(intervals):
        if out and lo<=out[-1][1]+gap:out[-1]=(out[-1][0],max(hi,out[-1][1]))
        else:out.append((lo,hi))
    return out


def envelope(cue,events,whisper=False):
    """Relative ms / normalized gain knots. Reduced under BOTH voices,
    with release in real pauses; no pumping between nearby speech segments.
    A finite set of linear ramps is shared by browser, waveform and FFmpeg."""
    total=int(cue.duration_ms)
    if total<=0:return []
    start=cue.start_ms
    factor=.67 if cue.bed else .54 if cue.production=="reaction" else .49
    if whisper:factor*=.8
    factor=round(factor,3)
    attack,release=90,210
    lanes=_merge([(max(-attack,e.start_ms-start),min(total+release,e.end_ms-start))
          for e in events if e.channel and e.start_ms<start+total+attack and e.end_ms>start-release],gap=release+attack)
    # Limit persisted knots (bounded payload even for long narrations).
    while len(lanes)>14:
        i=min(range(len(lanes)-1),key=lambda n:lanes[n+1][0]-lanes[n][1])
        lanes[i:i+2]=[(lanes[i][0],lanes[i+1][1])]
    fi=min(total//3,cue.fade_in_ms if cue.fade_in_ms is not None else 180 if cue.bed else 45)
    fo=min(total//3,cue.fade_out_ms if cue.fade_out_ms is not None else 250 if cue.bed else 120)
    times={0,total,fi,total-fo}
    for a,b in lanes:
        times.update(max(0,min(total,x)) for x in (a-attack,a,b,b+release))
    def duck(t):
        level=1.
        for a,b in lanes:
            if a<=t<=b:level=min(level,factor)
            elif a-attack<t<a:level=min(level,1-(1-factor)*(t-a+attack)/attack)
            elif b<t<b+release:level=min(level,factor+(1-factor)*(t-b)/release)
        return level
    def fade(t):
        return min(1,t/fi if fi else 1,(total-t)/fo if fo else 1)
    return [(t,round(max(0,min(1,duck(t)*fade(t))),4)) for t in sorted(times)]


def value_at(points,ms):
    if not points:return 1.
    if ms<=points[0][0]:return points[0][1]
    for (a,b),(x,y) in zip(points,points[1:]):
        if ms<=x:return b+(y-b)*(ms-a)/(x-a) if x>a else y
    return points[-1][1]


def ffmpeg_volume(points):
    """FFmpeg's frame-evaluated volume equivalent of the persisted knots.
    Only server-validated finite numeric values are interpolated."""
    if not points:return ""
    expr=str(points[-1][1])
    for (a,b),(x,y) in reversed(list(zip(points,points[1:]))):
        if x<=a:continue
        sec=a/1000;end=x/1000
        if b==y:piece=str(b)
        else:piece=f"({b}+({y-b:.8f})*(t-{sec:.3f})/{(x-a)/1000:.3f})"
        expr=f"if(lt(t,{end:.3f}),{piece},{expr})"
    return f",volume='{expr}':eval=frame"
