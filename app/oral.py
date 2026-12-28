"""Ear-first conversational direction, deterministic local checks and timing.

The approved editorial cursor and provider reviews remain authoritative. These
signals are intentionally small, bounded, and never infer facts or feelings
from unspoken material. They are not a semantic naturalness score.
"""
from collections import Counter
from difflib import SequenceMatcher
import re
import unicodedata

PROGRAM_ACTIONS={"intro","narrate","banter","outro"}
FILLER=(
    "eso nos deja algo en que pensar",
    "sigamos con los detalles que aporta el texto",
    "en el material de referencia aparece este fragmento",
    "eso es muy interesante sigamos con la historia",
    "segun el guion aprobado",
    "en este bloque del guion",
    "continuemos con el siguiente apartado de la pauta",
)
# Deliberately conservative. A name followed by a comma or a quoted
# character speaking within the story is not a speaker label.
LABEL=re.compile(r"^\s*(?:\*{1,2})?(?:gizmito|perlita|narrador|presentador|voz del oyente)(?:\*{1,2})?\s*:",re.I)
STAGE=re.compile(r"\[(?:sfx:|amb:|risas\b|pausa\b|silencio\b|susurra\b|suspira\b|se ríe\b|música\b|aplausos\b|laughs\b|whispers\b|nervously\b|serious\b|curious\b|excited\b|softly\b|sighs\b)[^\]]*\]",re.I)
THREAT=re.compile(r"\b(?:ruido[s]?|golpe[s]?|sombra[s]?|grito[s]?|trueno[s]?|crujido[s]?|amenaza[s]?|miedo|peligro|susto|oscuro|oscuridad|temblor|pasos|susurro[s]?)\b",re.I)

INSTRUCTIONS="""DIRECCIÓN ORAL 1.6 (escribir para quien escucha, no para quien lee):
La historia y el intercambio importan más que anunciar de qué se está hablando. Habla como dos hermanos que conversan al micrófono en español peruano cotidiano, comprensible para cualquier oyente. No infantilices, no menciones constantemente que son chihuahuas, no fuerces diminutivos, jerga ni sonidos de perro. Conserva identidad y límites de sus fichas.
Abre con contenido: un detalle, una respuesta o una observación que nazca de algo que se acaba de oír. Evita saludarse otra vez, repetir nombres en cada línea, «qué interesante», «exactamente», resúmenes de lo evidente y fórmulas de transición. Una interjección aislada puede servir cuando es una reacción auténtica; no llenes el tiempo con ellas. Usa sintaxis oral, frases de longitud desigual, una idea respirable a la vez; alguna autocorrección o frase incompleta intencional puede sonar natural, pero no como tic ni texto cortado. No escribas risas, instrucciones de actuación, etiquetas de personaje ni metadatos en text. La actuación va en sus campos.
Una réplica no es un segundo monólogo. Si el otro pregunta, responde primero cuando se conoce la respuesta; no inventes una. Si hay desacuerdo, explica un motivo y deja que el otro conserve o cambie su posición. Cuando acaba de ocurrir algo, distingue qué se sabe, qué sospechan y qué sienten. Al contar, alterna avance del relato con reacciones concretas sin convertir cada detalle en pregunta. Evita que dos personajes expresen la misma emoción/actitud por defecto; los rasgos actuales y lo escuchado determinan su respuesta. No repitas una reacción intercalada ya oída; si todavía está planificada, no dependas de ella.
En terror, alterna calma y tensión: un susurro o silencio se gana con una pista, no con el género por sí solo. En comedia no remates todo con una broma; en debate no fabriques rivalidad; en temas sensibles evita bromas o dramatización impropia. El ritmo puede ser una réplica corta (1–12 palabras si basta), intercambio (8–30) o desarrollo (15–65); no rellenes para alcanzar una cifra y no omitas hechos centrales para acortarlo. Varía pausas y energía según intención, emoción y personalidad. Usa vocal_beats solo para cambios realmente pertinentes con un inicio literal de frase. 
Si se suministra oral_direction, úsala como contexto bounded: el referente es la última conversación disponible, recent_starts son comienzos ya usados (no frases que copiar), defaults son sugerencias de actuación cuando falta metadata, y los rangos de palabras/pausa son orientativos. No leas estos datos ni hagas afirmaciones sobre el sistema. Si se indica oral_repair, reescribe únicamente la intervención actual preservando su significado y ancla de contenido. Los turnos de la pauta aprobada siguen en orden. Nunca reveles pistas futuras, inventes recuerdos ni conviertas hipótesis en hechos. En lectura íntegra, conserva cada palabra."""
 
def words(text):
    folded=unicodedata.normalize("NFKD",text.casefold())
    return re.findall(r"\w+","".join(c for c in folded if not unicodedata.combining(c)))


def opening(text):
    w=words(text)
    return " ".join(w[:3]) if len(w)>=4 else ""


def question(text):
    return text.rstrip().endswith("?")


def ref(turn):
    return {"turn":turn.index,"speaker":turn.speaker,"text":turn.dialogue.text[-320:]}


def direction(turns, speaker, profile, listener, *, genre, action, intent=None,
              thread=None, anchor="", last_heard_reaction=None):
    """Only earlier program lines; the caller passes at most the current point.

    No audience memories are copied into program direction, no future slot
    content gets here, and no speculative listener cue is promoted to speech.
    """
    thread=thread or {}
    ts=[t for t in turns[-24:] if not t.comment_id and t.action in PROGRAM_ACTIONS]
    is_chat=action in {"answer_comment","comment_followup"}
    last=ts[-1] if ts else None
    other=next((t for t in reversed(ts) if t.speaker!=speaker),None)
    mine=[t for t in ts if t.speaker==speaker][-6:]
    starts=[s for t in mine if (s:=opening(t.dialogue.text))]
    pending=None if is_chat else thread.get("pending_question")
    current=anchor or ""
    threat=genre=="horror" and (bool(THREAT.search(current)) or bool(last and (
        THREAT.search(last.dialogue.text) or last.dialogue.performance.emotion in {"afraid","worried"})))
    if action=="intro":kind="hook"
    elif action=="outro" or thread.get("objective")=="payoff":kind="closing"
    elif is_chat:kind="audience_reply"
    elif pending and pending.get("speaker")!=speaker:kind="answer"
    elif intent in {"answer","clarify","concede","challenge","humor","question"}:kind="exchange"
    elif intent in {"reassure","reconcile"}:kind="reflection"
    elif intent=="transition" or thread.get("returning_from_chat"):kind="bridge"
    else:kind="develop"
    guidance={
        "hook":([10,35],"Introduce un detalle concreto que enganche; evita leer el título como titular y no adelantes el final."),
        "closing":([8,35],"Recoge un detalle ya escuchado y cierra con una frase propia, sin resumen mecánico."),
        "audience_reply":([3,35],"Contesta el comentario actual de forma directa; el segundo hermano añade algo, no repite el saludo."),
        "answer":([3,35],"Responde o aclara la pregunta del otro antes de plantear otra, sin inventar respuestas."),
        "exchange":([2,32],"Intervención ágil y específica; puede ser breve si la idea queda completa."),
        "reflection":([5,35],"Reconoce la emoción o argumento y aporta algo propio, sin convertirlo en sermón."),
        "bridge":([4,30],"Enlaza por el detalle, no anuncies un cambio de apartado ni repitas el chat."),
        "develop":([12,65],"Avanza un dato o acción concreta y deja al otro espacio para reaccionar; no recapitules por rutina."),
    }
    interval,advice=guidance[kind]
    # Metadata fallback follows the real profile, not the character's name.
    def defaults(p, listener=False):
        t=p.settings.interaction;c=p.settings.cognition
        pace=.84+.28*t.impulsiveness
        energy=.55+.18*(t.impulsiveness-.5)+.12*(c.playfulness-.5)
        tone="warm";emotion="neutral";intensity=.40
        if threat and t.fear_sensitivity>=.8:
            tone="tense";emotion="worried";intensity=.72;pace-=.06;energy-=.08
        elif threat and t.fear_sensitivity<.2:
            tone="serious";emotion="neutral";intensity=.43
        elif not listener and kind=="reflection" and c.empathy>=.65:
            tone="reassuring";emotion="tender";intensity=.55;pace-=.04
        elif not listener and intent=="humor" and c.playfulness>=.55 and not threat:
            tone="playful";emotion="amused";intensity=.65;energy+=.08
        elif not listener and intent=="question" and t.curiosity>=.55:
            tone="curious";emotion="curious";intensity=.55
        return {"tone":tone,"emotion":emotion,"intensity":intensity,
                "pace":round(max(.8,min(1.18,pace)),3),"energy":round(max(.3,min(.85,energy)),3),
                "pause_after_ms":220 if kind in {"answer","exchange","audience_reply"} else 420}
    result={"kind":kind,"target_words":interval,"direction":advice,
            "recent_starts":starts[-4:],"speaker_defaults":defaults(profile),
            "listener_defaults":defaults(listener,True)}
    if not is_chat and other:result["last_other_line"]=ref(other)
    if not is_chat and pending and pending.get("speaker")!=speaker:result["question_to_answer"]=pending
    if not is_chat and last_heard_reaction:result["heard_cue"]=last_heard_reaction
    if not is_chat and last:result["last_program_line"]=ref(last)
    return result


def blocking_findings(text, previous=(), *, compare=True):
    """Reject unmistakable mechanical output, not ordinary spoken language.

    A very short confirmation can legitimately recur, a repeated key noun
    can be essential to a story, and semantic claims require JEV, not regex.
    """
    result=[]
    normalized=" ".join(words(text))
    if LABEL.search(text):result.append("etiqueta de hablante al inicio")
    if STAGE.search(text):result.append("acotación de actuación dentro del texto hablado")
    if any(p in normalized for p in FILLER):result.append("fórmula de lectura técnica o relleno")
    if compare:
        current=words(text)
        for earlier in list(previous)[-12:]:
            other=words(earlier)
            if min(len(current),len(other))>=8 and (current==other or
                    SequenceMatcher(None,current,other,autojunk=False).ratio()>=.9):
                result.append("intervención sustancial repetida");break
    return result


def advisories(text, prior_same_speaker=()):
    prefix=opening(text)
    if prefix and sum(opening(t)==prefix for t in list(prior_same_speaker)[-6:])>=2:
        return ["El inicio de frase ya se ha usado varias veces; variar si no es necesario repetirlo."]
    return []


def delivery(dialogue,profile,*,action,genre,intent=None,interaction=None,phase=None,previous=(),organic_mode=False):
    """A single canonical pause for client, reserve, effects and all exports.

    Respect the authored duration within a context-dependent range. It is not
    a deadline for provider completion, and it never changes the spoken text.
    """
    voice=dialogue.voice;acting=dialogue.performance
    count=len(words(dialogue.text))
    last=previous[-1] if previous else None
    last_kind=getattr(getattr(last,"oral_delivery",None),"kind",None)
    if action=="outro" or phase=="closing" and intent=="conclude":
        kind,lo,hi,reason="closing",450,1100,"Dar espacio al cierre."
    elif interaction=="suspense_pause":
        kind,lo,hi,reason="suspense",500,1050,"Pausa dramática autorizada en la escena."
    elif (genre=="horror" and acting.emotion in {"afraid","worried","surprised"}
          and voice.tone in {"tense","whisper","soft"} and acting.intensity>=.7
          and last_kind!="suspense" and not question(dialogue.text)):
        kind,lo,hi,reason="suspense",500,950,"Cambio de tensión; dejar que aterrice la reacción."
    elif question(dialogue.text) or intent=="question":
        kind,lo,hi,reason="handoff",130,370,"Ceder la palabra después de una pregunta."
    elif (acting.emotion in {"sad","tender","relieved"} or intent in {"reconcile","reassure","concede"}):
        kind,lo,hi,reason="reflection",280,720,"Dejar respirar una respuesta emocional o un cambio de postura."
    elif count<=12 or action in {"answer_comment","comment_followup"} or intent in {"answer","challenge","humor"}:
        kind,lo,hi,reason="quick",105,300,"Réplica corta, sin silencio mecánico."
    else:
        kind,lo,hi,reason="develop",180,520,"Respiración conversacional tras una idea."
    # Impulsivity controls the speed of one's own reply/handoff. Patience
    # controls tolerance of the OTHER host, not this outgoing speed.
    traits=profile.settings.interaction
    trim=round(110*(.5-traits.impulsiveness))
    requested=int(voice.pause_after_ms)
    if organic_mode:
        # Natural handoff timing is based on the *actual* length and
        # conversational function rather than the editorial sample's pause.
        # Preserve intentional suspense; ordinary questions and brief
        # acknowledgements get out of the way quickly.
        if kind=="quick" or intent=="acknowledge":
            lo,hi=100,230;target=125 if count<=5 else 185
        elif kind=="handoff":
            lo,hi=110,300;target=150 if count<=12 else 220
        elif kind=="develop":
            lo,hi=140,440;target=min(360,150+count*5)
        elif kind=="reflection":
            lo,hi=230,620;target=320+min(140,count*4)
        elif kind=="suspense":
            lo,hi=440,950;target=650
        else:target=(lo+hi)//2
        resolved=max(lo,min(hi,round(.30*requested+.70*target+trim)))
        reason+=" Cadencia de estudio según la extensión realmente pronunciada."
    else:
        resolved=max(lo,min(hi,requested+trim))
    return {"kind":kind,"pause_ms":resolved,"requested_pause_ms":requested,"reason":reason,"words":count}


def plan_signals(lines):
    """Measurable preflight observations, not a score of human likeness."""
    starts={h:Counter() for h in ("gizmito","perlita")}
    lengths=[];pauses=[];findings=[]
    previous=[]
    for l in lines:
        lengths.append(len(words(l.text)));pauses.append(l.pause_after_ms)
        if prefix:=opening(l.text):starts[l.speaker][prefix]+=1
        findings.extend(blocking_findings(l.text,previous,compare=True))
        previous.append(l.text)
    repeated=[{"speaker":h,"start":p,"count":n} for h,items in starts.items() for p,n in items.items() if n>=3]
    return {"short":sum(n<=12 for n in lengths),"medium":sum(12<n<=30 for n in lengths),
            "long":sum(n>30 for n in lengths),"distinct_planned_pauses":len(set(pauses)),
            "repeated_starts":repeated[:8],"mechanical_findings":len(findings)}
