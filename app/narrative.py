"""Narrative continuity without another model call or mutable hidden state.

The approved cursor is authoritative. Runtime context contains only actual
program dialogue (or a speculative sequence inside the buffer), never a future
segment title, objective, source excerpt or the private synopsis.
"""
from collections import Counter
import re
from . import showrunner

def program_turns(turns,confirmed=False):
    # Include bookends, but never audience speech, responses or technical bridges.
    return [t for t in turns if not showrunner.value(t,"comment_id")
            and showrunner.value(t,"action") in {"intro","narrate","banter","topic_close","outro"}
            and (not confirmed or bool(showrunner.value(t,"airing_completed_at")))]


def reference(turn):
    return {"turn":showrunner.value(turn,"index"),"speaker":showrunner.value(turn,"speaker"),
            "text":showrunner.path(turn,"dialogue","text",default="")[:340]}


def question_at_end(turn):
    if not turn:return None
    text=showrunner.path(turn,"dialogue","text",default="").strip()
    if not text.endswith("?"):return None
    # No inferential resolution; only a visibly open last question.
    questions=re.findall(r"¿[^?]+\?",text)
    return {**reference(turn),"text":(questions[-1] if questions else text[-240:])[:300]}


def live_state(turns,cursor,line_index,total,*,phase=None,line_total=None,scene=None,after_chat=False):
    """Current dramatic function and bounded prior references; no future copy."""
    program=program_turns(turns)
    last=program[-1] if program else None
    # Preserve a pending program question over a completed chat exchange, but
    # never mistake an audience question for a program thread.
    open_question=question_at_end(last)
    if last and turns[-1] is not last:
        tail=[t for t in turns if showrunner.value(t,"index",0)>showrunner.value(last,"index",0)]
        if len(tail)>4 or any(not showrunner.value(t,"comment_id") and showrunner.value(t,"action") not in {"resume_guide","commercial"} for t in tail):
            open_question=None
    after_chat=bool(after_chat or (last and turns[-1] is not last and showrunner.value(turns[-1],"action") in {"answer_comment","comment_followup","resume_guide"}))
    objective="develop"
    if phase=="opening":objective="hook"
    elif phase=="closing":objective="payoff"
    elif after_chat:objective="return"
    elif line_index==0 and cursor>0:objective="bridge"
    elif line_total and line_index==line_total-1:objective="land"
    directions={
        "hook":"Abrir con un detalle concreto del tema sin anticipar una revelación.",
        "develop":"Añadir una idea o reacción propia que desarrolle el punto vigente.",
        "return":"Recoger un detalle del último intercambio del programa; retomar sin anunciar una interrupción ni repetir la respuesta al chat.",
        "bridge":"Conectar brevemente lo último dicho con el punto vigente, sin saltar a otro bloque.",
        "land":"Dar cierre local a la idea si el punto lo permite; no inventar un adelanto.",
        "payoff":"Recoger una idea concreta que ya se habló, cerrar con sentido sin repetir todo ni fingir consenso.",
    }
    result={"block":min(cursor+1,total),"total_blocks":total,"line":line_index+1,
            "objective":objective,"direction":directions[objective],"returning_from_chat":after_chat}
    if line_total:result["lines_in_block"]=line_total
    if scene:
        result["stage"]=scene.get("moment")
        result["target_intensity"]=scene.get("intensity")
    if last:result["last_program_line"]=reference(last)
    if open_question and phase not in {"opening","closing"}:
        result["pending_question"]=open_question
    # Real opening words provide a bounded anchor for a late callback, even
    # after they have dropped out of the short conversation window.
    if objective=="payoff" and program:
        opening=next((t for t in program if showrunner.value(t,"action")=="intro"),None)
        if opening:result["opening_anchor"]=reference(opening)
    return result


def block_contract(draft,genre):
    """Private operator outline; derived from the reviewed draft, not new facts."""
    arc=showrunner.narrative_map(genre,sum(s.phase=="body" for s in draft.segments))
    out=[];arc_index=0
    for i,segment in enumerate(draft.segments):
        if segment.phase in {"commercial","explore"}:
            direction={"moment":"quiet" if segment.phase=="commercial" else "conversation","intensity":.45,"direction":segment.objective,"purpose":segment.objective,"entry":"Pausa señalizada" if segment.phase=="commercial" else "Explorar lo ya dicho","exit":"Volver al hilo"}
        else:
            direction=arc[arc_index];arc_index+=1
        item={**direction,"block":i+1,"title":segment.title,"objective":segment.objective,"phase":segment.phase,
              "planned_lines":len(segment.lines),"intents":dict(Counter(l.intent for l in segment.lines if l.intent))}
        out.append(item)
    return out


def progress(plan,turns,confirmed=False):
    if not plan:return None
    ts=program_turns(turns,confirmed)+[t for t in turns if showrunner.value(t,"action")=="commercial" and (not confirmed or showrunner.value(t,"airing_completed_at"))]
    published=program_turns(turns)+[t for t in turns if showrunner.value(t,"action")=="commercial"]
    counts=Counter(showrunner.path(t,"script","segment_index") for t in ts if showrunner.value(t,"script"))
    committed=Counter(showrunner.path(t,"script","segment_index") for t in published if showrunner.value(t,"script"))
    blocks=[]
    for i,s in enumerate(plan.draft.segments,1):
        n=len(s.lines);count=min(n,counts[i]);pub=min(n,committed[i])
        blocks.append({"block":i,"title":s.title,"objective":s.objective,"phase":s.phase,
                       "planned":n,"delivered":count,"published":pub,
                       "status":"done" if count==n else "pending"})
    active=next((b for b in blocks if b["status"]!="done"),None)
    if active:active["status"]="active"
    return {"blocks":blocks,"current_block":active["block"] if active else None,
            "delivered":sum(b["delivered"] for b in blocks),"planned":sum(b["planned"] for b in blocks),
            "basis":"confirmed" if confirmed else "published"}
