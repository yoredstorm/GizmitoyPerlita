"""Stateful turn-taking policies. The editorial cursor always remains authoritative."""
import re
from .models import Acting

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


def scene_direction(request,turns,profile,speaker):
    """A local subdirector: suggest a moment to JEV without a network call.

    The decision stays within allowed intents/interactions and never moves the
    approved script cursor or invents a spoken contribution.
    """
    options=["advance","question","challenge","interpret","reassure","humor"]
    recent=[t for t in turns[-8:] if not t.comment_id and t.action in {"narrate","banter"}]
    last=recent[-1] if recent else None
    traits=profile.settings.interaction
    state=emotional_state(recent)
    last_emotion=last.dialogue.performance.emotion if last else "neutral"
    # Avoid levity during fear or grief; preserve room for a serious silence.
    if request.genre=="horror" or last_emotion in {"sad","afraid","worried"}:
        options.remove("humor")
    mine=[t.decision.intent for t in recent if t.speaker==speaker and t.decision.intent]
    if last and last.dialogue.text.rstrip().endswith("?"):
        recommended="interpret";moment="reply";why="Hay una pregunta pendiente; responder antes de abrir otra."
    elif last_emotion in {"afraid","worried","sad"}:
        recommended="reassure" if traits.patience>=.5 else "interpret";moment="quiet";why="La emoción requiere escucha, una reacción específica o silencio intencional."
    elif request.genre=="horror":
        recommended="interpret";moment="suspense";why="Conservar la tensión sin anticipar la siguiente pista."
    elif request.genre=="debate" or (traits.impulsiveness>=.6 and last and last.speaker!=speaker):
        recommended="challenge";moment="contrast";why="Ofrecer una perspectiva propia si hay un argumento concreto, no un desacuerdo artificial."
    elif request.genre=="comedy" or (traits.impulsiveness>=.6 and last_emotion in {"happy","amused"}):
        recommended="humor";moment="playful";why="Cabe complicidad breve vinculada a lo que se acaba de decir."
    else:
        recommended="advance";moment="develop";why="Avanzar una idea concreta y variar quién inicia."
    if recommended not in options:recommended="interpret"
    if len(mine)>=2 and mine[-1]==mine[-2]==recommended:
        recommended="advance" if recommended!="advance" else "interpret"
        moment="variety";why="Evitar repetir la misma intención en las últimas intervenciones del personaje."
    return {"moment":moment,"recommended_intent":recommended,"reason":why,
            "recent_intents":mine[-3:],"character_emotion":state[speaker]["emotion"],
            "intent_options":options}
