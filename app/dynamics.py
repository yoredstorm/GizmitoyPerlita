"""Bounded, sample-timed dialogue scenes. The director owns narrative order.

One listener cue per main turn, never on audience answers or bookends.
Substantive listener cues take the floor; opt-in short acknowledgment
clips can instead overlay the uninterrupted narrator at a safe anchor.
"""
import asyncio
import re
import unicodedata
from collections import OrderedDict
from dataclasses import dataclass
from . import speech
from .models import Interaction, TimelineEvent
from .profiles import voice_plan

GENRES = {
    "casual": "Conversación cálida, espontánea y cotidiana; deja espacio para escuchar.",
    "horror": "Suspenso ficticio y apto para toda la familia; voz baja, sobresaltos, dudas y pausas expresivas. Evita violencia gráfica.",
    "comedy": "Humor de hermanos, réplicas ágiles y risas sin saturar ni humillar.",
    "debate": "Perspectivas distintas, objeciones respetuosas y argumentos claros.",
    "storytelling": "Narración coherente, curiosidad y reacciones al relato, sin perder el hilo.",
    "audience": "Invita a participar, responde a los comentarios reales cuando sean elegibles y evita inventar espectadores.",
}
AUDIBLE = {"interrupt", "reaction", "overlap"}
# Shared with the exporter so legacy overlapping scenes serialize with the
# same breath as newly built turn-taking scenes.
YIELD_LEAD_MS = 90
YIELD_TAIL_MS = 130
BACKCHANNELS={"aja","si","si si","mmm","mm","uhm","hmm","ya","claro","uf","uy","ah","ah ya","oh","ok","okay"}
BACKCHANNEL_MAX_MS=850
_cache=OrderedDict()
_cache_pending={}

def backchannel_text(text):
    text=unicodedata.normalize("NFD",text.lower())
    text="".join(c for c in text if not unicodedata.combining(c))
    return " ".join(re.findall(r"[a-z]+",text)) in BACKCHANNELS

async def cached_reaction(text,plan,slots):
    # Exact voice + settings + wording; bounded process-local cache, no advance spending.
    key=(plan.voice_id,plan.model_dump_json(),text)
    if key in _cache:
        _cache.move_to_end(key)
        return _cache[key]
    async def create():
        async with slots:
            result=await speech.synthesize(text,plan)
        if result.duration*1000<=BACKCHANNEL_MAX_MS:
            _cache[key]=result
            same=[k for k in _cache if k[0]==plan.voice_id]
            for k in same[:-12]:_cache.pop(k,None)
            while len(_cache)>24:_cache.popitem(last=False)
        return result
    if key not in _cache_pending:
        task=asyncio.create_task(create())
        _cache_pending[key]=task
        def done(t):
            if _cache_pending.get(key) is t:_cache_pending.pop(key,None)
            if not t.cancelled():t.exception()
        task.add_done_callback(done)
    return await asyncio.shield(_cache_pending[key])


def options(request, turns, listener):
    if not request.dynamic_enabled:
        return ["none"]
    # At most one cue every other main turn. Bookends and chat are excluded
    # separately by the director. A high propensity allows the richer options.
    modern=bool(getattr(request,"natural_turntaking",False) and request.source_mode=="podcast" and request.podcast_execution=="organic")
    if turns and turns[-1].interaction is not None:
        previous=turns[-1].interaction
        if not modern or (previous.kind in AUDIBLE and previous.status!="degraded"):
            return ["none"]
    settings = listener.settings.interaction
    result = ["none", "nonverbal"]
    if settings.interruptions>0 and (settings.curiosity >= .2 or settings.fear_sensitivity >= .5):
        if not (getattr(request,"conversational_audio",False) and request.source_mode=="podcast" and request.podcast_execution=="organic" and any(t.interaction and t.interaction.kind=="reaction" for t in turns[-2:])):
            result.append("reaction")
    propensity = .6*settings.interruptions + .4*settings.impulsiveness
    # Low interruption tendency is an independent restraint, even when
    # impulsiveness is high and patience is low. A short reaction may still
    # fit; longer interruptions become available from 20% upwards.
    if settings.interruptions>=.2 and (propensity >= .35 or request.genre in {"horror","debate","comedy"} and propensity >= .18):
        result.extend(("interrupt", "overlap"))
    if request.genre in {"horror","storytelling","debate"}:
        result.append("suspense_pause")
    return result

def demo_kind(allowed, genre, index):
    patterns = {
        "casual":["reaction","nonverbal","interrupt","overlap"],
        "horror":["interrupt","suspense_pause","reaction","overlap","nonverbal"],
        "comedy":["overlap","reaction","interrupt","nonverbal"],
        "debate":["interrupt","overlap","suspense_pause","nonverbal"],
        "storytelling":["nonverbal","suspense_pause","reaction","interrupt"],
        "audience":["reaction","nonverbal","overlap"],
    }
    # The deterministic demo alternates which sibling gets a chance to react.
    if index%3!=2:
        return "none"
    preferred = patterns[genre]
    available = [x for x in preferred if x in allowed]
    return available[((max(2,index)-2)//3)%len(available)] if available else "none"

def anchor_char(text, excerpt):
    # Do not pause mid-word or at the last sentence. Prefer exact LLM anchor,
    # then a punctuation boundary; do not guess a cut time from a percentage.
    lo,hi = max(4,int(len(text)*.12)),int(len(text)*.85)
    matches = list(re.finditer(re.escape(excerpt),text)) if excerpt else []
    for match in matches:
        i=match.end()
        if lo<=i<=hi and (i==len(text) or text[i].isspace()) and (text[i-1] in ".,;:!?…" or text[i-1].isspace()):
            return i
    points=[m.end() for m in re.finditer(r"[.,;:!?…]+(?=\s)",text) if lo<=m.end()<=hi]
    return min(points,key=lambda i:abs(i-len(text)*.48)) if points else None

def build_interaction(kind, dialogue, listener, genre="casual", expressive=False, natural=False, continuous=False):
    if kind=="none":
        return None
    cue=dialogue.listener_cue
    anchor=anchor_char(dialogue.text,cue.after_text if cue else "")
    if anchor is None:
        return None
    text=cue.text if cue and kind in AUDIBLE else ""
    max_words=5 if kind=="reaction" else 12
    if kind in AUDIBLE and (not text or len(text.split())>max_words):
        kind="nonverbal"
        text=""
    performance=cue.performance if cue else dialogue.listener
    plan=voice_plan(listener,cue.voice,performance,genre,expressive,natural=natural,continuous=continuous) if text and cue else None
    if plan:
        # Same character voice, slightly quicker for a short spoken cue.
        plan=plan.model_copy(update={"speed":min(1.2,round(plan.speed*1.06,3))})
    return Interaction(kind=kind,character=listener.character,after_char=anchor,text=text,
                       performance=performance,voice_plan=plan)

def anchor_bounds(text, after_char, alignment, duration):
    # Character alignment must refer to the actual text, not an expanded
    # normalized pronunciation of dates/numbers. Safe fallback: no audio cut.
    if not isinstance(alignment,dict):return None
    for key in ("alignment","normalized_alignment"):
        a=alignment.get(key)
        if not speech.valid_alignment(a):
            continue
        if "".join(a["characters"])!=text:
            continue
        # ElevenLabs usually returns one Unicode character per element.
        if any(len(c)!=1 for c in a["characters"]):
            continue
        ends=a["character_end_times_seconds"];starts=a["character_start_times_seconds"]
        if any(a>b for a,b in zip(starts,starts[1:])) or any(a>b for a,b in zip(ends,ends[1:])):continue
        i=after_char-1
        if i<0 or i+1>=len(ends):
            continue
        # Start from the actual end of the phrase, never in the next word.
        at=(ends[i]+max(ends[i],starts[i+1]))/2
        if .18<=at<=duration-.18:
            lexical=next((j for j in range(i,-1,-1) if text[j].isalnum()),i)
            return round(at*1000),round(ends[lexical]*1000)
    return None

def anchor_time(text,after_char,alignment,duration):
    bounds=anchor_bounds(text,after_char,alignment,duration)
    return bounds[0] if bounds else None

def timeline(turn, main, reaction=None):
    length=max(1,round(main.duration*1000))
    i=turn.interaction
    def main_event(start,end,offset=0,gain=1,kind="speech"):
        return TimelineEvent(kind=kind,character=turn.speaker,start_ms=start,end_ms=end,
                  channel="main",source_start_ms=offset,gain=gain*(turn.voice_plan.output_gain if turn.voice_plan else 1)*main.normalization_gain,
                  emotion=turn.dialogue.performance.emotion,gesture=turn.dialogue.performance.gesture)
    def cue_event(kind,start,end,channel=None):
        return TimelineEvent(kind=kind,character=i.character,start_ms=start,end_ms=end,
                 channel=channel,emotion=i.performance.emotion,gesture=i.performance.gesture,
                 gain=(i.voice_plan.output_gain if i.voice_plan else 1)*(reaction.normalization_gain if reaction else 1) if channel else 1)
    events=[main_event(0,length)]
    if not i:
        return events,length
    bounds=anchor_bounds(turn.dialogue.text,i.after_char,main.alignment,main.duration)
    if bounds is None:
        i.status="degraded";i.error="No se encontró un límite de frase sincronizado; se conserva la narración completa."
        return events,length
    at,lexical_end=bounds
    if i.kind in AUDIBLE and reaction is None:
        i.status="degraded"
        i.error=i.error or "La voz de la reacción no está disponible."
        events.append(cue_event("gesture",at,min(length,at+700)))
    elif i.kind in AUDIBLE:
        d=max(1,round(reaction.duration*1000))
        if getattr(turn,"conversational_audio",False) and i.kind=="reaction" and backchannel_text(i.text):
            start=max(0,at-100)
            if d<=BACKCHANNEL_MAX_MS and start+d<=length-80:
                cue=cue_event("backchannel",start,start+d,"listener")
                cue.gain=round(cue.gain*.4,4)
                i.status="ready"
                return [main_event(0,length),cue],length
            # A late acknowledgment is optional, not a reason to stop the host.
            i.status="degraded";i.error="Se omitió una señal de escucha demasiado larga o sin espacio seguro."
            return events,length
        modern=getattr(turn,"natural_turntaking",False)
        # Genuine turn-taking, distinct from soft listening. A concise
        # overlapping utterance enters slightly BEFORE a verified phrase
        # boundary, takes the floor, then the original main track resumes.
        # Long utterances, doubtful alignment and legacy turns stay sequential.
        intensity=i.performance.intensity
        tail=max(45,min(145,round(125-55*intensity+(turn.index%3-1)*14))) if modern else YIELD_TAIL_MS
        lead=max(0,min(80,round(70-60*intensity+(turn.index%3-1)*12))) if modern else YIELD_LEAD_MS
        if modern and getattr(turn,"conversational_audio",False) and i.kind=="overlap" and not backchannel_text(i.text) and d<=3400 and d>=240:
            # Never cover more than the last 65 ms of the actual final
            # lexical character. The rest of the lead is a phrase-tail gap.
            early=min(145,max(55,round(75+65*intensity+(turn.index%3-1)*10)),d//3,at-60,max(0,at-lexical_end+65))
            if early>=25:
                lead=-early;kind="cut_in"
            else:kind="reaction"
        else:kind="reaction"
        start=at+lead
        resume=max(at,start+d)+tail
        cue=cue_event(kind,start,start+d,"listener")
        if kind=="cut_in":cue.gain=round(cue.gain*.88,4)
        events=[main_event(0,at),cue,main_event(resume,resume+length-at,at,kind="resume")]
        length=resume+length-at
    elif i.kind=="suspense_pause":
        pause=900 if turn.genre=="horror" else 550
        events=[main_event(0,at),cue_event("pause",at,at+pause),
                main_event(at+pause,length+pause,at,kind="resume")]
        length+=pause
    else:
        events.append(cue_event("gesture",at,min(length,at+900)))
    if i.status!="degraded":i.status="ready"
    return sorted(events,key=lambda e:e.start_ms),length

@dataclass
class SceneAudio:
    main: speech.SpeechResult
    reaction: speech.SpeechResult | None = None

async def synthesize_scene(turn, slots):
    async def render(text,plan):
        async with slots:
            return await speech.synthesize(text,plan)
    cue=turn.interaction
    # Keep the same concurrency ceiling as prefetch. A reaction is a small
    # independent clip; no more than one additional billable call per scene.
    main_task=render(turn.dialogue.text,turn.voice_plan)
    if cue and cue.kind in AUDIBLE and cue.voice_plan:
        reaction_task=(cached_reaction(cue.text,cue.voice_plan,slots)
                       if getattr(turn,"conversational_audio",False) and cue.kind=="reaction" and backchannel_text(cue.text)
                       else render(cue.text,cue.voice_plan))
        main,reaction=await asyncio.gather(main_task,reaction_task,return_exceptions=True)
        if isinstance(main,BaseException):raise main
        if isinstance(reaction,speech.SpeechError):
            cue.error=str(reaction);reaction=None
        elif isinstance(reaction,BaseException):raise reaction
    else:
        main=await main_task;reaction=None
    return SceneAudio(main,reaction)

def attach_scene(episode_id,turn,scene,previous=None):
    from .media_identity import for_bytes
    turn.media_id=for_bytes(scene.main.mp3,scene.reaction.mp3 if scene.reaction else None)
    turn.audio=speech.metadata(episode_id,turn.index,turn.voice_plan,scene.main)
    if turn.interaction and scene.reaction:
        turn.interaction.audio=speech.metadata(episode_id,turn.index,turn.interaction.voice_plan,scene.reaction,channel="reaction")
    if turn.schema_version in {"1.2","1.3","1.4"} or turn.studio_mix or turn.sound_cues:
        turn.timeline,turn.timeline_duration_ms=timeline(turn,scene.main,scene.reaction)

    if turn.sound_policy_version in {"scene_v1","scene_v2"}:
        # Preserve pre-placement candidates so consuming buffered audio can
        # recalculate rests and cooldowns after comments change the order.
        if turn.sound_report.finalized and turn.sound_candidates is not None:
            turn.sound_cues=[c.model_copy(deep=True) for c in turn.sound_candidates]
            turn.sound_report.warnings=list(turn.sound_plan_warnings)
        else:
            turn.sound_candidates=[c.model_copy(deep=True) for c in turn.sound_cues]
            turn.sound_plan_warnings=list(turn.sound_report.warnings)
        from .soundstage import place
        place(turn,scene.main.alignment,previous or (),final=previous is not None)
    elif turn.sound_cues:
        from .soundstage import place
        place(turn,scene.main.alignment)


def finalize_cached_sound(turn,alignment,previous):
    if turn.sound_policy_version not in {"scene_v1","scene_v2"} or not turn.audio:return
    from types import SimpleNamespace
    from .soundstage import place
    def track(meta,alignment=None):
        return SimpleNamespace(duration=meta.duration_seconds,normalization_gain=meta.normalization_gain,alignment=alignment)
    main=track(turn.audio,alignment)
    reaction=track(turn.interaction.audio) if turn.interaction and turn.interaction.audio else None
    turn.timeline,turn.timeline_duration_ms=timeline(turn,main,reaction)
    turn.sound_cues=[c.model_copy(deep=True) for c in (turn.sound_candidates if turn.sound_candidates is not None else turn.sound_cues)]
    turn.sound_report.warnings=list(turn.sound_plan_warnings)
    place(turn,alignment,previous,final=True)

