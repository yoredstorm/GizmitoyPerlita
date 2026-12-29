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
from .playback import effective_turn_pause
from . import soundmix

log=logging.getLogger(__name__)
ROOT=Path(__file__).parent/"assets"/"sfx"
LABELS={"applause":"Aplausos","laughter":"Risas","rain":"Lluvia","wind":"Viento","creak":"Crujidos",
        "footsteps":"Pasos","thunder":"Truenos","heartbeat":"Latidos","knock":"Golpes en la puerta",
        "chime":"Campanilla","room_tone":"Ambiente de cabina","rustle":"Papel y tela",
        "door_open":"Puerta abriéndose","door_close":"Puerta cerrándose","scratch":"Arañazos",
        "dog_bark":"Ladridos","dog_whine":"Gemidos caninos","toy_squeak":"Juguete chillón",
        "collar":"Collar y placas","bowl":"Plato y croquetas","clock":"Reloj","object_drop":"Objeto cayendo",
        "switch":"Interruptor","water":"Agua","forest":"Bosque y aves","night":"Noche e insectos",
        "traffic":"Calle y tráfico","motor":"Motor de moto","phone":"Teléfono vibrando","suspense":"Tensión ambiental",
        "audience_open":"Público · bienvenida","audience_close":"Público · despedida","audience_applause":"Público · aplausos breves",
        "audience_laugh":"Público · risas","audience_gasp":"Público · sorpresa","audience_cheer":"Público · celebración","audience_room":"Público · murmullo de estudio"}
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
AMBIENT={"rain","wind","room_tone","heartbeat","clock","forest","night","traffic","suspense","audience_room"}
LOOPABLE={"rain","wind","room_tone","forest","night","traffic","audience_room"}
AUDIENCE_REACTIONS={"audience_applause","audience_laugh","audience_gasp","audience_cheer"}
AUDIENCE_PRODUCTION={"audience_open","audience_close","audience_room"}
AUDIENCE_COOLDOWN_MS=18000
GLOBAL_COOLDOWN_MS=8000
ASSET_COOLDOWN_MS=30000
MAX_BED_MS=30000
NARRATIVE_ACTIONS={"narrate","banter","resume_guide"}
SILENCE=re.compile(r"\b(?:silencio absoluto|todo (?:quedó|estaba) en silencio|cesó la lluvia|dejó de llover|el viento (?:cesó|amainó)|se apagaron los sonidos|no se oía nada)\b",re.I)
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
                  "scene_loop":bool(a.get("scene_loop")),"preview_gain":calibrated_gain(a,"normal",1)} for a in catalog().values() if a["category"]==k]} for k,v in LABELS.items()]}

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
    if cue.production=="room":target=-36+cue.calibration_adjust_db
    ceiling=(-10 if cue.bed else -8 if over_voice else -5)
    gain=min(20,10**((target-rms)/20),10**((ceiling-peak)/20))*level
    cue.gain=round(gain,4)
    if cue.gain>0:
        db=20*math.log10(cue.gain)
        cue.estimated_rms_dbfs=round(rms+db,1)
        cue.estimated_peak_dbfs=round(peak+db,1)


def recent(previous):
    return [{"category":c.category,"anchor":c.anchor_text,"placement":c.placement,"mix":c.mix_mode}
            for t in previous[-6:] for c in getattr(t,"sound_cues",[]) if not c.continuation][-6:]


def context_state(previous):
    """Only recent actual or sequentially prepared cues; no future story."""
    if not previous:return {}
    t=previous[-1]
    return {"active":[{"category":c.category,"kind":"ambiente" if c.loop_length_ms else "cola",
                       "remaining_ms":c.remaining_ms}
                      for c in t.sound_cues if c.loop_length_ms or c.remaining_ms],
            "planned":not bool(t.audio),"last_sounds":recent(previous),"last_turn":t.index,
            "note":"No vuelvas a disparar una acción solo porque el siguiente presentador reacciona a ella."}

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
                if soundmix.v2(turn) and not soundmix.concrete_local(cat,text,m):continue
                if cat=="footsteps" and re.search(r"\breloj\b",text[max(0,m.start()-55):m.end()+40],re.I):continue
                if cat=="footsteps" and re.search(r"\b(?:paso siguiente|primer paso|próximo paso|siguiente paso|pasos a seguir|paso a paso|paso importante|paso necesario|dar un paso adelante)\b",text[max(0,m.start()-10):m.end()+18],re.I):continue
                if cat=="rain" and re.search(r"lluvia de ideas",text,re.I):continue
                if cat=="rustle" and not re.search(r"\b(?:cruj[a-zíó]*|arrug[a-zó]*|roz[a-zó]*|susurr[a-zó]*|agit[a-zó]*|sacudi[a-zó]*|revolvi[a-zó]*|rasg[a-zó]*|envolvi[a-zó]*|abri[óo]|desliz[a-zó]*|ruido|sonido)\b",text[max(0,m.start()-50):m.end()+55],re.I):continue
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

def audience_mode(request):
    """The audience is theatrical sound design, never actual viewers.
    Auto is restrained for horror, debate and factual programmes."""
    mode=getattr(request,"audience_mode","off")
    if mode=="off":return "off"
    serious=request.genre in {"horror","debate"} or request.source_kind=="factual"
    literal_story=request.source_mode in {"story_read","story_adapt"}
    if mode=="auto":
        if serious:return "off"
        if literal_story or request.genre=="storytelling" or request.source_kind=="story":return "bookends"
        return "live"
    return "bookends" if serious or literal_story or mode=="bookends" else "live"

def _audience_reaction_ok(turn,category,source_kind,anchor):
    if getattr(turn,"studio_audience","off")!="live" or turn.action not in NARRATIVE_ACTIONS:
        return False
    if turn.genre not in {"casual","comedy","audience","storytelling"} or source_kind=="factual":return False
    emotion=turn.dialogue.performance.emotion
    if emotion in {"sad","worried","afraid","annoyed"}:return False
    if re.search(r"\b(?:muerte|falleci[a-zó]*|accidente|enferm[a-zó]*|tragedia|desastre|dolor|violencia|víctima[s]?|abuso|suicidio)\b",turn.dialogue.text,re.I):return False
    if category=="audience_laugh":return emotion=="amused"
    if category=="audience_gasp":return emotion=="surprised"
    # Applause or cheers only for a personal, harmless achievement; never
    # manufacture approval for a claim or a viewer's message.
    return emotion in {"happy","amused","relieved","surprised"} and bool(re.search(
        r"\b(?:lo logramos|lo logré|ganamos|gané|felicitaciones|felicidades|celebramos|cumpleaños|aniversario|qué alegría|conseguimos|conseguí|por fin lo hice|bravo|bien hecho)\b",anchor,re.I))

def _bookend_anchor(text,end=False):
    words=list(re.finditer(r"\S+",text))
    for n in range(min(len(words),10),0,-1):
        group=words[-n:] if end else words[:n]
        anchor=text[group[0].start():group[-1].end()]
        if len(anchor)<=240 and text.count(anchor)==1:return anchor
    return text if len(text)<=240 else None

def production_design(turn,proposals,source_kind):
    """Local format layer: no tokens, no dependence on model bookends.
    It respects manual narrative cues and allows silence in the story."""
    mode=getattr(turn,"studio_audience","off")
    original=[p for p in proposals if p.category not in AUDIENCE_PRODUCTION]
    if mode=="off":return [p for p in original if p.category not in AUDIENCE_REACTIONS]
    text=turn.dialogue.text
    action=turn.action
    if action in {"intro","outro"}:
        end=action=="outro";anchor=_bookend_anchor(text,end)
        if anchor:
            return [SoundDirection(category="audience_close" if end else "audience_open",
                anchor=anchor,placement="after" if end else "before",intensity="accent",
                reason="Producción: despedida con público simulado" if end else "Producción: bienvenida con público simulado")]
    # Do not manufacture audience approval of chat or factual/serious statements.
    if mode!="live" or action not in NARRATIVE_ACTIONS:
        return [p for p in original if p.category not in AUDIENCE_REACTIONS|{"applause","laughter"}]
    design=[]
    for p in original:
        if p.category in {"applause","laughter"} and p.reason!="Marca manual del operador":
            cat="audience_applause" if p.category=="applause" else "audience_laugh"
            p=p.model_copy(update={"category":cat,"asset_id":None,"placement":"after"})
        if p.category in AUDIENCE_REACTIONS:
            if not _audience_reaction_ok(turn,p.category,source_kind,p.anchor):continue
            p=p.model_copy(update={"placement":"after","scope":"moment"})
        design.append(p)
    # Natural non-verbal public response when the performance itself gives
    # a strong signal, even if an autonomous model omitted a sound annotation.
    # Explicit scene action wins; no universal laugh track.
    if not any(p.category not in AMBIENT for p in design) and source_kind=="topic":
        anchor=_bookend_anchor(text,True)
        emotion=turn.dialogue.performance.emotion
        gesture=getattr(turn.dialogue.performance,"gesture",None)
        cat="audience_laugh" if emotion=="amused" and gesture=="laugh" else "audience_cheer" if emotion in {"happy","relieved"} else "audience_gasp" if emotion=="surprised" and re.search(r"¡|!",text) else None
        if cat and anchor and _audience_reaction_ok(turn,cat,source_kind,anchor):
            design.append(SoundDirection(category=cat,anchor=anchor,placement="after",intensity="subtle",scope="moment",
                     reason="Producción: reacción de público simulada acorde a la actuación"))
    # Presence of a studio, not a new narrative cue every line. A narrated
    # ambience always wins and the low studio bed is never used in a story.
    if source_kind=="topic" and (not soundmix.v2(turn) or soundmix.safe_studio(turn)) and not any(p.category in AMBIENT or p.scope=="stop" for p in design):
        anchor=_bookend_anchor(text)
        if anchor:design.append(SoundDirection(category="audience_room",anchor=anchor,placement="during",
                    intensity="subtle",scope="scene",reason="Producción: ambiente suave de estudio con público simulado"))
    return design

def _valid(turn,p,source_kind):
    text=turn.dialogue.text
    if text.count(p.anchor)!=1:return "Ancla no literal o ambigua"
    if p.asset_id:
        asset=catalog().get(p.asset_id)
        if not asset or asset["category"]!=p.category:return "Variante no disponible para esta categoría"
    if p.category in AUDIENCE_PRODUCTION:
        mode=getattr(turn,"studio_audience","off")
        allowed=(p.category=="audience_open" and turn.action=="intro" or p.category=="audience_close" and turn.action=="outro") if p.category!="audience_room" else mode=="live" and turn.action in NARRATIVE_ACTIONS
        return None if mode!="off" and allowed and p.reason.startswith("Producción:") else "El ambiente y las cortinas del público los dirige el motor"
    if p.category in AUDIENCE_REACTIONS:
        return None if _audience_reaction_ok(turn,p.category,source_kind,p.anchor) and p.scope!="stop" else "Reacción de público no apropiada para este momento o formato"
    if p.scope=="stop":
        return None if p.category in LOOPABLE and source_kind!="factual" and turn.action in NARRATIVE_ACTIONS else "Silencio de ambiente fuera de contexto"
    if p.scope=="scene" and p.category not in LOOPABLE:return "Solo un ambiente de escenario puede continuar en bucle"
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
    return soundmix.semantic_guard(turn,p,source_kind,PATTERNS) if soundmix.v2(turn) else None

def balance(turn, previous, proposals, source_kind, *, fill=False):
    """Voice-first density budget shared by planning and runtime.

    The most recent three dialogue lines may carry at most three effects
    in narrative, two in casual and one in factual/serious discussions.
    Missing slots are NOT filled for their own sake.
    """
    if turn.action not in {"narrate","banter","resume_guide"}:
        candidates=proposals or []
        return [p for p in candidates if not _valid(turn,p,source_kind)][:1]
    stops=[p for p in (proposals or []) if p.scope=="stop" and not _valid(turn,p,source_kind)]
    if stops:return stops[:1]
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

MARKER=re.compile(r"\[(amb|sfx):([^\]\n]*)\]",re.I)
def parse_script_markers(text):
    """Operator-only editor notation. Clean text never sends markup to TTS.
    Markers use actual catalog IDs or category names, not invented file paths."""
    matches=list(MARKER.finditer(text))
    if not matches:
        if re.search(r"\[(?:amb|sfx):",text,re.I):raise ValueError("Marca sonora incompleta.")
        return text,None
    if len(matches)>2:raise ValueError("Usa como máximo dos marcas sonoras por intervención.")
    clean=MARKER.sub("",text)
    tidy=lambda t:re.sub(r"[ \t]{2,}"," ",t).strip()
    clean=tidy(clean)
    if re.search(r"\[(?:amb|sfx):",clean,re.I):raise ValueError("Marca sonora incompleta.")
    if not clean:raise ValueError("Una marca sonora necesita texto hablado para sincronizarse.")
    directions=[]
    for match in matches:
        kind,id=match.group(1).lower(),match.group(2).strip().lower()
        head=tidy(MARKER.sub("",text[:match.start()]))
        at=min(len(head),len(clean))
        stop=kind=="amb" and id in {"silencio","silence"}
        asset=catalog().get(id)
        category="room_tone" if stop else asset["category"] if asset else id
        if category not in LABELS or (kind=="amb")!=(category in AMBIENT):
            raise ValueError("Marca sonora desconocida o de tipo incorrecto: "+id[:50]+". Consulta la biblioteca.")
        if kind=="amb" and not stop and category not in LOOPABLE:scope="moment"
        else:scope="stop" if stop else "scene" if kind=="amb" else "moment"
        words=list(re.finditer(r"\S+",clean[:at] if at else clean))
        anchor=None
        for n in range(min(8,len(words)),0,-1):
            piece=words[-n:] if at else words[:n]
            candidate=(clean[:at] if at else clean)[piece[0].start():piece[-1].end()]
            if len(candidate)<=240 and candidate and clean.count(candidate)==1:
                anchor=candidate;break
        if not anchor:raise ValueError("No hay un ancla de texto única cerca de la marca sonora.")
        directions.append(SoundDirection(category=category,asset_id=id if asset else None,
            anchor=anchor,placement="after" if at else "during" if kind=="amb" else "before",
            intensity="subtle" if kind=="amb" else "normal",scope=scope,reason="Marca manual del operador"))
    if len([p for p in directions if p.category in AMBIENT])>1 or len([p for p in directions if p.category not in AMBIENT])>1:
        raise ValueError("Usa como máximo un ambiente y un efecto puntual por intervención.")
    return clean,directions


def enrich_script(draft, request, *, fill=True):
    """Sound design is part of editorial preproduction, not a new LLM call.
    A locally identified action is marked as such; operator edits may opt
    out using [] when saving. Never alter spoken text."""
    previous=[]
    for segment in draft.segments:
        for idx,line in enumerate(segment.lines):
            action="intro" if segment.phase=="opening" and idx==0 else "outro" if segment.phase=="closing" and idx==len(segment.lines)-1 else "narrate" if idx%2==0 else "banter"
            turn=SimpleNamespace(action=action,genre=request.genre,studio_audience=audience_mode(request),sound_policy_version="scene_v2",dialogue=SimpleNamespace(
                text=line.text,performance=SimpleNamespace(emotion=line.emotion)))
            design=line.sound_design
            missing=design is None
            if missing:
                design=local_design(turn,request.source_kind,body_only=segment.phase=="body")
            # Prefer distinct concrete sounds rather than the generic bed
            # in opening/closing; cap them across both hosts.
            if segment.phase!="body" and action not in {"intro","outro"} and not line.sound_design:design=[]
            if not fill and design and any(p.reason=="Marca manual del operador" for p in design):
                for p in design:
                    error=_valid(turn,p,request.source_kind)
                    if error:raise ValueError("Indicación sonora manual: "+error)
                design=runtime_design(turn,design,request.source_kind)
            else:
                # Give scene control a chance to survive a sparse planned line.
                design=balance(turn,previous,design,request.source_kind,fill=(fill and missing) and segment.phase=="body")
            line.sound_design=design
            previous.append(SimpleNamespace(sound_cues=design))
    return draft

def runtime_design(turn,proposals,source_kind):
    """Semantic cap: one ambience + one spot; actual seconds are evaluated
    only when voiced, not by counting speculative future turns."""
    valid=[p for p in proposals if not _valid(turn,p,source_kind)]
    if turn.action not in NARRATIVE_ACTIONS:return valid[:1]
    chosen=[]
    for group in (True,False):
        options=[p for p in valid if (p.category in AMBIENT)==group and p.scope!="stop"]
        if options:
            # Prefer concrete events over generic texture, then explicit accents.
            chosen.append(max(options,key=lambda p:(p.reason=="Marca manual del operador",p.category in FOLEY,{"subtle":0,"normal":1,"accent":2}[p.intensity])))
    stops=[p for p in valid if p.scope=="stop"]
    if stops:
        chosen=[p for p in chosen if p.category not in AMBIENT]
        # Stop is an editorial event, not a sound asset.
        chosen.append(stops[0])
    return sorted(chosen,key=lambda p:turn.dialogue.text.index(p.anchor))

def _pause(turn):
    return effective_turn_pause(turn)

def _length(turn):
    return (turn.timeline_duration_ms or round(turn.audio.duration_seconds*1000)) if turn.audio else 0

def _recent_spots(previous):
    """Absolute positions relative to the start of the current turn.
    Include editorial pauses exactly once; no wall-clock delay or prefetch."""
    elapsed=0
    out=[]
    for t in reversed(previous):
        elapsed+=_length(t)+_pause(t)
        for c in t.sound_cues:
            if not c.bed and c.gain>0 and t.audio:
                out.append((c.asset_id,c.start_ms-elapsed-c.elapsed_event_ms,c.start_ms+c.duration_ms-elapsed))
        if elapsed>ASSET_COOLDOWN_MS+10000:break
    return out

def _policy_note(turn,note):
    if len(turn.sound_report.policy_notes)<8:turn.sound_report.policy_notes.append(note)

def _carry(turn,previous,candidates):
    if not previous or turn.action not in NARRATIVE_ACTIONS or (SILENCE.search(turn.dialogue.text) and not turn.ambient_stop):
        return None
    old=previous[-1]
    same_block=old.beat_index==turn.beat_index
    adjacent_story=bool(old.story and turn.story and turn.story.fragment_index==old.story.fragment_index+1)
    transition=soundmix.TRANSITION.search(turn.dialogue.text)
    if not old.audio or old.action not in NARRATIVE_ACTIONS or old.ambient_stop:return None
    studio_room=bool(getattr(turn,"studio_audience","off")=="live" and any(c.category=="audience_room" for c in old.sound_cues) and any(c.category=="audience_room" for c in candidates))
    if not studio_room and (not (same_block or adjacent_story) or transition):return None
    bed=next((c for c in old.sound_cues if c.loop_length_ms and c.start_ms+c.duration_ms>=_length(old)+old.sound_tail_ms-5),None)
    if not bed or bed.elapsed_bed_ms+bed.duration_ms>=soundmix.bed_limit(turn,bed)-500:return None
    if soundmix.v2(turn) and bed.category=="audience_room" and not soundmix.safe_studio(turn):return None
    new_beds=[c for c in candidates if c.bed]
    if new_beds and bed.category!="audience_room" and all(c.category=="audience_room" for c in new_beds):
        candidates[:]=[c for c in candidates if c.category!="audience_room"];new_beds=[]
    if new_beds and not all(c.category==bed.category and c.loop_length_ms and (c.reason!="Marca manual del operador" or c.asset_id==bed.asset_id) for c in new_beds):return None
    if new_beds:
        candidates[:]=[c for c in candidates if not c.bed]
        _policy_note(turn,"La misma atmósfera ya estaba activa; se conserva su fase.")
    elapsed=bed.elapsed_bed_ms+bed.duration_ms
    gap=max(0,_pause(old)-old.sound_tail_ms)
    return bed.model_copy(deep=True,update={"start_ms":0,"duration_ms":0,"anchor_char":0,"anchor_end_char":None,
            "anchor_text":"","hold_ms":0,"continuation":True,"elapsed_bed_ms":elapsed+gap,
            "loop_phase_ms":(bed.loop_phase_ms+bed.duration_ms+gap)%bed.loop_length_ms,
            "reason":"Continuidad del ambiente del mismo bloque","timing":"boundary","fade_in_ms":75 if soundmix.v2(turn) else 180,
            "gain_envelope":[],"mix_mode":"bed" if soundmix.v2(turn) else bed.mix_mode})

def _loop_span(turn,cue):
    length=turn.timeline_duration_ms or 0
    tail=_pause(turn) if turn.action in NARRATIVE_ACTIONS else 0
    remaining=max(0,soundmix.bed_limit(turn,cue)-cue.elapsed_bed_ms)
    span=max(0,min(remaining,length+tail-cue.start_ms))
    turn.sound_tail_ms=max(turn.sound_tail_ms,max(0,cue.start_ms+span-length))
    cue.fade_in_ms=(75 if soundmix.v2(turn) else 180) if cue.continuation else 1800
    cue.fade_out_ms=1800 if span>=remaining or turn.action not in NARRATIVE_ACTIONS else 85 if soundmix.v2(turn) else 240
    return span


def _finite_carries(turn,previous,candidates,carry_bed):
    if (not previous or not soundmix.v2(turn) or turn.action not in NARRATIVE_ACTIONS
            or turn.ambient_stop or SILENCE.search(turn.dialogue.text)):
        return []
    old=previous[-1]
    if not old.audio or old.action not in NARRATIVE_ACTIONS or old.ambient_stop:return []
    gap=max(0,_pause(old)-old.sound_tail_ms)
    same_scene=(old.beat_index==turn.beat_index or bool(old.story and turn.story and
                 turn.story.fragment_index==old.story.fragment_index+1))
    if soundmix.TRANSITION.search(turn.dialogue.text):same_scene=False
    out=[]
    for c in old.sound_cues:
        if not c.remaining_ms or c.loop_length_ms or c.mix_mode!="overlay":continue
        if c.production=="reaction":
            if not soundmix.safe_studio(turn):continue
        elif not same_scene:continue
        if c.bed:
            if carry_bed:continue
            new_beds=[x for x in candidates if x.bed]
            if new_beds and not all(x.category in {c.category,"audience_room"} and
                      (x.reason!="Marca manual del operador" or x.asset_id==c.asset_id) for x in new_beds):continue
            if new_beds:
                candidates[:]=[x for x in candidates if not x.bed]
                _policy_note(turn,"Se mantiene la cola ambiental en vez de reiniciar el efecto.")
        if c.start_ms+c.duration_ms<_length(old)+old.sound_tail_ms-5:continue
        available=c.remaining_ms-gap
        if available<100:continue
        # Clip a finite tail to this turn plus its already scheduled inter-turn
        # pause, never hold the next speaker hostage to the SFX.
        span=min(available,_length(turn)+_pause(turn))
        if span<100:continue
        remaining=available-span
        out.append(c.model_copy(deep=True,update={"start_ms":0,"duration_ms":span,
            "source_start_ms":c.source_start_ms+c.duration_ms+gap,"remaining_ms":remaining,
            "elapsed_event_ms":c.elapsed_event_ms+c.duration_ms+gap,"hold_ms":0,
            "anchor_char":0,"anchor_end_char":None,"anchor_text":"","timing":"boundary",
            "continuation":True,"fade_in_ms":75,"fade_out_ms":85 if remaining else 220,
            "gain_envelope":[],"reason":"Cola del efecto que ya estaba sonando"}))
    return out[:2]


def choose(turn,previous,episode_id,level=1,prior_ids=(),design=None,source_kind="topic",feedback=()):
    """Map valid semantic instructions to calibrated, rotating local assets.
    No network, no additional TTS, no model-selected arbitrary URLs."""
    text=turn.dialogue.text;last=[c for t in previous for c in getattr(t,"sound_cues",[])]
    proposals=local_design(turn,source_kind) if design is None else design
    proposals=production_design(turn,proposals,source_kind)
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
    modern=soundmix.modern(turn)
    proposals=runtime_design(turn,proposals,source_kind) if modern else balance(turn,previous,proposals,source_kind)
    for p in proposals[:2]:
        if modern and p.scope=="stop":
            turn.ambient_stop=p
            continue
        error=_valid(turn,p,source_kind)
        if error:
            if len(turn.sound_report.warnings)<8:turn.sound_report.warnings.append(error)
            continue
        cat=p.category
        # Continuous ambience should not restart every spoken line. A new
        # discrete event may repeat across turns if the model explicitly plans it.
        if (not modern or turn.action in {"intro","outro"}) and any(c.category==cat for t in previous[-1:] for c in t.sound_cues) and (cat in AMBIENT or design is None):
            continue
        if any(c.category==cat for c in cues):continue
        # Studio ambience is never a story Foley cue.
        scene_bed=modern and cat in LOOPABLE and p.scope!="moment" and turn.action in NARRATIVE_ACTIONS and (p.scope=="scene" or turn.genre in {"horror","storytelling"} or source_kind=="story") and source_kind!="factual"
        options=sorted([a for a in catalog().values() if a["category"]==cat],key=lambda a:a["id"])
        if p.asset_id:options=[a for a in options if a["id"]==p.asset_id]
        elif scene_bed:options=[a for a in options if a.get("scene_loop")] or sorted(options,key=lambda a:a["duration_ms"],reverse=True)[:1]
        else:
            options=[a for a in options if not a.get("scene_loop")]
            if soundmix.v2(turn) and cat in soundmix.SUSTAINED and p.mix=="overlap":
                longer=[a for a in options if a["duration_ms"]-a.get("playback_start_ms",0)>=2500]
                # Prefer a useful sustained recording without synthesizing
                # or looping a discrete action artificially.
                if longer and any(a["id"] not in {c.asset_id for c in last[-4:]} for a in longer):options=longer
        if not options:
            if len(turn.sound_report.warnings)<8:turn.sound_report.warnings.append("No hay archivos de "+cat)
            continue
        used=[x for x in prior_ids if x.startswith(cat+"_")]+[c.asset_id for c in last if c.category==cat and not c.continuation]
        seed=int(hashlib.sha256((episode_id+cat).encode()).hexdigest()[:8],16)
        rotated=options[seed%len(options):]+options[:seed%len(options)]
        unused=[a for a in rotated if a["id"] not in used[-(len(options)-1):]] if len(options)>1 else rotated
        asset=(unused or rotated)[0]
        anchor=text.find(p.anchor);end=anchor+len(p.anchor)
        if any(abs(c.anchor_char-anchor)<8 and (c.bed==(cat in AMBIENT) or not modern) for c in cues):continue
        ratings=[x["rating"] for x in feedback if x.get("category")==cat and x.get("rating") in {"too_quiet","too_loud"}][:4]
        adjust=(sum(2 if x=="too_quiet" else -2 for x in ratings)/len(ratings)) if ratings else 0
        offset=asset.get("playback_start_ms",0)
        production={"audience_open":"opening","audience_close":"closing","audience_room":"room"}.get(cat,"reaction" if cat in AUDIENCE_REACTIONS else None)
        cue=SoundCue(asset_id=asset["id"],category=cat,anchor_char=anchor,anchor_end_char=end,
            anchor_text=p.anchor,placement=p.placement,intensity=p.intensity,reason=p.reason,timing="planned",
            duration_ms=max(0,asset["duration_ms"]-offset),gain=calibrated_gain(asset,p.intensity,level,turn.dialogue.voice.tone=="whisper",adjust),bed=cat in AMBIENT,
            source_start_ms=offset,calibration_level=level,calibration_adjust_db=adjust,production=production,
            mix_mode=soundmix.mode(turn,p,scene_bed) if soundmix.v2(turn) else "legacy")
        if soundmix.v2(turn) and not cue.bed and cue.placement=="before" and turn.action in NARRATIVE_ACTIONS:
            cue.placement="after"  # do not anticipate an unspoken event
        if scene_bed:
            cue.loop_length_ms=cue.duration_ms
        clip_calibration(asset,cue,min(cue.duration_ms,6500 if cue.bed else 2800),whisper=turn.dialogue.voice.tone=="whisper")
        cues.append(cue)
    turn.sound_report.selected=len(cues)
    if any(c.production for c in cues):
        turn.sound_report.status="planned"
        turn.sound_report.reason="Producción de cabina local · público simulado; el director preserva las voces y la pertinencia del guion."
    if not cues:turn.sound_report.placed=0
    if len(cues)+(1 if getattr(turn,"ambient_stop",None) else 0)<turn.sound_report.requested and not turn.sound_report.warnings:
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

def _speech_windows(turn,aligned):
    """Use alignment to avoid treating a genuine pause within the main
    track as continuous speech. Invalid/missing timings safely use lanes."""
    if not aligned:return turn.timeline
    starts,ends=aligned
    if (any(a<0 or a>b for a,b in zip(starts,ends)) or
            any(a>b for a,b in zip(starts,starts[1:]))):return turn.timeline
    bounds=[]
    for m in re.finditer(r"[^\W_]+",turn.dialogue.text):
        a,b=round(starts[m.start()]*1000),round(ends[m.end()-1]*1000)
        if b>a:bounds.append((a,b))
    if not bounds:return turn.timeline
    windows=[]
    for e in turn.timeline:
        if e.channel=="main":
            offset=e.source_start_ms;end=offset+e.end_ms-e.start_ms
            spans=[(e.start_ms+max(a,offset)-offset,e.start_ms+min(b,end)-offset)
                    for a,b in bounds if a<end and b>offset]
            if spans:windows.extend(SimpleNamespace(channel="main",start_ms=a,end_ms=b) for a,b in soundmix._merge(spans,gap=120))
            else:windows.append(e)
        elif e.channel:windows.append(e)
    return windows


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
    # The main and listener lanes remain independent; callers avoid rests inside listener speech.
    events.append(TimelineEvent(kind="pause",character=turn.speaker,start_ms=at,end_ms=at+ms))
    turn.timeline=sorted(events,key=lambda e:e.start_ms)
    turn.timeline_duration_ms=(turn.timeline_duration_ms or 0)+ms

def _rest_for(turn,at,cue):
    # Only use an inserted rest at a natural boundary. Existing reaction
    # pauses are counted first, so we don't create an unnecessary long gap.
    desired=min(cue.duration_ms,(1300 if cue.anchor_end_char==len(turn.dialogue.text) or at>=(turn.timeline_duration_ms or 0)-80 else 450) if cue.production=="reaction" else 1800 if cue.category=="applause" else 1100 if cue.category=="laughter" else ({"subtle":450,"normal":1400,"accent":1800} if turn.genre in {"horror","storytelling"} else {"subtle":350,"normal":1000,"accent":1400})[cue.intensity])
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

def place(turn,alignment,previous=(),final=False):
    modern=soundmix.modern(turn)
    candidates=list(turn.sound_cues)
    past=_recent_spots(previous) if modern else []
    turn.sound_tail_ms=0
    if modern:
        turn.sound_report.policy_notes=[]
        turn.sound_report.ambient_continued=False
        turn.sound_report.finalized=final
    selected=len(candidates)
    newmix=soundmix.v2(turn)
    if newmix and final and previous and not turn.ambient_stop and turn.action in NARRATIVE_ACTIONS:
        # Recognize an explicit end of ambience even if the model returned [].
        match=SILENCE.search(turn.dialogue.text)
        old_bed=next((c for c in previous[-1].sound_cues if c.loop_length_ms and c.category!="audience_room"),None)
        if match and old_bed and not any(c.bed for c in candidates):
            anchor=_phrase(turn.dialogue.text,match.start())
            if anchor:turn.ambient_stop=SoundDirection(category=old_bed.category,anchor=anchor,placement="after",scope="stop",reason="Silencio explícito de la escena")
    if newmix:
        turn.sound_report.overlay_count=0
        turn.sound_report.carried_count=0
        turn.sound_report.inserted_silence_ms=0
    carry=_carry(turn,previous,candidates) if modern and final else None
    finite=_finite_carries(turn,previous,candidates,carry) if newmix and final else []
    if not candidates and not carry and not finite:
        if turn.sound_report.source!="off":
            turn.sound_report.placed=0
            if modern and turn.ambient_stop:_policy_note(turn,"El guion solicitó detener el ambiente.")
        return
    turn.sound_report.selected=selected
    text=turn.dialogue.text;aligned=_alignment(text,alignment);placed=list(finite)
    if finite:
        _policy_note(turn,"Continúa el sonido previo debajo de la conversación, sin una nueva espera.")
    length=turn.timeline_duration_ms or round(turn.audio.duration_seconds*1000)
    if not turn.timeline_duration_ms:turn.timeline_duration_ms=length
    for cue in sorted(candidates,key=lambda c:c.anchor_char):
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
        if cue.production in {"opening","closing"}:
            # Editorial pre-roll and tail are part of the same timeline; no
            # TTS inserts, no separate asynchronous player, no approval cue.
            if cue.production=="opening":
                lead=min(1100,max(250,cue.duration_ms//3))
                _insert_rest(turn,0,lead)
                cue.start_ms=0;cue.duration_ms=min(cue.duration_ms,4200,turn.timeline_duration_ms)
                cue.fade_in_ms=min(180,cue.duration_ms//4)
                cue.duck_start_ms=min(750,max(0,lead-250))
                cue.duck_end_ms=min(lead,cue.duration_ms)
                cue.duck_gain=.28
                cue.fade_out_ms=max(0,min(1800,cue.duration_ms-cue.duck_end_ms))
                if cue.duration_ms<250:continue
                _policy_note(turn,"Bienvenida: "+str(lead)+" ms de aplausos antes de la voz; fundido y reducción al comenzar el saludo.")
            else:
                end_of_voice=turn.timeline_duration_ms
                cue.start_ms=max(0,end_of_voice-250)
                span=min(cue.duration_ms,4050)
                tail=max(0,cue.start_ms+span-end_of_voice)
                _insert_rest(turn,end_of_voice,tail)
                cue.duration_ms=span;cue.fade_in_ms=min(650,span//3);cue.fade_out_ms=min(1700,span//2)
                if span<100:continue
                _policy_note(turn,"Despedida: aplausos entran bajo las últimas palabras y cierran con fundido.")
            cue.timing="boundary"
            placed.append(cue);continue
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
        if newmix and any(c.bed==cue.bed and at<c.start_ms+c.duration_ms for c in finite):
            _policy_note(turn,f"{LABELS.get(cue.category,cue.category)} omitido: cola de otro sonido todavía activa.")
            continue
        if modern and not cue.bed:
            recent_spots=past+[(c.asset_id,c.start_ms-c.elapsed_event_ms,c.start_ms+c.duration_ms) for c in placed if not c.bed]
            reason=None
            if any(at<end_at for _,_,end_at in recent_spots):reason="otro efecto puntual aún ocupa la pista"
            elif newmix:
                # Distinct brief actions may legitimately follow one another
                # (door then footsteps). Never stack spots or repeat a sound
                # just because the other host comments on it.
                gap=3500 if turn.genre in {"horror","storytelling"} and cue.category in FOLEY|soundmix.FOREGROUND|{"footsteps"} else 6500
                onsets={(id,start_at) for id,start_at,_ in recent_spots}
                if any(id==cue.asset_id and 0<=at-start_at<ASSET_COOLDOWN_MS for id,start_at in onsets):reason="variante repetida antes de 30 s"
                elif cue.production=="reaction" and any(id.startswith("audience_") and 0<=at-start_at<AUDIENCE_COOLDOWN_MS for id,start_at in onsets):reason="reacciones de público separadas por 18 s"
                elif any(id.rsplit("_",1)[0]==cue.category and 0<=at-start_at<8000 for id,start_at in onsets):reason="misma acción demasiado reciente (8 s)"
                elif sum(0<=at-start_at<12000 for _,start_at in onsets)>=3:reason="densidad de sonido en los últimos 12 s"
                elif any(0<=at-start_at<gap for _,start_at in onsets):reason=f"espacio entre efectos de {gap/1000:g} s"
            elif any(0<=at-start_at<GLOBAL_COOLDOWN_MS for _,start_at,_ in recent_spots):reason="pausa global de 8 s"
            elif any(id==cue.asset_id and 0<=at-start_at<ASSET_COOLDOWN_MS for id,start_at,_ in recent_spots):reason="variante repetida antes de 30 s"
            elif cue.production=="reaction" and any(id.startswith("audience_") and 0<=at-start_at<AUDIENCE_COOLDOWN_MS for id,start_at,_ in recent_spots):reason="reacciones de público separadas por 18 s"
            if reason:
                _policy_note(turn,f"{LABELS.get(cue.category,cue.category)} omitido: {reason}.")
                continue
        # One sound layer at a time. If a previous cue is still playing,
        # trim its tail (not the voice or the time of this new anchor).
        for old in placed:
            if (not modern or old.bed==cue.bed) and old.start_ms<=at<old.start_ms+old.duration_ms:
                old.duration_ms=at-old.start_ms
        placed=[c for c in placed if c.duration_ms>=100]
        hold=0
        if not cue.bed and ((cue.placement=="after" and (end==len(text) or re.search(r"[.!?…][»”\"]?$",text[:end]))) or (cue.placement=="before" and start==0)):
            # Avoid an inserted pause while an earlier effect is still playing.
            if not any(c.hold_ms for c in placed) and not any((not modern or not c.bed) and c.start_ms<at<c.start_ms+c.duration_ms for c in placed):
                if not newmix:
                    hold=_rest_for(turn,at,cue)
                elif cue.mix_mode=="beat" and not any(e.channel=="listener" and e.start_ms<at<e.end_ms for e in turn.timeline):
                    desired=min(soundmix.BEAT_MAX_MS,cue.duration_ms)
                    next_voice=[e.start_ms for e in turn.timeline if e.channel and e.start_ms>=at]
                    existing=(min(next_voice)-at) if next_voice else max(0,turn.timeline_duration_ms-at)
                    if any(e.channel and e.start_ms<at<e.end_ms for e in turn.timeline):existing=0
                    hold=max(0,desired-existing)
                    _insert_rest(turn,at,hold);cue.hold_ms=hold
        cue.start_ms=at
        if modern and cue.loop_length_ms:
            span=_loop_span(turn,cue)
        elif newmix:
            # Full finite event within a bounded acoustic window. It may run
            # through the ordinary inter-turn gap and continue from the same
            # source offset on the next actual turn.
            total=min(cue.duration_ms,soundmix.OVERLAY_MAX_MS)
            tail=_pause(turn) if turn.action in NARRATIVE_ACTIONS else 0
            span=min(total,max(0,turn.timeline_duration_ms+tail-at))
            cue.remaining_ms=max(0,total-span) if cue.mix_mode=="overlay" and (tail or getattr(turn,"dialogue_join_next",False)) else 0
            cue.fade_in_ms=50 if cue.bed else 30
            cue.fade_out_ms=85 if cue.remaining_ms else 220 if cue.production=="reaction" or cue.bed else 100
        else:
            span=min(cue.duration_ms,turn.timeline_duration_ms-at,(2300 if cue.production=="reaction" else hold) if hold else 6500 if cue.bed else 2300 if cue.production=="reaction" else 2800)
        if span<100:
            turn.sound_report.warnings.append("El efecto no cabe en la escena: "+cue.category);continue
        cue.duration_ms=span
        if cue.production=="reaction" and not newmix:cue.fade_in_ms=min(90,span//3);cue.fade_out_ms=min(500,span//3)
        # Voice priority in both browser and export: cues intersecting an
        # actual speech lane are attenuated, while a deliberate pause keeps
        # the original calibrated level. Ambience is already mixed low.
        placed.append(cue)
    stop_at=None
    if carry and turn.ambient_stop:
        p=turn.ambient_stop
        at_source=None
        a=text.find(p.anchor)
        if aligned and a>=0:
            at_source=round((aligned[1][a+len(p.anchor)-1] if p.placement=="after" else aligned[0][a])*1000)
        elif a==0:
            at_source=0
        else:
            at_source=_normalized_anchor(text,p.anchor,alignment,p.placement)
        stop_at=_clock(turn,at_source,"end" if p.placement=="after" else "start") if at_source is not None else 0
        if stop_at is None:stop_at=0
        stop_at=max(0,min(turn.timeline_duration_ms,stop_at+1500))
    if carry:
        carry.duration_ms=_loop_span(turn,carry)
        if stop_at is not None:
            carry.duration_ms=min(carry.duration_ms,stop_at)
            carry.fade_out_ms=1500
            turn.sound_tail_ms=0
        if carry.duration_ms>=100:
            placed.append(carry)
            turn.sound_report.ambient_continued=True
            _policy_note(turn,"Ambiente mantenido desde el turno anterior; no se reinició la variante.")
    if modern:
        # A spot can insert a spoken pause after a bed was positioned.
        # Extend only the single active looping bed to the updated duration.
        turn.sound_tail_ms=0
        for c in placed:
            if c.loop_length_ms:
                c.duration_ms=_loop_span(turn,c)
                if c.continuation and stop_at is not None:
                    c.duration_ms=min(c.duration_ms,stop_at)
                    c.fade_out_ms=1500
                    turn.sound_tail_ms=0
        if turn.ambient_stop:_policy_note(turn,"Salida de ambiente solicitada por el guion; fundido en el ancla sincronizada o inicio seguro.")
    if newmix:
        # Tail is paid from the already scheduled conversational pause, not
        # appended as extra waiting. Intro/outro retain intentional bookends.
        turn.sound_tail_ms=max([0]+[max(0,c.start_ms+c.duration_ms-turn.timeline_duration_ms) for c in placed])
        turn.sound_report.overlay_count=sum(c.mix_mode in {"overlay","bed"} for c in placed if c.production not in {"opening","closing"})
        turn.sound_report.carried_count=sum(c.continuation for c in placed)
        turn.sound_report.inserted_silence_ms=sum(c.hold_ms for c in placed)
    # Calibrate after all overlaps/trims are known, including trimmed prior cues.
    for cue in placed:
        raw=catalog().get(cue.asset_id)
        overlap=any(e.channel and e.start_ms<cue.start_ms+cue.duration_ms and e.end_ms>cue.start_ms for e in turn.timeline)
        if raw and cue.calibration_level is not None:
            if not cue.continuation:
                span=min(cue.duration_ms,cue.loop_length_ms) if cue.loop_length_ms else cue.duration_ms
                if newmix and cue.production not in {"opening","closing"}:
                    # A quiet onset of a long recording must not cause a huge
                    # boost on its later loud tail. Calibrate the full planned
                    # event and cap against the measured entire source peak.
                    span=cue.loop_length_ms or span+cue.remaining_ms
                clip_calibration(raw,cue,span,overlap and cue.production not in {"opening","closing"} and not newmix,turn.dialogue.voice.tone=="whisper")
                peak=raw.get("peak_dbfs")
                if newmix and cue.production not in {"opening","closing"} and isinstance(peak,(int,float)) and math.isfinite(peak) and cue.gain>0:
                    ceiling=-10 if cue.bed else -8
                    safe=min(cue.gain,10**((ceiling-peak)/20)*cue.calibration_level)
                    delta=20*math.log10(safe/cue.gain) if safe>0 else 0
                    cue.gain=round(safe,4)
                    if cue.estimated_rms_dbfs is not None:cue.estimated_rms_dbfs=round(cue.estimated_rms_dbfs+delta,1)
                    cue.estimated_peak_dbfs=round(peak+20*math.log10(cue.gain),1) if cue.gain>0 else None
        elif cue.anchor_end_char is not None and not cue.bed and overlap and not newmix:
            cue.gain=round(cue.gain*.50,4)
        if newmix and cue.production not in {"opening","closing"}:
            cue.gain_envelope=soundmix.envelope(cue,_speech_windows(turn,aligned),turn.dialogue.voice.tone=="whisper")
    turn.sound_cues=sorted(placed,key=lambda c:c.start_ms)
    turn.sound_report.placed=len(placed)
    if turn.sound_report.source!="off":
        turn.sound_report.status="partial" if placed and (turn.sound_report.warnings or any("omitido:" in n for n in turn.sound_report.policy_notes)) else "ready" if placed else "omitted"
        turn.sound_report.warnings=turn.sound_report.warnings[:8]
    log.info("Dirección sonora turno=%s fuente=%s cues=%s",turn.index,turn.sound_report.source,
             [(c.category,c.start_ms,c.duration_ms,c.gain) for c in placed])
