"""Compact Novita format; only complete speech is mandatory.

Optional animation/voice fields are server-owned defaults. Never manufacture
dialogue from reasoning tokens, repair a cut sentence, or speak invalid cues.
"""
from typing import get_args
import re
from .models import Acting, Dialogue, Emotion, Gesture, LookAt, Tone, Voice
from .editorial_wire import EditorialResponseError, parse_response, required_text, _enum, _range
from .dynamics import anchor_char, AUDIBLE
from . import sound_prompt

SCHEMA = {
    "text": "Intervención completa, 1–600 caracteres; obligatorio",
    "tone": list(get_args(Tone)),
    "emotion": list(get_args(Emotion)),
    "gesture": list(get_args(Gesture)),
    "pace": "0.75–1.25 (opcional)",
    "energy": "0–1 (opcional)",
    "pause_after_ms": "100–2000 (opcional)",
    "vocal_event": "sighs / laughs / inhales, opcional y solo cuando conversational_audio=true",
    "vocal_beats": [{"phrase_start":"inicio EXACTO de una oración posterior a la primera","tone":"tono permitido, opcional"}],
    "floor_after": "hold / handoff, opcional solo en intercambio libre",
    "spark_used": "true solo si se aprovechó realmente la oportunidad spark ofrecida; opcional",
    "listener_cue": {"kind":"reaction / interrupt / overlap, solo de interaction_options si natural_turntaking", "after_text": "cita literal intermedia con puntuación", "text": "réplica breve o cadena vacía", "tone": "opcional", "emotion": "opcional", "gesture": "opcional"}
}


def mapping(v):
    return v if isinstance(v,dict) else {}


def acting(raw,genre,comment=False,listener=False,defaults=None):
    raw=mapping(raw);defaults=defaults or {}
    horror=(defaults.get("emotion") in {"afraid","worried"}) if defaults else genre=="horror"
    return Acting(
        emotion=_enum(raw.get("emotion"),get_args(Emotion),defaults.get("emotion","worried" if horror else "curious")),
        intensity=_range(raw.get("intensity"),defaults.get("intensity",.45 if listener else .65),0,1),
        gesture=_enum(raw.get("gesture"),get_args(Gesture),"head_tilt" if listener else "look_around" if horror else "nod"),
        look_at=_enum(raw.get("look_at"),get_args(LookAt),"chat" if comment and not listener else "other_host"),
        ears=_enum(raw.get("ears"),("neutral","up","back"),"back" if horror else "up"),
        tail=_enum(raw.get("tail"),("still","slow","fast"),"still" if horror else "slow"))


def voice(raw,genre,speaker,defaults=None):
    raw=mapping(raw);defaults=defaults or {}
    horror=genre=="horror"
    return Voice(
        tone=_enum(raw.get("tone"),get_args(Tone),defaults.get("tone","tense" if horror else "warm"),
                   {"whispers":"whisper","susurro":"whisper","tenso":"tense","serio":"serious","curioso":"curious"}),
        pace=_range(raw.get("pace"),defaults.get("pace",.92 if horror else .97 if speaker=="gizmito" else 1.06),.75,1.25),
        pitch=_enum(raw.get("pitch"),("low","normal","high"),"normal"),
        energy=_range(raw.get("energy"),defaults.get("energy",.45 if horror else .65),0,1),
        pause_after_ms=_range(raw.get("pause_after_ms"),defaults.get("pause_after_ms",500 if horror else 350),100,2000,integer=True))


def decode(data,speaker,context):
    payload=parse_response(data)
    finish=data["choices"][0].get("finish_reason")
    if finish in {"content_filter","tool_calls","function_call"}:
        raise EditorialResponseError("Novita no terminó una intervención de texto")
    if finish=="length":
        raise EditorialResponseError("se alcanzó el límite de tokens (finish_reason=length)",truncated=True)
    raw=mapping(payload.get("dialogue")) if "text" not in payload and "dialogue" in payload else payload
    text=required_text(raw.get("text"),"intervención",600)
    if re.search(r"\[(?:amb|sfx):",text,re.I):raise EditorialResponseError("las marcas sonoras deben estar en sound_design, no en el texto hablado")
    genre=context.get("genre","casual");comment=bool(context.get("audience_comment"))
    other="perlita" if speaker=="gizmito" else "gizmito"
    direction=mapping(context.get("oral_direction"))
    sd=mapping(direction.get("speaker_defaults"));ld=mapping(direction.get("listener_defaults"))
    performance=acting({**raw,**mapping(raw.get("performance"))},genre,comment,defaults=sd)
    spoken_voice=voice({**raw,**mapping(raw.get("voice"))},genre,speaker,defaults=sd)
    listener=acting(raw.get("listener"),genre,listener=True,defaults=ld)
    cue=None
    kind=context.get("interaction_kind","none")
    c=mapping(raw.get("listener_cue"))
    if context.get("organic_turn") and context.get("natural_turntaking") and context.get("interaction_options"):
        requested=c.get("kind")
        if isinstance(requested,str) and requested in AUDIBLE and requested in context["interaction_options"]:
            kind=requested
        elif requested is not None:
            kind="none"
        # Acknowledgments are not substantive interruptions. Respect the
        # independent cooldown if reaction is no longer available.
        from .dynamics import backchannel_text
        if kind in AUDIBLE and isinstance(c.get("text"),str) and backchannel_text(c["text"]):
            kind="reaction" if "reaction" in context["interaction_options"] else "none"
    excerpt=c.get("after_text");reply=c.get("text","")
    if kind!="none" and isinstance(excerpt,str) and 0<len(excerpt)<=240 and isinstance(reply,str) and len(reply)<=100:
        anchor=anchor_char(text,excerpt)
        max_words=5 if kind=="reaction" else 12
        if anchor is not None and text[:anchor].endswith(excerpt) and (kind not in AUDIBLE or 0<len(reply.split())<=max_words):
            cue={"after_text":excerpt,"kind":kind if context.get("natural_turntaking") and kind in AUDIBLE else None,"text":reply if kind in AUDIBLE else "",
                 "performance":acting({**c,**mapping(c.get("performance"))},genre,listener=True,defaults=ld),
                 "voice":voice({**c,**mapping(c.get("voice"))},genre,other,defaults=ld)}
    beats=[]
    if (context.get("conversation_style")=="fluid" or context.get("autonomous_turn")) and isinstance(raw.get("vocal_beats"),list):
        for b in raw["vocal_beats"][:2]:
            if not isinstance(b,dict):continue
            excerpt=b.get("phrase_start");tone=b.get("tone")
            if not isinstance(excerpt,str) or not 3<=len(excerpt)<=160 or tone not in get_args(Tone):continue
            start=text.find(excerpt)
            if start<=0 or not re.search(r"[.!?…][«»”\"]?\s*$",text[:start]) or any(x["start_char"]==start for x in beats):continue
            beats.append({"start_char":start,"tone":tone})
    event=raw.get("vocal_event") if context.get("conversational_audio") else None
    # Optional physical reaction, not arbitrary provider markup.
    allowed={"sighs":{"worried","sad","relieved","annoyed"},"laughs":{"amused","happy"},"inhales":{"afraid","surprised","worried"}}
    if not isinstance(event,str) or performance.emotion not in allowed.get(event,set()):event=None
    floor=raw.get("floor_after") if context.get("organic_turn") and context.get("natural_turntaking") and context.get("floor_offer") and context.get("phase")=="body" else None
    if floor not in ("hold","handoff") or text.rstrip().endswith("?"):floor=None
    from . import spark
    return Dialogue(text=text,performance=performance,voice=spoken_voice,listener=listener,vocal_event=event,floor_after=floor,spark_used=spark.valid_usage(raw,context),vocal_beats=sorted(beats,key=lambda x:x["start_char"]),
                    sound_design=sound_prompt.decode(raw.get("sound_design"),text) if context.get("sound_enabled") else None,
                    camera=_enum(raw.get("camera"),("two_shot","speaker_closeup","listener_closeup","wide"),"speaker_closeup" if comment else "two_shot"),listener_cue=cue)
