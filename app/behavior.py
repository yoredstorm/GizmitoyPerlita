"""Contextual, observable personality policy for the live director.

Numeric sliders are separate controls, not a single average temperament.
We constrain *relevant* performance and intent, never rewrite approved
story facts or treat a prompt hint as proof that a line changed.
"""
import re
from . import oral

RISK=re.compile(r"\b(?:amenaza|peligro|susto|grito[s]?|sombra[s]?|ruido[s]?|golpe[s]?|crujido[s]?|espant[oó]|miedo|terror|oscuridad|oscuro|pasos|susurro[s]?|inquietante|aterrador[a]?|tembl[oó]|asust[a-zó]*|se abrió sola|alguien detrás)\b",re.I)
UNCERTAIN=re.compile(r"\b(?:no (?:sab[ií]a[n]?|sabemos|entend[ií]a[n]?|entiendo|vimos|vio)|qu[eé] lo (?:caus[oó]|provoc[oó])|extrañ[oóa]|raro|misterio|pista|algo|alguien|ruido|sombra|de d[oó]nde|por qu[eé]|c[oó]mo)\b",re.I)
OBJECTION=re.compile(r"\b(?:no estoy de acuerdo|no creo|pero|yo (?:creo|pienso|dir[ií]a)|en cambio|tienes raz[oó]n|prefiero|mejor|opci[oó]n)\b",re.I)
SERIOUS=re.compile(r"\b(?:falleci[a-zó]*|tragedia|duelo|abuso|suicidio|violencia|enfermedad|accidente grave)\b",re.I)
STEALTH=re.compile(r"\b(?:en voz baja|susurr[a-zó]*|que no nos (?:oigan|escuchen)|en silencio|sin hacer ruido)\b",re.I)
PANIC=re.compile(r"\b(?:me muero de miedo|tengo (?:much[ií]simo|demasiado|mucho) miedo|estoy (?:aterrad[oa]|muert[oa] de miedo|en p[aá]nico)|no puedo (?:del miedo|con el miedo)|qu[eé] miedo me da)\b",re.I)
FEARLESS=re.compile(r"\b(?:no me da (?:nada de )?miedo|no tengo (?:nada de )?miedo|nada me asusta|jam[aá]s me asusto)\b",re.I)
BODY={"narrate","banter","resume_guide"}
SPOKEN={"interrupt","overlap","reaction"}

INSTRUCTIONS="""CONTRATO DE PERSONALIDAD OBSERVABLE (1.7.1): behavior_contract identifica las oportunidades concretas del momento y las conductas de SU ficha que deben notarse en lo que dice y cómo lo dice. No leas estos datos ni describas la personalidad: represéntala. Cuando haya oportunidad pertinente, prioriza las exigencias del contrato SOBRE el tono genérico del género y las palabras de respaldo de la pauta. Ante la misma amenaza, una ficha de casi cero miedo analiza o propone comprobar, mientras una de miedo alto expresa cautela/inquietud concreta; no hagas que ambos se asusten por defecto. La curiosidad alta explora una duda específica y la baja va al punto. La impulsividad regula la rapidez y primera impresión de su propia réplica; la paciencia regula cómo tolera el tiempo que tarda el otro. Ambas pueden ser altas a la vez: escuchar sin apurar y, al llegar su turno, responder rápido. Interrumpir al 100% significa aprovechar límites naturales para una réplica breve y pertinente, no cortar palabras ni hablar encima; si listener_opportunity indica oportunidad fuerte, incluye listener_cue del OYENTE con after_text literal intermedio y su voz y emoción propias, sin inventar hechos. A 0% no hay réplica intercalada. Responde primero a una pregunta pendiente; no fuerces preguntas, retos, consuelo ni bromas en cada intervención. Si current_point contiene hechos o emociones de personajes del relato, consérvalos; diferencia la emoción del presentador de la del personaje narrado. Ningún rasgo autoriza revelar futuras pistas, inventar hechos o hacer que una historia cambie de género."""

def text_of(turn):
    return turn.dialogue.text if turn else ""

def scene(genre,action,anchor="",previous_text="",previous_emotion="neutral",source_kind="topic"):
    relevant=action in BODY and source_kind!="factual" and not SERIOUS.search(anchor+" "+previous_text)
    combined=anchor+" "+previous_text
    # Avoid making an explicit all-clear or figurative fear a fresh alarm.
    cleared=bool(re.search(r"\b(?:no hay peligro|no era una amenaza|fue una falsa alarma|estamos a salvo|todo est[aá] bien)\b",anchor,re.I))
    threat=bool(relevant and not cleared and genre in {"horror","storytelling"} and RISK.search(combined))
    return {"body":action in BODY,"sensitive":bool(source_kind=="factual" or SERIOUS.search(combined)),
            "threat":threat,"uncertainty":bool(relevant and UNCERTAIN.search(combined)),
            "long_explanation":len(oral.words(previous_text))>=22,
            "objection":bool(relevant and OBJECTION.search(combined)),
            "emotion":previous_emotion in {"worried","afraid","sad","annoyed"},
            "playful":bool(relevant and genre=="comedy"),"stealth":bool(STEALTH.search(combined))}

def contract(profile,scene,*,intent=None,pending=False,listener=False):
    t=profile.settings.interaction;c=profile.settings.cognition
    result={"profile_version":profile.version,"character":profile.character,
            "opportunities":scene,"requirements":[],"pace_target":round(.84+.28*t.impulsiveness,3),
            "energy_target":round(.40+.32*t.impulsiveness+.12*(c.playfulness-.5),3),
            "impulsiveness":t.impulsiveness,"patience":t.patience,"fear_sensitivity":t.fear_sensitivity,
            "curiosity":t.curiosity}
    def add(name,level,observable):
        result["requirements"].append({"trait":name,"value":round(level*100),"behavior":observable})
    if scene["body"]:
        if t.impulsiveness>=.8:add("impulsividad",t.impulsiveness,"Primera frase directa, rápida y espontánea; puede rectificar luego. No apurar al otro por esta razón.")
        elif t.impulsiveness<=.2:add("impulsividad",t.impulsiveness,"Primera reacción deliberada y ritmo más pausado; evita conclusiones precipitadas.")
    if scene["threat"]:
        if t.fear_sensitivity<=.2:add("miedo",t.fear_sensitivity,"Conserva calma audible, cuestiona o investiga el indicio; no te contagies del pánico del otro.")
        elif t.fear_sensitivity>=.8:add("miedo",t.fear_sensitivity,"Expresa cautela, sobresalto o preocupación concreta por el indicio; pregunta o busca seguridad sin inventar peligro.")
    if scene["uncertainty"] and not listener:
        if t.curiosity>=.8:add("curiosidad",t.curiosity,"Explora UN detalle sin resolver mediante pregunta concreta o hipótesis explícita; si te preguntaron, responde antes.")
        elif t.curiosity<=.2:add("curiosidad",t.curiosity,"Ve al punto y evita abrir nuevas preguntas innecesarias.")
    if scene["long_explanation"]:
        if t.patience>=.8:add("paciencia",t.patience,"Reconoce y deja terminar la explicación sin apurar; al llegar tu turno puedes responder con rapidez.")
        elif t.patience<=.2:add("paciencia",t.patience,"Pide precisión o avance, con respuesta breve y directa sin insultos. No inventes una demora.")
    if scene["objection"] and not listener:
        for name,value,low,high in [
            ("firmeza",c.assertiveness,"Expresa el criterio con tacto.","Sostén una postura concreta con razones, sin agresión."),
            ("apertura",c.openness,"Mantén tu criterio ante objeciones débiles; pide razones.","Reconoce una buena razón concreta si existe, sin ceder por cortesía."),
            ("competitividad",c.competitiveness,"Busca un punto de cooperación en vez de ganar.","Contrasta alternativas con una razón propia, sin hostilidad."),
        ]:
            if value<=.2 or value>=.8:add(name,value,high if value>=.8 else low)
    if scene["emotion"] and not listener:
        if c.empathy>=.8:add("empatía",c.empathy,"Reconoce la emoción específica del otro antes de argumentar.")
        elif c.empathy<=.2:add("empatía",c.empathy,"Respuesta práctica, sin consuelo automático, pero respetuosa.")
    if scene["playful"] and not listener:
        if c.playfulness>=.8:add("espíritu juguetón",c.playfulness,"Remate propio si el detalle lo permite; no bromees por obligación.")
        elif c.playfulness<=.2:add("espíritu juguetón",c.playfulness,"Respuesta sobria; no remates cada frase con humor.")
    if scene["body"] and not scene["sensitive"] and not listener and not pending and intent in {"advance","interpret","transition"}:
        if c.initiative>=.8:add("iniciativa",c.initiative,"Introduce un enfoque o propuesta propia vinculada al hecho vigente.")
        elif c.initiative<=.2:add("iniciativa",c.initiative,"Reacciona primero al detalle propuesto por el otro, sin abrir otro tema.")
    if listener:
        if t.interruptions>=.8:add("interrupción",t.interruptions,"Si hay un límite de frase y un detalle relevante, réplica muy breve; no cortes palabras.")
        elif t.interruptions<=.2:add("interrupción",t.interruptions,"Espera el turno; evita una réplica hablada intercalada.")
    return result

def refine_intent(direction,profile,situations,*,pending=False,prior_emotion="neutral"):
    """Narrow JEV's choices only at a concrete, high-contrast opportunity."""
    if pending or situations["sensitive"] or direction["moment"] in {"reply","consider","transition"}:
        return direction
    t=profile.settings.interaction;c=profile.settings.cognition
    options=list(direction["intent_options"]);mine=direction["recent_intents"]
    preferred=None;reason=None;moment=direction["moment"]
    if situations["threat"] and t.fear_sensitivity<=.2 and prior_emotion!="sad":
        # Hearing a worried sibling is an opportunity to investigate calmly;
        # not a mandate that both become quiet, fearful or reassuring.
        preferred=["interpret","clarify","challenge"]
        if t.curiosity>=.8 and situations["uncertainty"] and "question" not in mine[-1:]:
            preferred.insert(0,"question")
        if c.empathy>=.8:preferred.append("reassure")
        reason="Miedo muy bajo ante un indicio real: análisis sereno, pregunta o comprobación concreta en vez de contagiarse del susto."
        moment="explore" if preferred[0]=="question" else "contrast"
    elif situations["threat"] and t.fear_sensitivity>=.8 and prior_emotion!="sad":
        preferred=["interpret","reassure","question"]
        reason="Miedo alto ante un indicio real: cautela, preocupación específica o búsqueda de seguridad."
        moment="suspense"
    elif situations["long_explanation"] and t.patience<=.2:
        preferred=["clarify","advance","interpret"]
        reason="Paciencia muy baja ante una explicación larga: pedir concreción o avanzar."
        moment="develop"
    elif moment!="quiet" and situations["uncertainty"] and t.curiosity>=.8 and "question" not in mine[-1:]:
        preferred=["question","interpret","clarify"]
        reason="Curiosidad alta ante un detalle sin resolver: explorar una pregunta concreta o una hipótesis."
        moment="explore"
    elif moment!="quiet" and t.curiosity<=.2 and situations["uncertainty"]:
        preferred=["advance","interpret","clarify"]
        reason="Curiosidad baja: priorizar el hecho central sin encadenar preguntas."
        moment="develop"
    if preferred is None:return direction
    # New applicable question/clarification options are valid even in horror;
    # remove only the generic quiet constraint, never unresolved direct questions.
    narrowed=[k for k in preferred if k in options or k in {"question","clarify","challenge"}]
    if not narrowed:return direction
    recommended=narrowed[0] if not (len(mine)>=2 and mine[-2:]==[narrowed[0]]*2) else narrowed[min(1,len(narrowed)-1)]
    return {**direction,"moment":moment,"recommended_intent":recommended,"intent_options":narrowed,
            "reason":reason+" "+direction["reason"],"contrast_enforced":True}

def listener_opportunity(profile,anchor,allowed,turns,scene,*,pending=False):
    t=profile.settings.interaction
    # A concrete body line with a genuine mid-phrase boundary and relevant detail.
    # Never force interruptions in sensitive speech/near a direct question.
    from .dynamics import anchor_char
    if (t.interruptions<.8 or not scene["body"] or scene["sensitive"] or pending
        or not (scene["threat"] or scene["uncertainty"] or scene["objection"] or scene["playful"])
        or len(oral.words(anchor))<14 or anchor_char(anchor,"") is None
        or not SPOKEN.intersection(allowed)):
        return {"strong":False,"reason":"Sin oportunidad clara o no permitida"}
    if any(x.interaction and x.interaction.character==profile.character and x.interaction.kind in SPOKEN for x in turns[-2:]):
        return {"strong":False,"reason":"Ya intervino recientemente"}
    preferred="reaction" if "reaction" in allowed else "interrupt" if "interrupt" in allowed else "overlap"
    return {"strong":True,"preferred":preferred,
            "reason":"Interrupción alta y detalle pertinente en una frase con límite seguro; intervención breve del oyente, no impaciencia."}

def apply_voice(voice,acting,contract_,*,emotion_allowed=True):
    """Server-owned effective performance. Not just fallback metadata."""
    orig={"pace":voice.pace,"energy":voice.energy,"emotion":acting.emotion,"tone":voice.tone}
    imp=contract_["impulsiveness"];target=contract_["pace_target"]
    strength=.42+.30*abs(imp-.5)*2
    voice.pace=round(max(.75,min(1.25,(1-strength)*voice.pace+strength*target)),3)
    voice.energy=round(max(.12,min(.95,.4*voice.energy+.6*contract_["energy_target"])),3)
    env=contract_["opportunities"];fear=contract_["fear_sensitivity"];curiosity=contract_["curiosity"]
    if emotion_allowed and env["threat"]:
        if fear<=.2:
            if acting.emotion in {"afraid","worried"}:
                acting.emotion="curious" if curiosity>=.8 else "neutral"
                acting.intensity=min(acting.intensity,.55)
            if voice.tone=="tense" or (voice.tone=="whisper" and not env["stealth"]):
                voice.tone="curious" if curiosity>=.8 else "serious"
            if acting.emotion=="neutral" and curiosity>=.8:
                acting.emotion="curious";acting.intensity=max(.48,acting.intensity)
                if voice.tone=="warm":voice.tone="curious"
        elif fear>=.8 and acting.emotion in {"neutral","curious","surprised","afraid","worried"}:
            acting.emotion="worried" if acting.emotion not in {"afraid","worried"} else acting.emotion
            acting.intensity=max(.72,acting.intensity)
            if voice.tone in {"warm","curious","serious","playful"}:voice.tone="tense"
            voice.pace=round(max(.75,voice.pace*.94),3)
            voice.energy=round(max(.22,voice.energy-.08),3)
    return {"before":orig,"effective":{"pace":voice.pace,"energy":voice.energy,"emotion":acting.emotion,"tone":voice.tone}}

def apply_dialogue(dialogue,contract_,listener_contract,*,emotion_allowed=True):
    result=apply_voice(dialogue.voice,dialogue.performance,contract_,emotion_allowed=emotion_allowed)
    if emotion_allowed and contract_["opportunities"]["threat"] and contract_["fear_sensitivity"]<=.2 and not contract_["opportunities"]["stealth"]:
        dialogue.vocal_beats=[b for b in dialogue.vocal_beats if b.tone not in {"tense","whisper"}]
    if dialogue.listener_cue:
        apply_voice(dialogue.listener_cue.voice,dialogue.listener_cue.performance,listener_contract,emotion_allowed=emotion_allowed)
    if emotion_allowed and listener_contract["opportunities"]["threat"]:
        # A visible listener response follows the listener's own fear,
        # without fabricating an audible reaction.
        fear=listener_contract["fear_sensitivity"]
        if fear<=.2 and dialogue.listener.emotion in {"afraid","worried"}:
            dialogue.listener.emotion="curious" if listener_contract["curiosity"]>=.8 else "neutral"
            dialogue.listener.intensity=min(.55,dialogue.listener.intensity)
        elif fear>=.8 and dialogue.listener.emotion in {"neutral","curious"}:
            dialogue.listener.emotion="worried";dialogue.listener.intensity=max(.65,dialogue.listener.intensity)
    return result

def local_findings(text,context):
    c=context.get("behavior_contract") or {}
    if not c.get("opportunities",{}).get("threat"):return []
    anchor=context.get("punto_aprobado") or context.get("current_section") or ""
    # Clear first-person contradictions only. Don't reject quoted dialogue
    # or emotional story facts actually present in the approved point.
    if any(q in text for q in ('"', '«','»','“','”')):return []
    fear=c.get("fear_sensitivity",.5)
    if fear<=.2 and PANIC.search(text) and not PANIC.search(anchor):
        return ["reacción de pánico propia pese a miedo muy bajo; conserva el hecho y reacciona con calma"]
    if fear>=.8 and FEARLESS.search(text) and not FEARLESS.search(anchor):
        return ["negación absoluta del miedo pese a alta sensibilidad ante la amenaza; expresa cautela"]
    return []
