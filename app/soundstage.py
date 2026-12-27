"""Semantic sound direction, calibrated local assets and exact scene timing."""
import hashlib
import json
import logging
import math
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace

from .models import SoundCue,SoundDirection,SoundReport,TimelineEvent

log=logging.getLogger(__name__)
ROOT=Path(__file__).parent/"assets"/"sfx"
LABELS={"applause":"Aplausos","laughter":"Risas","rain":"Lluvia","wind":"Viento","creak":"Crujidos",
        "footsteps":"Pasos","thunder":"Truenos","heartbeat":"Latidos","knock":"Golpes en la puerta",
        "chime":"Campanilla","room_tone":"Ambiente de cabina","rustle":"Papel y tela",
        "door_open":"Puerta abriéndose","door_close":"Puerta cerrándose","scratch":"Arañazos",
        "dog_bark":"Ladridos","dog_whine":"Gemidos caninos","toy_squeak":"Juguete chillón",
        "collar":"Collar y placas","bowl":"Plato y croquetas","clock":"Reloj","object_drop":"Objeto cayendo",
        "switch":"Interruptor","water":"Agua","forest":"Bosque y aves","night":"Noche e insectos",
        "traffic":"Calle y tráfico","motor":"Motor de moto","phone":"Teléfono vibrando","suspense":"Tensión ambiental"}
PATTERNS={
    "knock":r"\b(?:toc[.… ]+toc|llam(?:aron|ó|aba) a (?:la|nuestra|mi) puerta|golpe[a-zóí]* (?:en |a )?(?:la|mi|nuestra) puerta)\b",
    "footsteps":r"\b(?:paso[s]?|pisada[s]?|uñas|patitas|tic[.… ]+tic|alguien caminaba)\b",
    "creak":r"\b(?:cruji[a-zóí]*|crujido[s]?|rechin[a-zóí]*|chirrid[a-zóí]*|chirr[ií]o)\b",
    "thunder":r"\b(?:trueno[s]?|relámpago[s]?|estruendo de la tormenta)\b",
    "heartbeat":r"\b(?:latido[s]?|corazón (?:latía|acelerado|se aceleraba|golpeaba)|pecho [a-z]*latía)\b",
    "rain":r"\b(?:lluvia|llov[ií][a-z]*|gotera[s]?|aguacero|tormenta rugía)\b",
    "wind":r"\b(?:viento|ventarrón|ráfaga[s]?)\b",
    "rustle":r"\b(?:papel|hoja[s]?|bolsa|frazada|edredón)\b",
    "door_open":r"\b(?:abri[óa]|abr[ií]a|abriéndose|abrieron)\b[^.!?;…]{0,44}\b(?:puerta|portón|ventana)\b|\b(?:puerta|portón|ventana)\b[^.!?;…]{0,35}\b(?:se abrió|se abría|se entreabrió)\b",
    "door_close":r"\b(?:cerr[óo]|cerraron|cerraba|cerrándose|azot[óo])\b[^.!?;…]{0,42}\b(?:puerta|portón|ventana)\b|\b(?:puerta|portón|ventana)\b[^.!?;…]{0,35}\b(?:se cerró|se cerraba|dio un portazo)\b|\bportazo\b",
    "scratch":r"\b(?:arañ[óo]|arañaba|arañaron|rasc[óo]|rascaba|rasguños?|arañazos?|uñas raspaban|uñas arañaban)\b",
    "dog_bark":r"\b(?:ladr[óo]|ladraron|ladraba[n]?|se puso a ladrar|se oyó un ladrido|ladridos? (?:se oían|resonaron|sonaron))\b",
    "dog_whine":r"\b(?:gimió|gimieron|gemía|soltó un gemido|emiti[oó] un gemido|llorique[óo]|lloriqueaba)\b",
    "toy_squeak":r"\b(?:juguete|pelota de goma|muñeco)\b[^.!?;…]{0,55}\b(?:chill[óo]|chillido|chirri[óo]|pit[óo]|son[óo]|apret[óo])\b|\b(?:apret[óo]|mordi[óo]|estruj[óo])\b[^.!?;…]{0,38}\b(?:juguete de goma|juguete chillón)\b",
    "collar":r"\b(?:collar|placas?)\b[^.!?;…]{0,45}\b(?:tintine[óo]|tintineaban|son[óo]|sonaban)\b",
    "bowl":r"\b(?:croquetas|comida|pienso)\b[^.!?;…]{0,35}\b(?:cayeron|cayó|repicaron|en el plato|al plato|en el tazón)\b|\b(?:vertió|echó|sirvió)\b[^.!?;…]{0,35}\b(?:croquetas|pienso)\b",
    "clock":r"\b(?:reloj)\b[^.!?;…]{0,50}\b(?:tic.?tac|sonaba|repicaba|marcaba|segundero)\b|\b(?:tic.?tac)\b[^.!?;…]{0,30}\breloj\b",
    "object_drop":r"\b(?:se le cayó|se me cayó|se cayó|cayeron|cayó|dej[óo] caer)\b[^.!?;…]{0,65}\b(?:suelo|piso|losetas|mesa|llaves|objeto|vaso|libro)\b|\b(?:llaves|objeto|vaso|libro)\b[^.!?;…]{0,40}\b(?:cayeron|cayó)\b",
    "switch":r"\b(?:interruptor|apagador)\b[^.!?;…]{0,35}\b(?:clic|pulsó|sonó|accionó)\b|\b(?:pulsó|accionó|presionó|hizo clic)\b[^.!?;…]{0,30}\binterruptor\b",
    "water":r"\b(?:vertió agua|echó agua|sirvió agua|chapote[óo]|chapoteaba|agua (?:corría|salpicó|cayó|goteaba))\b",
    "forest":r"\b(?:pájaros|aves)\b[^.!?;…]{0,40}\b(?:cantaban|cantaron|trinaron|trinaban|se oían)\b",
    "night":r"\b(?:grillos|insectos nocturnos)\b[^.!?;…]{0,40}\b(?:cantaban|sonaban|se oían)\b",
    "traffic":r"\b(?:tráfico|autos|coches)\b[^.!?;…]{0,40}\b(?:se oía[n]?|pasaban|rugían|pasó|ruido)\b|\bruido (?:lejano )?de (?:autos|tráfico)\b",
    "motor":r"\b(?:motor|moto|motocicleta)\b[^.!?;…]{0,45}\b(?:arranc[óo]|rugía|se encendió|ronroneaba|aceler[óo])\b|\b(?:arranc[óo]|encendió)\b[^.!?;…]{0,35}\b(?:la moto|el motor)\b",
    "phone":r"\b(?:celular|teléfono|móvil)\b[^.!?;…]{0,35}\b(?:vibr[óo]|vibraba|zumb[óo]|zumbaba)\b",
    "suspense":r"\b(?:me quedé petrificado|se me heló la sangre|un escalofrío me recorrió|el frío me recorrió la espalda|se me atascó el aire|me quedé helado)\b",
}
AMBIENT={"rain","wind","room_tone","heartbeat","clock","forest","night","traffic","suspense"}
GAINS={"rain":.15,"wind":.14,"room_tone":.10,"thunder":.17,"heartbeat":.13,"creak":.20,
       "footsteps":.19,"knock":.19,"rustle":.17,"applause":.23,"laughter":.19,"chime":.16}
GAINS.update({cat:(.13 if cat in AMBIENT else .19) for cat in LABELS if cat not in GAINS})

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
    target=(-32 if bed else -24)+{"subtle":-3,"normal":0,"accent":4}[intensity]
    if whisper:target-=3
    target+=max(-4,min(4,adjust_db))
    peak_limit=-12 if bed else -7
    gain=min(20,10**((target-lufs)/20),10**((peak_limit-peak)/20))
    return round(gain*max(0,min(1,level)),4)

def clip_calibration(asset,cue,span,over_voice=False,whisper=False):
    """Calibrate the actual audible excerpt, including its leading trim.
    Conservative sample-peak ceiling retains headroom for the speech bus."""
    profiles=asset.get("clip_levels_dbfs",[])
    if cue.calibration_level is None:
        return
    level=cue.calibration_level
    if not profiles or cue.source_start_ms!=asset.get("playback_start_ms",0):
        cue.gain=round(calibrated_gain(asset,cue.intensity,level,whisper,cue.calibration_adjust_db)*(.75 if over_voice and not cue.bed else 1),4)
        return
    _,rms,peak=next((p for p in profiles if p[0]>=span),profiles[-1])
    target=(-29 if over_voice else -26) if cue.bed else (-25 if over_voice else -22)
    target+= {"subtle":-3,"normal":0,"accent":3}[cue.intensity]+cue.calibration_adjust_db
    if whisper:target-=2
    ceiling=(-10 if cue.bed else -8 if over_voice else -5)
    gain=min(20,10**((target-rms)/20),10**((ceiling-peak)/20))*level
    cue.gain=round(gain,4)
    if cue.gain>0:
        db=20*math.log10(cue.gain)
        cue.estimated_rms_dbfs=round(rms+db,1)
        cue.estimated_peak_dbfs=round(peak+db,1)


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

def _denied_match(match):
    return bool(re.search(r"\b(?:no|nunca|ning[uú]n[a-z]*|sin|ni)\b",match.group(),re.I))

def _hypothetical(text,start):
    clause=re.split(r"[.!?;…]",text[max(0,start-100):start].casefold())[-1]
    return bool(re.search(r"\b(?:si|podr[ií]a[n]?|quiz[aá]s?|tal vez|supongamos|imagina(?:mos)?|ojal[aá])\b[^.!?;…]{0,75}$",clause))

# New Foley categories require explicit audible actions; generic nouns do
# not trigger effects in a casual discussion.
FOLEY={"door_open","door_close","scratch","dog_bark","dog_whine","toy_squeak","collar","bowl",
       "clock","object_drop","switch","water","forest","night","traffic","motor","phone"}

def local_design(turn,source_kind="topic",*,body_only=False):
    """Conservative non-LLM fallback, clearly marked as such."""
    text=turn.dialogue.text
    if turn.action=="intro" and not body_only:
        cat="room_tone" if turn.genre=="horror" else "chime"
        anchor=_phrase(text,0)
        if anchor:return [SoundDirection(category=cat,anchor=anchor,placement="during" if cat=="room_tone" else "before",intensity="normal",reason="Apertura de programa")]
    if turn.action=="outro" and not body_only and turn.genre not in {"horror","debate"}:
        anchor=_phrase(text,max(0,len(text)-2))
        if anchor:return [SoundDirection(category="applause",anchor=anchor,placement="after",intensity="normal",reason="Cierre de cabina")]
    if turn.action not in {"narrate","banter","resume_guide"}:return []
    if source_kind!="factual" and turn.genre not in {"debate","audience"}:
        hits=[]
        narrative=turn.genre in {"horror","storytelling"} or source_kind=="story"
        for cat,pattern in PATTERNS.items():
            if cat=="suspense" and not (turn.genre=="horror" and source_kind=="story"):continue
            if not narrative and cat not in FOLEY:continue
            # Don't auto-foley a pet vocalization if the actor wasn't a dog.
            for m in re.finditer(pattern,text,re.I):
                if _negated(text,m.start()) or _hypothetical(text,m.start()) or _denied_match(m):continue
                if cat=="dog_whine" and not re.search(r"\b(?:perr[oa]s?|chihuahuas?|gizmito|gizmo|perlita)\b",text,re.I):continue
                if cat=="footsteps" and re.search(r"\breloj\b",text[max(0,m.start()-55):m.end()+40],re.I):continue
                if cat=="footsteps" and re.search(r"\b(?:paso siguiente|primer paso|próximo paso|siguiente paso|pasos a seguir|paso a paso|paso importante|paso necesario|dar un paso adelante)\b",text[max(0,m.start()-10):m.end()+18],re.I):continue
                if cat=="rain" and re.search(r"lluvia de ideas",text,re.I):continue
                anchor=_phrase(text,m.start())
                if anchor:
                    hits.append((m.start(),SoundDirection(category=cat,anchor=anchor,
                        placement="during" if cat in AMBIENT else "after",intensity="subtle" if cat in AMBIENT else "normal",reason="Refuerzo local: acción o ambiente narrado")))
                    break
        selected=[]
        # Prefer specific Foley to generic rustle/creak/footsteps on the same phrase.
        for _,proposal in sorted(hits,key=lambda x:(x[1].category not in FOLEY,x[0])):
            if len(selected)>=2:break
            if all(p.anchor!=proposal.anchor for p in selected):selected.append(proposal)
        if selected:return sorted(selected,key=lambda p:text.index(p.anchor))
    if not body_only and turn.genre=="comedy" and turn.dialogue.performance.emotion=="amused":
        anchor=_phrase(text,max(0,len(text)-2))
        if anchor:return [SoundDirection(category="laughter",anchor=anchor,placement="after",intensity="normal",reason="Remate cómico")]
    return []

def _valid(turn,p,source_kind):
    text=turn.dialogue.text
    if text.count(p.anchor)!=1:return "Ancla no literal o ambigua"
    if source_kind=="factual" and p.category not in {"chime","room_tone"}:return "No dramatizar hechos en un programa factual"
    if p.category=="laughter" and (turn.genre in {"horror","debate"} or turn.dialogue.performance.emotion in {"sad","worried","afraid","annoyed"}):
        return "Risa inadecuada al tono"
    if turn.action in {"answer_comment","comment_followup"} and p.category not in {"chime","room_tone","laughter"}:return "La respuesta al público prioriza la voz"
    if p.category=="applause" and (turn.genre=="horror" or turn.action in {"answer_comment","comment_followup"}):return "Aplausos no apropiados en este contexto"
    if p.category in PATTERNS and (_negated(text,text.find(p.anchor)) or _hypothetical(text,text.find(p.anchor))):return "Acción negada o hipotética"
    # Also check words inside a quoted sentence, not only before the quote.
    if p.category in PATTERNS:
        for m in re.finditer(PATTERNS[p.category],p.anchor,re.I):
            if _negated(p.anchor,m.start()) or _hypothetical(p.anchor,m.start()) or _denied_match(m):return "Acción negada o hipotética dentro del ancla"
    if p.category=="footsteps" and re.search(r"\b(?:paso siguiente|primer paso|próximo paso|siguiente paso|pasos a seguir|paso a paso|paso importante|paso necesario|dar un paso adelante)\b",p.anchor,re.I):return "Metáfora, no pasos reales"
    if p.category=="rain" and "lluvia de ideas" in p.anchor.casefold():return "Metáfora, no lluvia"
    if p.category=="suspense" and not (turn.genre=="horror" and source_kind=="story"):return "Tensión sonora reservada para ficción de terror"
    return None

def balance(turn, previous, proposals, source_kind, *, fill=False):
    """Voice-first density budget shared by planning and runtime.

    The most recent three dialogue lines may carry at most three effects
    in narrative, two in casual and one in factual/serious discussions.
    Missing slots are NOT filled for their own sake.
    """
    if turn.action not in {"narrate","banter","resume_guide"}:
        candidates=proposals or []
        return [p for p in candidates if not _valid(turn,p,source_kind)][:1]
    recent=[p for t in previous[-3:] for p in getattr(t,"sound_cues",[])]
    narrative=turn.genre in {"horror","storytelling"} or source_kind=="story"
    limit=1 if source_kind=="factual" or turn.genre=="debate" else 3 if narrative else 2
    budget=max(0,limit-len(recent))
    if not budget:return []
    candidates=[p for p in (proposals or []) if not _valid(turn,p,source_kind)]
    if not candidates and fill:
        candidates=[p for p in local_design(turn,source_kind,body_only=True) if not _valid(turn,p,source_kind)]
    accepted=[]
    text=turn.dialogue.text
    for p in candidates:
        if len(accepted)>=min(2,budget):break
        if p.category in AMBIENT|{"laughter","applause","chime"} and any(c.category==p.category for c in recent):continue
        if any(c.category==p.category for c in (getattr(previous[-1],"sound_cues",[]) if previous else [])):continue
        if accepted and (len(text)<110 or any(abs(text.index(c.anchor)-text.index(p.anchor))<45 for c in accepted)):continue
        if accepted and p.category in AMBIENT and any(c.category in AMBIENT for c in accepted):continue
        accepted.append(p)
    return sorted(accepted,key=lambda p:text.index(p.anchor))

def enrich_script(draft, request, *, fill=True):
    """Sound design is part of editorial preproduction, not a new LLM call.
    A locally identified action is marked as such; operator edits may opt
    out using [] when saving. Never alter spoken text."""
    previous=[]
    for segment in draft.segments:
        for idx,line in enumerate(segment.lines):
            action="intro" if segment.phase=="opening" and idx==0 else "outro" if segment.phase=="closing" and idx==len(segment.lines)-1 else "narrate" if idx%2==0 else "banter"
            turn=SimpleNamespace(action=action,genre=request.genre,dialogue=SimpleNamespace(
                text=line.text,performance=SimpleNamespace(emotion=line.emotion)))
            design=line.sound_design
            missing=design is None
            if missing:
                design=local_design(turn,request.source_kind,body_only=segment.phase=="body")
            # Prefer distinct concrete sounds rather than the generic bed
            # in opening/closing; cap them across both hosts.
            if segment.phase!="body" and action not in {"intro","outro"} and not line.sound_design:design=[]
            design=balance(turn,previous,design,request.source_kind,fill=(fill or missing) and segment.phase=="body")
            line.sound_design=design
            previous.append(SimpleNamespace(sound_cues=design))
    return draft

def choose(turn,previous,episode_id,level=1,prior_ids=(),design=None,source_kind="topic",feedback=()):
    """Map valid semantic instructions to calibrated, rotating local assets.
    No network, no additional TTS, no model-selected arbitrary URLs."""
    text=turn.dialogue.text;last=[c for t in previous for c in getattr(t,"sound_cues",[])]
    proposals=local_design(turn,source_kind) if design is None else design
    cues=[]
    turn.sound_report.requested=len(proposals)
    turn.sound_report.selected=0
    if level<=0:
        turn.sound_report.reason="Nivel de efectos configurado en cero."
        turn.sound_report.placed=0
        return cues
    for p in proposals[:2]:
        error=_valid(turn,p,source_kind)
        if error and len(turn.sound_report.warnings)<8:turn.sound_report.warnings.append(error)
    proposals=balance(turn,previous,proposals,source_kind)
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
        offset=asset.get("playback_start_ms",0)
        cue=SoundCue(asset_id=asset["id"],category=cat,anchor_char=anchor,anchor_end_char=end,
            anchor_text=p.anchor,placement=p.placement,intensity=p.intensity,reason=p.reason,timing="planned",
            duration_ms=max(0,asset["duration_ms"]-offset),gain=calibrated_gain(asset,p.intensity,level,turn.dialogue.voice.tone=="whisper",adjust),bed=cat in AMBIENT,
            source_start_ms=offset,calibration_level=level,calibration_adjust_db=adjust)
        clip_calibration(asset,cue,min(cue.duration_ms,6500 if cue.bed else 2800),whisper=turn.dialogue.voice.tone=="whisper")
        cues.append(cue)
    turn.sound_report.selected=len(cues)
    if not cues:turn.sound_report.placed=0
    if len(cues)<turn.sound_report.requested and not turn.sound_report.warnings:
        turn.sound_report.warnings.append("Propuestas descartadas por densidad, repetición o pertinencia.")
    return sorted(cues,key=lambda c:c.anchor_char)

def _alignment(text,data):
    for key in ("alignment","normalized_alignment"):
        a=(data or {}).get(key) or {}
        chars=a.get("characters",[]);starts=a.get("character_start_times_seconds",[]);ends=a.get("character_end_times_seconds",[])
        if "".join(chars)==text and len(chars)==len(text)==len(starts)==len(ends) and all(isinstance(x,(int,float)) and math.isfinite(x) for x in starts+ends):
            return starts,ends
    return None

def _words_with_indices(chars):
    # Preserve an index into the provider's timing array for each word.
    # Punctuation, whitespace and case may differ between normalizations.
    chars=list(chars)
    joined=""; mapping=[]
    for i,char in enumerate(chars):
        normalized="".join(c for c in unicodedata.normalize("NFKD",char.casefold()) if not unicodedata.combining(c))
        joined+=normalized;mapping.extend([i]*len(normalized))
    return [(m.group(),mapping[m.start()],mapping[m.end()-1]) for m in re.finditer(r"[^\W_]+",joined,flags=re.UNICODE)]

def _normalized_anchor(text, anchor, data, placement):
    wanted=[w for w,_,_ in _words_with_indices(anchor)]
    # One-word anchors are too ambiguous after normalization.
    if len(wanted)<2:return None
    original=_words_with_indices(text)
    words=[w for w,_,_ in original]
    if sum(words[i:i+len(wanted)]==wanted for i in range(len(words)-len(wanted)+1))!=1:return None
    for key in ("alignment","normalized_alignment"):
        a=(data or {}).get(key) or {}
        chars=a.get("characters",[]);starts=a.get("character_start_times_seconds",[]);ends=a.get("character_end_times_seconds",[])
        if not chars or len(chars)!=len(starts) or len(chars)!=len(ends) or not all(isinstance(c,str) for c in chars):continue
        if not all(isinstance(x,(int,float)) and math.isfinite(x) for x in starts+ends):continue
        if any(not 0<=lo<=hi for lo,hi in zip(starts,ends)) or any(lo>hi for lo,hi in zip(starts,starts[1:])):continue
        aligned=_words_with_indices(chars);tokens=[w for w,_,_ in aligned]
        matches=[i for i in range(len(tokens)-len(wanted)+1) if tokens[i:i+len(wanted)]==wanted]
        if len(matches)!=1:continue
        i=matches[0];j=i+len(wanted)-1
        return round(1000*(ends[aligned[j][2]] if placement=="after" else starts[aligned[i][1]]))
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
    desired=min(cue.duration_ms,1800 if cue.category=="applause" else 1100 if cue.category=="laughter" else ({"subtle":450,"normal":1400,"accent":1800} if turn.genre in {"horror","storytelling"} else {"subtle":350,"normal":1000,"accent":1400})[cue.intensity])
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
    if not turn.sound_cues:
        if turn.sound_report.source!="off":turn.sound_report.placed=0
        return
    turn.sound_report.selected=len(turn.sound_cues)
    text=turn.dialogue.text;aligned=_alignment(text,alignment);placed=[]
    length=turn.timeline_duration_ms or round(turn.audio.duration_seconds*1000)
    if not turn.timeline_duration_ms:turn.timeline_duration_ms=length
    for cue in sorted(turn.sound_cues,key=lambda c:c.anchor_char):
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
        raw=catalog().get(cue.asset_id);cue.duration_ms=max(0,raw["duration_ms"]-cue.source_start_ms) if raw else cue.duration_ms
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
            source=_normalized_anchor(text,cue.anchor_text,alignment,cue.placement)
            if source is None:
                turn.sound_report.warnings.append("Sin alineación segura para "+cue.category);continue
            at=_clock(turn,source,"end" if cue.placement=="after" else "start")
            cue.timing="normalized"
        if at is None:
            turn.sound_report.warnings.append("Ancla fuera de la pista de voz: "+cue.category);continue
        at=max(0,min(int(at),turn.timeline_duration_ms))
        if cue.placement=="before":
            at=max(0,at-160)
        # One sound layer at a time. If a previous cue is still playing,
        # trim its tail (not the voice or the time of this new anchor).
        for old in placed:
            if old.start_ms<=at<old.start_ms+old.duration_ms:
                old.duration_ms=at-old.start_ms
        placed=[c for c in placed if c.duration_ms>=100]
        hold=0
        if not cue.bed and ((cue.placement=="after" and (end==len(text) or re.search(r"[.!?…][»”\"]?$",text[:end]))) or (cue.placement=="before" and start==0)):
            # Avoid an inserted pause while an earlier effect is still playing.
            if not any(c.hold_ms for c in placed) and not any(c.start_ms<at<c.start_ms+c.duration_ms for c in placed):
                hold=_rest_for(turn,at,cue)
        cue.start_ms=at
        span=min(cue.duration_ms,turn.timeline_duration_ms-at,hold if hold else 6500 if cue.bed else 2800)
        if span<100:
            turn.sound_report.warnings.append("El efecto no cabe en la escena: "+cue.category);continue
        cue.duration_ms=span
        # Voice priority in both browser and export: cues intersecting an
        # actual speech lane are attenuated, while a deliberate pause keeps
        # the original calibrated level. Ambience is already mixed low.
        placed.append(cue)
    # Calibrate after all overlaps/trims are known, including trimmed prior cues.
    for cue in placed:
        raw=catalog().get(cue.asset_id)
        overlap=any(e.channel and e.start_ms<cue.start_ms+cue.duration_ms and e.end_ms>cue.start_ms for e in turn.timeline)
        if raw and cue.calibration_level is not None:
            clip_calibration(raw,cue,cue.duration_ms,overlap,turn.dialogue.voice.tone=="whisper")
        elif cue.anchor_end_char is not None and not cue.bed and overlap:
            cue.gain=round(cue.gain*.50,4)
    turn.sound_cues=placed
    turn.sound_report.placed=len(placed)
    if turn.sound_report.source!="off":
        turn.sound_report.status="partial" if placed and turn.sound_report.warnings else "ready" if placed else "omitted"
        turn.sound_report.warnings=turn.sound_report.warnings[:8]
    log.info("Dirección sonora turno=%s fuente=%s cues=%s",turn.index,turn.sound_report.source,
             [(c.category,c.start_ms,c.duration_ms,c.gain) for c in placed])
