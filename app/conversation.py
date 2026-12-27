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
