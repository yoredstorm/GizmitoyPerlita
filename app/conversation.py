"""Stateful turn-taking policies. The editorial cursor always remains authoritative."""
import re
from .models import Acting
from . import showrunner, behavior

BASE={"happiness":.5,"curiosity":.55,"fear":.1,"annoyance":.1,"tenderness":.4}
EMOTIONS={"happy":"happiness","amused":"happiness","relieved":"happiness","curious":"curiosity",
          "surprised":"curiosity","afraid":"fear","worried":"fear","annoyed":"annoyance","tender":"tenderness","sad":"tenderness"}

def emotional_state(turns):
    state={k:{**BASE,"emotion":"neutral","tone":"warm","intensity":.4,"intention":None}
           for k in ("gizmito","perlita")}
    def update(who,acting,tone=None,intent=None,weight=.35):
        dst=state[who]
        for key,base in BASE.items():dst[key]=round(.84*dst[key]+.16*base,3)
        dimension=EMOTIONS.get(acting.emotion)
        if dimension:dst[dimension]=round(min(1,(1-weight)*dst[dimension]+weight*acting.intensity),3)
        dst.update(emotion=acting.emotion,intensity=acting.intensity)
        if tone:dst["tone"]=tone
        if intent:dst["intention"]=intent
    for turn in turns[-32:]:
        update(turn.speaker,turn.dialogue.performance,turn.dialogue.voice.tone,turn.decision.intent)
        # Forecasts may have intended reactions; never treat them as heard.
        cue=turn.interaction if turn.interaction and turn.interaction.status=="ready" else None
        update(turn.listener_character,cue.performance if cue else turn.dialogue.listener,weight=.18)
    return state

def floor_options(turns):
    if len(turns)<2:return ["handoff"]
    last=turns[-1]
    if last.action in {"intro","answer_comment","comment_followup","resume_guide"}:return ["handoff"]
    if last.dialogue.text.rstrip().endswith("?"):return ["handoff"]
    if turns[-2].speaker==last.speaker:return ["handoff"]
    return ["handoff","hold"]

def repetition(text,turns):
    def normalized(t):return set(re.findall(r"\w+",t.casefold()))
    words=normalized(text)
    if len(words)<5:return False
    for t in turns[-12:]:
        other=normalized(t.dialogue.text)
        if len(other)>=5 and len(words&other)/max(1,len(words|other))>=.86:return True
    return False


def scene_direction(request,turns,profile,speaker,relationship=None,has_memory=False,at_boundary=False,thread=None,anchor=""):
    """Bounded local direction; JEV can choose among relevant acts, not move the cursor."""
    options=["advance","question","challenge","interpret","reassure","humor"]
    recent=[t for t in turns[-8:] if not t.comment_id and t.action in {"narrate","banter"}]
    last=recent[-1] if recent else None
    # Use only an immediate program exchange for emotion/contrast. A separate
    # bounded narrative thread may preserve a real program question across chat.
    immediate=last if last is not None and turns and last is turns[-1] else None
    traits=profile.settings.interaction;cognition=profile.settings.cognition
    state=emotional_state(recent)
    relation=relationship or showrunner.relationship_state(recent)
    last_emotion=immediate.dialogue.performance.emotion if immediate else "neutral"
    prior_intent=immediate.decision.intent if immediate else None
    if request.genre=="horror" or last_emotion in {"sad","afraid","worried"} or relation["tension"]>=.38:
        options.remove("humor")
    if has_memory and request.source_kind!="factual":options.append("recall")
    if at_boundary:options.append("transition")
    mine=[t.decision.intent for t in recent if t.speaker==speaker and t.decision.intent]
    pending=(thread or {}).get("pending_question")
    if (pending and pending["speaker"]!=speaker) or (immediate and immediate.speaker!=speaker and immediate.dialogue.text.rstrip().endswith("?")):
        options=[k for k in options if k not in {"question","challenge","humor","recall","transition"}]
        options.extend(["answer","clarify"])
        recommended="answer";moment="reply";why="Pregunta pendiente del otro; responderla o aclarar el punto sin inventar una respuesta."
    elif relation["tension"]>=.38:
        options=[k for k in options if k not in {"challenge","humor","question","recall"}]
        options.append("reconcile")
        recommended="reconcile";moment="quiet";why="Tensión de actuación acumulada: escuchar y buscar un puente concreto, manteniendo una postura propia."
    elif last_emotion in {"afraid","worried","sad"}:
        options=[k for k in options if k not in {"challenge","humor","question"}]
        recommended="reassure" if cognition.empathy>=.65 else "interpret";moment="quiet";why="La emoción requiere escucha, una reacción específica o silencio intencional."
    elif prior_intent=="challenge" and immediate.speaker!=speaker:
        options.extend(["concede","clarify"])
        recommended="concede" if cognition.openness>=.7 else "clarify"
        moment="consider";why="Responder al argumento y reconocer un punto válido si corresponde; no fingir que ambos coinciden."
    elif (thread or {}).get("returning_from_chat"):
        if "transition" not in options:options.append("transition")
        recommended="transition";moment="transition";why="Volver al último detalle del programa sin volver a responder al chat ni anunciar el retorno."
    elif request.genre=="horror":
        recommended="reassure" if cognition.empathy>=.7 and traits.fear_sensitivity>=.67 and last_emotion in {"surprised","afraid"} else "interpret"
        moment="suspense";why="Conservar la tensión sin anticipar la siguiente pista."
    elif request.genre=="comedy" and cognition.playfulness>=.55:
        recommended="humor";moment="playful";why="Cabe complicidad breve vinculada a lo que se acaba de decir."
    elif request.genre=="debate" or (max(cognition.assertiveness,cognition.competitiveness)>=.7 and traits.impulsiveness>=.6 and immediate and immediate.speaker!=speaker):
        recommended="challenge";moment="contrast";why="Ofrecer una perspectiva propia si hay un argumento concreto, no un desacuerdo artificial."
    elif at_boundary:
        recommended="transition";moment="transition";why="Conectar lo que se acaba de conversar con el punto vigente sin anunciar un cambio técnico."
    elif traits.patience<.2 and immediate and immediate.speaker!=speaker and len(immediate.dialogue.text.split())>=20:
        recommended="advance";moment="develop";why="Paciencia muy baja ante una explicación larga: ir al grano, pedir concreción o avanzar con una réplica corta, respetando el punto y el turno."
    elif cognition.playfulness>=.7 and last_emotion in {"happy","amused"}:
        recommended="humor";moment="playful";why="Cabe complicidad breve vinculada a lo que se acaba de decir."
    elif immediate and immediate.speaker!=speaker and traits.curiosity>=.85 and traits.patience>=.55 and cognition.initiative<.5 and "question" not in mine[-2:]:
        recommended="question";moment="explore";why="Una pregunta concreta puede aclarar el detalle actual, sin encadenar preguntas."
    else:
        recommended="advance" if cognition.initiative>=.5 else "interpret";moment="develop";why="Avanzar una idea concreta y variar quién inicia."
    if recommended not in options:recommended="interpret"
    if moment not in {"reply","quiet","consider","transition"} and len(mine)>=2 and mine[-1]==mine[-2]==recommended:
        recommended="advance" if recommended!="advance" else "interpret"
        moment="variety";why="Evitar repetir la misma intención en las últimas intervenciones del personaje."
    # Give the author a scene-specific contrast even if an editorial or
    # emotional priority has already determined the intent.
    if request.genre=="horror":
        if traits.fear_sensitivity<.2:
            why+=" Sensibilidad al miedo muy baja: ante una amenaza, conservar la calma y reaccionar con decisión sin negar el riesgo."
        elif traits.fear_sensitivity>=.8:
            why+=" Sensibilidad al miedo muy alta: ante una amenaza, mostrar cautela, inquietud o buscar seguridad sin alterar los hechos."
    if immediate and immediate.speaker!=speaker and len(immediate.dialogue.text.split())>=20:
        if traits.patience<.2 and "Paciencia muy baja" not in why:
            why+=" Paciencia muy baja: responder concisamente y sin rodeos, sin desatender una pregunta o emoción importante."
        elif traits.patience>=.8:
            why+=" Paciencia muy alta: dejar terminar, escuchar el detalle y responder a su ritmo propio."
    direction={"moment":moment,"recommended_intent":recommended,"reason":why,
            "recent_intents":mine[-3:],"character_emotion":state[speaker]["emotion"],
            "intent_options":list(dict.fromkeys(options))}
    situations=behavior.scene(request.genre,"narrate",anchor,behavior.text_of(immediate),last_emotion,request.source_kind)
    # Never turn accumulated relationship tension into an opportunity to attack.
    if relation["tension"]>=.38:return direction
    return behavior.refine_intent(direction,profile,situations,
        pending=bool(pending and pending["speaker"]!=speaker or immediate and immediate.speaker!=speaker and immediate.dialogue.text.rstrip().endswith("?")),prior_emotion=last_emotion)
