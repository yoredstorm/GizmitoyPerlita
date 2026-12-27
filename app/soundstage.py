"""Semantic sound direction, calibrated local assets and exact scene timing."""
import hashlib
import json
import logging
import math
import re
from functools import lru_cache
from pathlib import Path

from .models import SoundCue,SoundDirection,SoundReport,TimelineEvent

log=logging.getLogger(__name__)
ROOT=Path(__file__).parent/"assets"/"sfx"
LABELS={"applause":"Aplausos","laughter":"Risas","rain":"Lluvia","wind":"Viento","creak":"Crujidos",
        "footsteps":"Pasos","thunder":"Truenos","heartbeat":"Latidos","knock":"Golpes en la puerta",
        "chime":"Campanilla","room_tone":"Ambiente de cabina","rustle":"Papel y tela"}
PATTERNS={
    "knock":r"\b(?:toc[.… ]+toc|llam(?:aron|ó|aba) a (?:la|nuestra|mi) puerta|golpe[a-zóí]* (?:en |a )?(?:la|mi|nuestra) puerta)\b",
    "footsteps":r"\b(?:paso[s]?|pisada[s]?|uñas|patitas|tic[.… ]+tic|alguien caminaba)\b",
    "creak":r"\b(?:cruji[a-zóí]*|crujido[s]?|rechin[a-zóí]*|chirrid[a-zóí]*|chirr[ií]o)\b",
    "thunder":r"\b(?:trueno[s]?|relámpago[s]?|estruendo de la tormenta)\b",
    "heartbeat":r"\b(?:latido[s]?|corazón (?:latía|acelerado|se aceleraba|golpeaba)|pecho [a-z]*latía)\b",
    "rain":r"\b(?:lluvia|llov[ií][a-z]*|gotera[s]?|aguacero|tormenta rugía)\b",
    "wind":r"\b(?:viento|ventarrón|ráfaga[s]?)\b",
    "rustle":r"\b(?:papel|hoja[s]?|bolsa|frazada|edredón)\b",
}
AMBIENT={"rain","wind","room_tone","heartbeat"}
GAINS={"rain":.15,"wind":.14,"room_tone":.10,"thunder":.17,"heartbeat":.13,"creak":.20,
       "footsteps":.19,"knock":.19,"rustle":.17,"applause":.23,"laughter":.19,"chime":.16}

@lru_cache(maxsize=1)
def catalog():
    try:
        raw=json.loads((ROOT/"manifest.json").read_text())
        return {a["id"]:a for a in raw["assets"] if a["category"] in LABELS
                and re.fullmatch(r"[a-z_]+_[0-9]{2}",a["id"])
                and a["file"]==a["id"]+".mp3" and (ROOT/a["file"]).is_file()}
    except (OSError,ValueError,KeyError,TypeError):
        return {}

def asset_path(asset_id):
    item=catalog().get(asset_id)
    return ROOT/item["file"] if item else None

def public_catalog():
    return {"provider":"ElevenLabs","categories":[{"id":k,"label":v,
        "assets":[{"id":a["id"],"duration_ms":a["duration_ms"],"url":"/assets/sfx/"+a["file"],
                  "loudness_lufs":a.get("loudness_lufs"),"peak_dbfs":a.get("peak_dbfs"),
                  "preview_gain":calibrated_gain(a,"normal",1)} for a in catalog().values() if a["category"]==k]} for k,v in LABELS.items()]}

def calibrated_gain(asset,intensity,level,whisper=False,adjust_db=0):
    """Use measured LUFS and peak; a weak asset can be boosted rather than
    attenuated again. Gain is bounded by its own peak, not a global slider."""
    lufs=asset.get("loudness_lufs");peak=asset.get("peak_dbfs")
    if not isinstance(lufs,(float,int)) or not isinstance(peak,(float,int)) or not math.isfinite(lufs) or not math.isfinite(peak):
        return round(GAINS[asset["category"]]*level,4)
    bed=asset["category"] in AMBIENT
    target=(-34 if bed else -26)+{"subtle":-3,"normal":0,"accent":4}[intensity]
    if whisper:target-=3
    target+=max(-4,min(4,adjust_db))
    peak_limit=-9 if bed else -5
    gain=min(20,10**((target-lufs)/20),10**((peak_limit-peak)/20))
    return round(gain*max(0,min(1,level)),4)

def recent(previous):
    return [{"category":c.category,"anchor":c.anchor_text,"placement":c.placement}
            for t in previous[-4:] for c in getattr(t,"sound_cues",[])][-5:]

def _phrase(text,index):
    # Exact sentence fragment around a lexical fallback. Never rephrase text.
    left=max((m.end() for m in re.finditer(r"[.!?…]\s+",text[:index])),default=0)
    m=re.search(r"[.!?…](?:[»”\"])?(?=\s|$)",text[index:])
    right=index+m.end() if m else len(text)
    phrase=text[left:right].strip()
    return phrase if 0<len(phrase)<=240 and text.count(phrase)==1 else None

def _negated(text,start):
    prefix=text[max(0,start-85):start].casefold()
    clause=re.split(r"[.!?;…]",prefix)[-1]
    return bool(re.search(r"\b(?:no|nunca|ning[uú]n[a-z]*|sin|ni)\b[^.!?;…]{0,65}$",clause))

def local_design(turn,source_kind="topic"):
    """Conservative non-LLM fallback, clearly marked as such."""
    text=turn.dialogue.text
    if turn.action=="intro":
        cat="room_tone" if turn.genre=="horror" else "chime"
        anchor=_phrase(text,0)
        if anchor:return [SoundDirection(category=cat,anchor=anchor,placement="during" if cat=="room_tone" else "before",intensity="normal",reason="Apertura de programa")]
    if turn.action=="outro" and turn.genre not in {"horror","debate"}:
        anchor=_phrase(text,max(0,len(text)-2))
        if anchor:return [SoundDirection(category="applause",anchor=anchor,placement="after",intensity="normal",reason="Cierre de cabina")]
    if turn.action not in {"narrate","banter","resume_guide"}:return []
    if (turn.genre in {"horror","storytelling"} or source_kind=="story") and source_kind!="factual":
        hits=[]
        for cat,pattern in PATTERNS.items():
            for m in re.finditer(pattern,text,re.I):
                if _negated(text,m.start()):continue
                if cat=="footsteps" and re.search(r"\b(?:paso siguiente|primer paso|pasos a seguir|paso a paso)\b",text[max(0,m.start()-10):m.end()+18],re.I):continue
                if cat=="rain" and re.search(r"lluvia de ideas",text,re.I):continue
                anchor=_phrase(text,m.start())
                if anchor:
                    hits.append((m.start(),SoundDirection(category=cat,anchor=anchor,
                        placement="during" if cat in AMBIENT else "after",intensity="normal",reason="Acción o ambiente narrado")))
                    break
        selected=[]
        for _,proposal in sorted(hits,key=lambda x:x[0]):
            if len(selected)>=2:break
            if all(p.anchor!=proposal.anchor for p in selected):selected.append(proposal)
        if selected:return selected
    if turn.genre=="comedy" and turn.dialogue.performance.emotion=="amused":
        anchor=_phrase(text,max(0,len(text)-2))
        if anchor:return [SoundDirection(category="laughter",anchor=anchor,placement="after",intensity="normal",reason="Remate cómico")]
    return []

def _valid(turn,p,source_kind):
    text=turn.dialogue.text
    if text.count(p.anchor)!=1:return "Ancla no literal o ambigua"
    if source_kind=="factual" and p.category not in {"chime","room_tone"}:return "No dramatizar hechos en un programa factual"
    if p.category=="laughter" and (turn.genre in {"horror","debate"} or turn.dialogue.performance.emotion in {"sad","worried","afraid","annoyed"}):
        return "Risa inadecuada al tono"
    if p.category=="applause" and (turn.genre=="horror" or turn.action in {"answer_comment","comment_followup"}):return "Aplausos no apropiados en este contexto"
    if p.category in PATTERNS and _negated(text,text.find(p.anchor)):return "El texto indica ausencia de acción sonora"
    # Also check words inside a quoted sentence, not only before the quote.
    if p.category in PATTERNS:
        for m in re.finditer(PATTERNS[p.category],p.anchor,re.I):
            if _negated(p.anchor,m.start()):return "Acción negada dentro del ancla"
    if p.category=="footsteps" and re.search(r"\b(?:paso siguiente|primer paso|pasos a seguir|paso a paso)\b",p.anchor,re.I):return "Metáfora, no pasos reales"
    if p.category=="rain" and "lluvia de ideas" in p.anchor.casefold():return "Metáfora, no lluvia"
    return None

def choose(turn,previous,episode_id,level=1,prior_ids=(),design=None,source_kind="topic",feedback=()):
    """Map valid semantic instructions to calibrated, rotating local assets.
    No network, no additional TTS, no model-selected arbitrary URLs."""
    text=turn.dialogue.text;last=[c for t in previous for c in getattr(t,"sound_cues",[])]
    proposals=local_design(turn,source_kind) if design is None else design
    cues=[]
    if level<=0:return cues
    for p in proposals[:2]:
        error=_valid(turn,p,source_kind)
        if error:
            if len(turn.sound_report.warnings)<8:turn.sound_report.warnings.append(error)
            continue
        cat=p.category
        # Continuous ambience should not restart every spoken line. A new
        # discrete event may repeat across turns if the model explicitly plans it.
        if any(c.category==cat for t in previous[-1:] for c in t.sound_cues) and (cat in AMBIENT or design is None):
            continue
        if any(c.category==cat for c in cues):continue
        options=sorted([a for a in catalog().values() if a["category"]==cat],key=lambda a:a["id"])
        if not options:
            if len(turn.sound_report.warnings)<8:turn.sound_report.warnings.append("No hay archivos de "+cat)
            continue
        used=[x for x in prior_ids if x.startswith(cat+"_")]+[c.asset_id for c in last if c.category==cat]
        seed=int(hashlib.sha256((episode_id+cat).encode()).hexdigest()[:8],16)
        rotated=options[seed%len(options):]+options[:seed%len(options)]
        unused=[a for a in rotated if a["id"] not in used[-(len(options)-1):]] if len(options)>1 else rotated
        asset=(unused or rotated)[0]
        anchor=text.find(p.anchor);end=anchor+len(p.anchor)
        if any(abs(c.anchor_char-anchor)<8 for c in cues):continue
        ratings=[x["rating"] for x in feedback if x.get("category")==cat and x.get("rating") in {"too_quiet","too_loud"}][:4]
        adjust=(sum(2 if x=="too_quiet" else -2 for x in ratings)/len(ratings)) if ratings else 0
        cues.append(SoundCue(asset_id=asset["id"],category=cat,anchor_char=anchor,anchor_end_char=end,
            anchor_text=p.anchor,placement=p.placement,intensity=p.intensity,reason=p.reason,timing="planned",
            duration_ms=asset["duration_ms"],gain=calibrated_gain(asset,p.intensity,level,turn.dialogue.voice.tone=="whisper",adjust),bed=cat in AMBIENT))
    return sorted(cues,key=lambda c:c.anchor_char)

def _alignment(text,data):
    for key in ("alignment","normalized_alignment"):
        a=(data or {}).get(key) or {}
        chars=a.get("characters",[]);starts=a.get("character_start_times_seconds",[]);ends=a.get("character_end_times_seconds",[])
        if "".join(chars)==text and len(chars)==len(text)==len(starts)==len(ends) and all(isinstance(x,(int,float)) and math.isfinite(x) for x in starts+ends):
            return starts,ends
    return None

def _clock(turn,source_ms,edge="start"):
    """Map timestamp on original main voice onto the edited scene timeline.
    At an interruption, after uses the end of the previous speech; start
    uses the beginning of the resumed speech."""
    events=[e for e in turn.timeline if e.channel=="main"]
    if not events:return None
    for e in events:
        end=e.source_start_ms+e.end_ms-e.start_ms
        if e.source_start_ms<=source_ms<end or (edge=="end" and source_ms==end):
            return e.start_ms+source_ms-e.source_start_ms
    return events[-1].end_ms if source_ms>=events[-1].source_start_ms+events[-1].end_ms-events[-1].start_ms else None

def _insert_rest(turn,at,ms):
    """Insert an exact silent beat into the timeline without cutting a word or
    moving a prior sound. Shift any later voices and effects onto the same clock."""
    if ms<=0:return
    events=[]
    for e in turn.timeline:
        if e.end_ms<=at:events.append(e)
        elif e.start_ms>=at:events.append(e.model_copy(update={"start_ms":e.start_ms+ms,"end_ms":e.end_ms+ms}))
        elif e.channel=="main":
            events.append(e.model_copy(update={"end_ms":at}))
            events.append(e.model_copy(update={"kind":"resume","start_ms":at+ms,"end_ms":e.end_ms+ms,
                                                 "source_start_ms":e.source_start_ms+at-e.start_ms}))
        else:events.append(e.model_copy(update={"end_ms":e.end_ms+ms}))
    # The main and listener lanes remain independent and never overlap.
    events.append(TimelineEvent(kind="pause",character=turn.speaker,start_ms=at,end_ms=at+ms))
    turn.timeline=sorted(events,key=lambda e:e.start_ms)
    turn.timeline_duration_ms=(turn.timeline_duration_ms or 0)+ms

def _rest_for(turn,at,cue):
    # Only use an inserted rest at a natural boundary. Existing reaction
    # pauses are counted first, so we don't create an unnecessary long gap.
    desired=min(cue.duration_ms,1800 if cue.category=="applause" else 1100 if cue.category=="laughter" else 900)
    if desired<250:return 0
    # Never insert inside the other character's speech.
    if any(e.channel=="listener" and e.start_ms<at<e.end_ms for e in turn.timeline):return 0
    upcoming=[e.start_ms for e in turn.timeline if e.channel and e.start_ms>=at]
    available=(min(upcoming)-at) if upcoming else max(0,(turn.timeline_duration_ms or 0)-at)
    if any(e.channel and e.start_ms<at<e.end_ms for e in turn.timeline):available=0
    needed=max(0,desired-available)
    _insert_rest(turn,at,needed)
    cue.hold_ms=needed
    return desired

def place(turn,alignment):
    if not turn.sound_cues:return
    text=turn.dialogue.text;aligned=_alignment(text,alignment);placed=[]
    length=turn.timeline_duration_ms or round(turn.audio.duration_seconds*1000)
    if not turn.timeline_duration_ms:turn.timeline_duration_ms=length
    for cue in turn.sound_cues:
        # Backward compatibility for persisted 1.0 cues: retain the old timing.
        if cue.anchor_end_char is None:
            at=120
            if cue.category=="applause":at=max(0,length-min(cue.duration_ms,2200))
            elif cue.anchor_char and aligned and cue.anchor_char<len(aligned[0]):
                at=_clock(turn,round(aligned[0][cue.anchor_char]*1000)) or 0
            cue.start_ms=max(0,min(at,max(0,length-100)));cue.duration_ms=min(cue.duration_ms,length-cue.start_ms)
            if cue.duration_ms>=100:placed.append(cue)
            continue
        start,end=cue.anchor_char,cue.anchor_end_char
        raw=catalog().get(cue.asset_id);cue.duration_ms=raw["duration_ms"] if raw else cue.duration_ms
        cue.hold_ms=0
        if not (0<=start<end<=len(text)) or text[start:end]!=cue.anchor_text:
            turn.sound_report.warnings.append("El texto cambió después de planificar "+cue.category);continue
        boundary=cue.placement in {"before","during"} and start==0 or cue.placement=="after" and end==len(text)
        if aligned:
            source=round((aligned[1][end-1] if cue.placement=="after" else aligned[0][start])*1000)
            # Find a quiet boundary between punctuation and next word.
            if cue.placement=="after" and end<len(text) and re.search(r"[.!?…][»”\"]?$",text[:end]):
                n=end
                while n<len(text) and text[n].isspace():n+=1
                if n<len(text):source=round((aligned[1][end-1]+max(aligned[1][end-1],aligned[0][n]))*500)
            at=_clock(turn,source,"end" if cue.placement=="after" else "start")
            cue.timing="exact"
        elif boundary:
            at=0 if start==0 and cue.placement in {"before","during"} else turn.timeline_duration_ms
            cue.timing="boundary"
        else:
            turn.sound_report.warnings.append("Sin alineación de caracteres para "+cue.category);continue
        if at is None:
            turn.sound_report.warnings.append("Ancla fuera de la pista de voz: "+cue.category);continue
        at=max(0,min(int(at),turn.timeline_duration_ms))
        if cue.placement=="before":
            at=max(0,at-160)
        hold=0
        if not cue.bed and ((cue.placement=="after" and (end==len(text) or re.search(r"[.!?…][»”\"]?$",text[:end]))) or (cue.placement=="before" and start==0)):
            # Avoid an inserted pause while an earlier effect is still playing.
            if not any(c.start_ms<at<c.start_ms+c.duration_ms for c in placed):
                hold=_rest_for(turn,at,cue)
        cue.start_ms=at
        span=min(cue.duration_ms,turn.timeline_duration_ms-at,hold if hold else 6500 if cue.bed else 2800)
        if span<100:
            turn.sound_report.warnings.append("El efecto no cabe en la escena: "+cue.category);continue
        cue.duration_ms=span
        placed.append(cue)
    turn.sound_cues=placed
    if turn.sound_report.source!="off":
        turn.sound_report.status="partial" if placed and turn.sound_report.warnings else "ready" if placed else "omitted"
        turn.sound_report.warnings=turn.sound_report.warnings[:8]
    log.info("Dirección sonora turno=%s fuente=%s cues=%s",turn.index,turn.sound_report.source,
             [(c.category,c.start_ms,c.duration_ms,c.gain) for c in placed])
