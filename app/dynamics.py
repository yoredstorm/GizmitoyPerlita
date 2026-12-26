"""Bounded, sample-timed dialogue scenes. The director owns narrative order.

One listener cue per main turn, never on audience answers or bookends.
The listener may react over, or interrupt and resume, the *same* MP3.
"""
import asyncio
import re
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

def options(request, turns, listener):
    if not request.dynamic_enabled:
        return ["none"]
    # At most one cue every other main turn. Bookends and chat are excluded
    # separately by the director. A high propensity allows the richer options.
    if turns and (turns[-1].interaction is not None):
        return ["none"]
    settings = listener.settings.interaction
    result = ["none", "nonverbal"]
    if settings.curiosity >= .2 or settings.fear_sensitivity >= .5:
        result.append("reaction")
    propensity = (settings.impulsiveness + settings.interruptions + 1-settings.patience)/3
    if propensity >= .35 or request.genre in {"horror","debate","comedy"} and propensity >= .18:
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

def build_interaction(kind, dialogue, listener, genre="casual", expressive=False):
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
    plan=voice_plan(listener,cue.voice,performance,genre,expressive) if text and cue else None
    return Interaction(kind=kind,character=listener.character,after_char=anchor,text=text,
                       performance=performance,voice_plan=plan)

def anchor_time(text, after_char, alignment, duration):
    # Character alignment must refer to the actual text, not an expanded
    # normalized pronunciation of dates/numbers. Safe fallback: no audio cut.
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
        i=after_char-1
        if i<0 or i+1>=len(ends):
            continue
        # Start from the actual end of the phrase, never in the next word.
        at=(ends[i]+max(ends[i],starts[i+1]))/2
        if .18<=at<=duration-.18:
            return round(at*1000)
    return None

def timeline(turn, main, reaction=None):
    length=max(1,round(main.duration*1000))
    i=turn.interaction
    def main_event(start,end,offset=0,gain=1,kind="speech"):
        return TimelineEvent(kind=kind,character=turn.speaker,start_ms=start,end_ms=end,
                  channel="main",source_start_ms=offset,gain=gain*(turn.voice_plan.output_gain if turn.voice_plan else 1),
                  emotion=turn.dialogue.performance.emotion,gesture=turn.dialogue.performance.gesture)
    def cue_event(kind,start,end,channel=None):
        return TimelineEvent(kind=kind,character=i.character,start_ms=start,end_ms=end,
                 channel=channel,emotion=i.performance.emotion,gesture=i.performance.gesture,
                 gain=.82*(i.voice_plan.output_gain if i.voice_plan else 1) if channel else 1)
    events=[main_event(0,length)]
    if not i:
        return events,length
    at=anchor_time(turn.dialogue.text,i.after_char,main.alignment,main.duration)
    if at is None:
        i.status="degraded";i.error="No se encontró un límite de frase sincronizado; se conserva la narración completa."
        return events,length
    if i.kind in AUDIBLE and reaction is None:
        i.status="degraded"
        i.error=i.error or "La voz de la reacción no está disponible."
        events.append(cue_event("gesture",at,min(length,at+700)))
    elif i.kind=="interrupt":
        d=max(1,round(reaction.duration*1000));lead=130;tail=170
        resume=at+lead+d+tail
        events=[main_event(0,at),cue_event("reaction",at+lead,at+lead+d,"listener"),
                main_event(resume,resume+length-at,at,kind="resume")]
        length=resume+length-at
    elif i.kind in {"reaction","overlap"}:
        d=max(1,round(reaction.duration*1000));end=min(length,at+d)
        gain=.5 if i.kind=="reaction" else .32
        events=[main_event(0,at),main_event(at,end,at,gain),
                cue_event("reaction",at,at+d,"listener")]
        if end<length:events.append(main_event(end,length,end))
        length=max(length,at+d)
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
        main,reaction=await asyncio.gather(main_task,render(cue.text,cue.voice_plan),return_exceptions=True)
        if isinstance(main,BaseException):raise main
        if isinstance(reaction,speech.SpeechError):
            cue.error=str(reaction);reaction=None
        elif isinstance(reaction,BaseException):raise reaction
    else:
        main=await main_task;reaction=None
    return SceneAudio(main,reaction)

def attach_scene(episode_id,turn,scene):
    turn.audio=speech.metadata(episode_id,turn.index,turn.voice_plan,scene.main)
    if turn.interaction and scene.reaction:
        turn.interaction.audio=speech.metadata(episode_id,turn.index,turn.interaction.voice_plan,scene.reaction,channel="reaction")
    if turn.schema_version in {"1.2","1.3","1.4"}:
        turn.timeline,turn.timeline_duration_ms=timeline(turn,scene.main,scene.reaction)
