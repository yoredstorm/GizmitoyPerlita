import re
"""Translate a compact LLM response into the strict, server-owned script.

A provider may be creative about prose, not about cursor positions, speaker
identifiers, or optional animation values. Do not invent or truncate speech
when a response is incomplete. Diagnostic messages contain no raw model data.
"""
import json
import math
from typing import get_args
from .models import Tone, Emotion, Gesture, ScriptLine, ScriptSegment, PlanDraft, ConversationIntent


class EditorialResponseError(ValueError):
    def __init__(self, detail, *, truncated=False):
        super().__init__(detail)
        self.truncated=truncated


def slots_for(blocks,request=None):
    from .planner import lines_for
    count=len(blocks) or 3
    n=lines_for(request,"body") if request else 2
    return [{"phase":"opening","source_index":None,"slot":1,"line_count":2},
            *[{"phase":"body","source_index":i if blocks else None,"slot":i+1,"line_count":n} for i in range(1,count+1)],
            {"phase":"closing","source_index":None,"slot":count+2,"line_count":2}]


def parse_response(data):
    try:
        choice=data["choices"][0]
        if not isinstance(choice,dict):raise TypeError
    except (KeyError,IndexError,TypeError):
        raise EditorialResponseError("la respuesta de Novita no contiene una opción de texto utilizable") from None
    reason=choice.get("finish_reason")
    message=choice.get("message")
    content=message.get("content") if isinstance(message,dict) else None
    if not isinstance(content,str) or not content.strip():
        if reason=="length":
            raise EditorialResponseError("la respuesta quedó vacía al alcanzar el límite de tokens",truncated=True)
        raise EditorialResponseError("Novita devolvió texto vacío o no disponible")
    content=content.strip()
    # Tolerate a single, complete Markdown JSON fence, never partial JSON.
    if content.startswith("```json") and content.endswith("```"):
        content=content[7:-3].strip()
    elif content.startswith("```") and content.endswith("```"):
        content=content[3:-3].strip()
    try:payload=json.loads(content)
    except (json.JSONDecodeError,ValueError):
        if reason=="length":
            raise EditorialResponseError("el JSON quedó incompleto por límite de tokens (finish_reason=length)",truncated=True) from None
        raise EditorialResponseError("Novita devolvió JSON mal formado") from None
    if not isinstance(payload,dict):
        raise EditorialResponseError("la respuesta JSON no es un objeto de guion")
    return payload


def required_text(value,label,max_len):
    if not isinstance(value,str) or not value.strip():
        raise EditorialResponseError(f"{label}: falta texto")
    value=value.strip()
    if len(value)>max_len:
        raise EditorialResponseError(f"{label}: {len(value)} caracteres, máximo {max_len}")
    return value


def optional_text(value,default,max_len):
    if isinstance(value,str) and 0<len(value.strip())<=max_len:
        return value.strip()
    return default


def _enum(value,allowed,default,aliases=None):
    if not isinstance(value,str):return default
    value=value.strip().casefold().replace(" ","_").replace("-","_")
    value=(aliases or {}).get(value,value)
    return value if value in allowed else default


def _range(value,default,lo,hi,integer=False):
    if isinstance(value,bool) or not isinstance(value,(int,float,str)):return default
    try:n=float(value)
    except (ValueError,OverflowError):return default
    if not math.isfinite(n):return default
    n=min(hi,max(lo,n))
    return round(n) if integer else n


def decode_line(raw,speaker,slot,genre,agile=False,sound_enabled=False):
    # Plain text is sufficient. Invalid optional acting data never discards
    # an otherwise complete editorial line.
    if isinstance(raw,str):raw={"text":raw}
    if not isinstance(raw,dict):
        raise EditorialResponseError(f"bloque {slot}, {speaker.capitalize()}: falta intervención")
    text=required_text(raw.get("text"),f"bloque {slot}, {speaker.capitalize()}, intervención",600)
    if re.search(r"\[(?:amb|sfx):",text,re.I):raise EditorialResponseError("las marcas sonoras deben estar en sound_design, no en el texto hablado")
    horror=genre=="horror"
    tone=_enum(raw.get("tone"),get_args(Tone),"tense" if horror else "warm",{
        "whispering":"whisper","whispers":"whisper","susurro":"whisper","susurrando":"whisper",
        "nervous":"tense","nervously":"tense","tension":"tense","tenso":"tense",
        "serio":"serious","curioso":"curious","suave":"soft"})
    emotion=_enum(raw.get("emotion"),get_args(Emotion),"worried" if horror else "neutral",{
        "fear":"afraid","scared":"afraid","frightened":"afraid","asustado":"afraid",
        "asustada":"afraid","miedo":"afraid","nervous":"worried","anxious":"worried",
        "preocupado":"worried","preocupada":"worried","curioso":"curious","curiosa":"curious"})
    gesture=_enum(raw.get("gesture"),get_args(Gesture),"look_around" if horror else "idle",{
        "lookaround":"look_around","shiver":"tremble","trembling":"tremble","nodding":"nod"})
    pace=_range(raw.get("pace"),.9 if horror else 1,.75,1.25)
    pause=_range(raw.get("pause_after_ms"),320 if agile and horror else 190 if agile else 650 if horror else 450,100,2000,integer=True)
    reaction=optional_text(raw.get("reaction_text"),"",80)
    anchor=optional_text(raw.get("reaction_anchor"),"",200)
    if not reaction or not anchor or anchor not in text or len(reaction.split())>12:
        reaction=anchor=""
    from . import sound_prompt
    return ScriptLine(speaker=speaker,text=text,agenda=optional_text(raw.get("agenda"),"",600),agenda_kind=_enum(raw.get("agenda_kind"),("point","exchange"),"point"),intent=_enum(raw.get("intent"),get_args(ConversationIntent),None),tone=tone,emotion=emotion,gesture=gesture,
                      sound_design=sound_prompt.decode(raw.get("sound_design"),text) if sound_enabled else None,
                      pace=pace,pause_after_ms=pause,reaction_text=reaction,reaction_anchor=anchor,
                      memory_ref=optional_text(raw.get("memory_ref"),None,100))


def decode_batch(payload,request,slots,require_summary=True):
    """Return verified lines for exactly the requested slots, in source order."""
    raw=payload.get("segments")
    if not isinstance(raw,list):
        raise EditorialResponseError("falta la lista de bloques del guion")
    if len(raw)!=len(slots):
        raise EditorialResponseError(f"se esperaban {len(slots)} bloques y Novita entregó {len(raw)}")
    summary=required_text(payload.get("summary"),"resumen editorial",1600) if require_summary else ""
    caveats=payload.get("caveats")
    if not isinstance(caveats,list):caveats=[]
    caveats=[v.strip() for v in caveats if isinstance(v,str) and 0<len(v.strip())<=400][:8]
    lead=request.narrator;cohost="perlita" if lead=="gizmito" else "gizmito"
    segments=[]
    for item,slot in zip(raw,slots):
        index=slot["slot"];phase=slot["phase"]
        if not isinstance(item,dict):raise EditorialResponseError(f"bloque {index}: formato inválido")
        count=slot.get("line_count",2);speakers=[lead,cohost]*(count//2)
        # Each exchange is a short lead/cohost pair. Preserve the legacy
        # two-line wire contract for existing clients and classic episodes.
        if "exchanges" in item:
            pairs=item["exchanges"]
            if not isinstance(pairs,list) or len(pairs)!=count//2 or not all(isinstance(pair,dict) for pair in pairs):
                raise EditorialResponseError(f"bloque {index}: se requieren {count//2} intercambios de dos intervenciones")
            lines=[pair.get(who) for pair in pairs for who in ("lead","cohost")]
        elif count==2 and ("lead" in item or "cohost" in item):
            lines=[item.get("lead"),item.get("cohost")]
        else:
            lines=item.get("lines")
            if not isinstance(lines,list) or len(lines)!=count:
                raise EditorialResponseError(f"bloque {index}: se requieren {count} intervenciones alternadas")
            for line,who in zip(lines,speakers):
                if isinstance(line,dict) and "speaker" in line and line["speaker"]!=who:
                    raise EditorialResponseError(f"bloque {index}: se esperaba a {who.capitalize()} en ese orden")
        title=optional_text(item.get("title"),{"opening":"Apertura","body":f"Desarrollo {index-1}","closing":"Cierre"}[phase],120)
        objective=optional_text(item.get("objective"),"Desarrollar el tema con ambos presentadores.",400)
        segments.append(ScriptSegment(phase=phase,source_index=slot["source_index"],title=title,objective=objective,
                        lines=[decode_line(line,who,index,request.genre,request.podcast_rhythm!="classic",request.sound_enabled) for line,who in zip(lines,speakers)]))
    if request.podcast_execution=="organic" and request.mode=="live":
        from .organic import agenda_problem
        for segment,slot in zip(segments,slots):
            if problem:=agenda_problem(segment):raise EditorialResponseError(f"bloque {slot['slot']}: {problem}")
    return summary,caveats,segments


def assemble(summary,caveats,segments):
    return PlanDraft(summary=summary,caveats=caveats,segments=segments)


def wire_contract():
    # Compact schema designed to reduce generated output. IDs and indices
    # are already specified in requested_slots, not duplicated in the response.
    direction={"intent":"Opcional: "+" | ".join(get_args(ConversationIntent)),
               "tone":" | ".join(get_args(Tone)),
               "emotion":" | ".join(get_args(Emotion)),
               "pace":"0.75–1.25, opcional","gesture":" | ".join(get_args(Gesture)),
               "pause_after_ms":"100–2000, opcional",
               "reaction_text":"opcional, máximo 80","reaction_anchor":"opcional, cita exacta, máximo 200"}
    return {
        "summary":"Resumen editorial del episodio, máximo 1600 caracteres; en una parte posterior puede omitirse.",
        "caveats":["Advertencias editoriales, opcionales, máximo 8."],
        "segments":[{
            "title":"Título breve del bloque",
            "objective":"Objetivo breve",
            "exchanges":[{
                "lead":{"text":"Intervención del conductor, máximo 600 caracteres",**direction},
                "cohost":{"text":"Intervención propia del copresentador, máximo 600 caracteres",**direction},
            }],
        }],
    }
