"""Episode-local reactive acting and listening, without another provider call.

Values are artistic direction derived from speech/metadata, not emotions of
real people or acoustic measurements. Projections can support a coherent
buffer, but never establish that a cue was heard.
"""
from . import oral, showrunner, narrative

HOSTS = showrunner.HOSTS
WARM = {"happy", "amused", "tender", "relieved"}
DISTRESS = {"sad", "afraid", "worried"}
DIMS = ("warmth", "curiosity", "fear", "friction")


def _base(profile):
    c, i = profile.settings.cognition, profile.settings.interaction
    return {"warmth": .3 + .4*c.empathy, "curiosity": .25 + .5*i.curiosity,
            "fear": .05 + .25*i.fear_sensitivity, "friction": .05 + .15*(1-i.patience)}


def _clamp(value):
    return max(0., min(1., value))


def _emotion(turn):
    return showrunner.path(turn, "dialogue", "performance", "emotion", default="neutral")


def _cue(turn, *, confirmed=False, audio_enabled=True):
    cue = showrunner.value(turn, "interaction")
    if not cue or showrunner.value(cue, "status") != "ready" or not showrunner.value(cue, "text"):
        return None
    if audio_enabled:
        if not showrunner.value(cue, "audio") or not any(showrunner.value(e,"channel")=="listener" for e in showrunner.value(turn,"timeline",[])):
            return None
        if not confirmed:
            return None
    return cue


def reactive_state(turns, profiles, *, tracked=False, audio_enabled=True, committed_only=False):
    """Bounded decay plus cross-speaker influence, independent of names.

    Only a ready, completed audio cue can add evidence of audible listener
    speech. A projected main line may influence forecast, never published UI.
    """
    base={key: _base(profiles[key]) for key in HOSTS}
    state={key: {**base[key], "last_emotion":"neutral", "source_turn":None} for key in HOSTS}
    count=0
    for turn in narrative.program_turns(turns)[-40:]:
        completed=bool(showrunner.value(turn,"airing_completed_at"))
        if committed_only and tracked and not completed:continue
        speaker=showrunner.value(turn,"speaker")
        if speaker not in HOSTS:continue
        other=next(h for h in HOSTS if h!=speaker)
        for h in HOSTS:
            for d in DIMS:state[h][d]+=.14*(base[h][d]-state[h][d])
        emotion=_emotion(turn)
        intensity=_clamp(showrunner.path(turn,"dialogue","performance","intensity",default=.4))
        intent=showrunner.path(turn,"decision","intent")
        c,i=profiles[other].settings.cognition,profiles[other].settings.interaction
        own,opposite=state[speaker],state[other]
        if emotion in WARM:
            own["warmth"]+=.16*intensity
            opposite["warmth"]+=.16*intensity*c.empathy
            opposite["friction"]-=.09*intensity*c.empathy
        elif emotion in DISTRESS:
            own["fear"]+=.18*intensity if emotion!="sad" else 0
            opposite["fear"]+=.22*intensity*i.fear_sensitivity if emotion!="sad" else 0
            opposite["warmth"]+=.08*intensity*c.empathy
        elif emotion in {"curious","surprised"}:
            own["curiosity"]+=.16*intensity
            opposite["curiosity"]+=.18*intensity*i.curiosity
        elif emotion=="annoyed":
            own["friction"]+=.14*intensity
            opposite["friction"]+=.14*intensity*(1-i.patience)
        if intent=="challenge":
            opposite["curiosity"]+=.06*c.openness
            opposite["friction"]+=.07*(1-i.patience)
        if intent in {"reassure","reconcile","concede"}:
            opposite["fear"]-=.14*c.empathy
            opposite["friction"]-=.16
            opposite["warmth"]+=.09*c.empathy
        own.update(last_emotion=emotion,source_turn=showrunner.value(turn,"index"))
        cue=_cue(turn,confirmed=completed,audio_enabled=audio_enabled)
        if cue:
            h=showrunner.value(cue,"character")
            e=showrunner.path(cue,"performance","emotion",default="neutral")
            if h==other:
                opposite.update(last_emotion=e,source_turn=showrunner.value(turn,"index"))
                if e in WARM:opposite["warmth"]+=.05
                if e in DISTRESS:opposite["fear"]+=.05
        for h in HOSTS:
            for d in DIMS:state[h][d]=_clamp(state[h][d])
        count+=1
    return {"hosts":{h:{**{d:round(state[h][d],3) for d in DIMS},
                         "last_emotion":state[h]["last_emotion"],"source_turn":state[h]["source_turn"]} for h in HOSTS},
            "observed_turns":count,"basis":"confirmed" if tracked and committed_only else "published" if committed_only else "forecast"}


def contract(turns, published, profiles, speaker, context, *, tracked=False, audio_enabled=True):
    """A single specific listening anchor with provenance and a bounded lane.

    The writer may respond naturally within the slot, never change the cursor.
    A hold draws on its own line, a return on the last program line, not chat.
    """
    if context.get("phase")!="body" or context.get("action") not in {"narrate","banter"}:return None
    program=narrative.program_turns(turns)
    if not program:return None
    last=program[-1]
    if last is not turns[-1] and not (context.get("narrative_state") or {}).get("returning_from_chat"):return None
    source=last
    pending=(context.get("narrative_state") or {}).get("pending_question")
    if pending and pending.get("speaker")!=speaker:
        source=next((t for t in reversed(program[-8:]) if showrunner.value(t,"index")==pending.get("turn")),last)
    previous=next((t for t in reversed(published) if showrunner.value(t,"index")==showrunner.value(source,"index")
                   and showrunner.path(t,"dialogue","text")==showrunner.path(source,"dialogue","text")
                   and showrunner.value(t,"media_id")==showrunner.value(source,"media_id")),None)
    basis="confirmed" if previous is not None and showrunner.value(previous,"airing_completed_at") else "published" if previous is not None and not tracked else "provisional"
    text=showrunner.path(source,"dialogue","text",default="")
    if not text:return None
    last_speaker=showrunner.value(source,"speaker")
    quote=text[-320:]
    emotion=_emotion(source)
    intent=showrunner.path(source,"decision","intent")
    own=last_speaker==speaker
    scene=(context.get("behavior_contract") or {}).get("opportunities",{})
    sensitive=bool(scene.get("sensitive") or scene.get("threat") or scene.get("stealth"))
    if pending and pending.get("speaker")!=speaker:
        mode="answer";quote=pending.get("text",quote)[:300]
        guidance="Resuelve lo contestable antes de abrir otro asunto; si la respuesta aún no consta, reconoce qué falta."
    elif (context.get("narrative_state") or {}).get("returning_from_chat"):
        mode="return";guidance="Recoge este detalle del programa y continúa el punto vigente. No reabras el chat."
    elif own:
        mode="extend";guidance="Completa con un pensamiento distinto al propio; no te respondas ni repitas tu frase."
    elif emotion in DISTRESS or emotion=="annoyed":
        mode="care";guidance="Responde a la preocupación o frustración concreta a tu manera; no cambies de tema para bromear ni impongas la misma emoción."
    elif intent in {"challenge","interpret","clarify"}:
        mode="consider";guidance="Toma posición ante el argumento concreto: discrepa, matiza o cambia de opinión con una razón, solo si procede."
    else:
        mode="connect";guidance="Haz que tu réplica dependa del detalle concreto anterior; puedes discrepar, añadir una observación o continuar sin asentimientos de rutina."
    # Bounded freedom, not an extra turn, never on mandatory facts or sensitive material.
    explore=context.get("agenda_kind")=="exchange" and mode in {"connect","consider"} and not sensitive and context.get("source_kind")!="factual" and context.get("genre")!="horror"
    state=reactive_state(turns,profiles,tracked=tracked,audio_enabled=audio_enabled)
    cue=_cue(previous,confirmed=basis=="confirmed",audio_enabled=audio_enabled) if previous is not None else None
    result={"mode":mode,"source":{"turn":showrunner.value(source,"index"),"speaker":last_speaker,"quote":quote,"basis":basis},
            "guidance":guidance,"allow_brief_detour":explore,"affect":state["hosts"][speaker],
            "acting_direction":"Actúa según el cambio de idea y la emoción propia; si procede, una pausa breve para pensar, no un nuevo gesto o susurro por cuota."}
    if explore:result["detour_limit"]="Una observación lateral dentro de este exchange; relaciónala con el punto actual. El siguiente point conserva todos sus hechos."
    if cue:
        result["source_cue"]={"speaker":showrunner.value(cue,"character"),"text":showrunner.value(cue,"text")[:100],"kind":showrunner.value(cue,"kind"),"basis":basis}
    if basis=="provisional":result["condition"]="Texto previo previsto para esta secuencia; responde de modo compatible si no llega a sonar una intervención intercalada. No afirmes haber oído el audio."
    if not profiles[speaker].settings.voice.adapt_emotion:
        result["acting_direction"]="Respeta actuación emocional desactivada; conserva el contenido reactivo sin exigir cambios vocales."
    return result


def adapt_defaults(direction, reception, profile):
    """Small acting defaults for missing metadata, not a forced expression.

    Model-provided tone/timing and profile hard limits still win. Keep the
    operator's adapt_emotion control and don't synthesize any new cue.
    """
    if not direction or not reception or not profile.settings.voice.adapt_emotion:return direction
    result=dict(direction);defaults=dict(direction.get("speaker_defaults",{}))
    if not defaults:return direction
    affect=reception["affect"];base=_base(profile)
    warmth=affect["warmth"]-base["warmth"]
    fear=affect["fear"]-base["fear"]
    curiosity=affect["curiosity"]-base["curiosity"]
    friction=affect["friction"]-base["friction"]
    delta=max(-.07,min(.07,.16*warmth+.12*curiosity-.19*fear+.08*friction))
    defaults["energy"]=round(_clamp(defaults.get("energy",.55)+delta),3)
    defaults["pace"]=round(max(.8,min(1.18,defaults.get("pace",1)+max(-.045,min(.045,.6*delta)))),3)
    # An answer or rapid interjection should not acquire a reflective pause.
    if reception["mode"]=="consider" and profile.settings.cognition.openness>=.65:
        defaults["pause_after_ms"]=max(defaults.get("pause_after_ms",220),300)
    result["speaker_defaults"]=defaults
    return result
