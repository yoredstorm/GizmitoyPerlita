"""Optional sibling chemistry with bounded, grounded episode memory.

The recent projected dialogue may guide a reply, but only published (and, when
tracked, completed) program turns can become a long-range callback. No extra
inference or audio request, no random/periodic joke quotas.
"""
import re
from . import behavior, oral, showrunner

MOVES = {
    "tease": "Picardía cariñosa sobre UN detalle que el otro acaba de decir; nunca ataques a la persona.",
    "imagine": "Una comparación o situación absurda inequívocamente imaginaria, ligada al detalle actual; no añade sucesos al relato.",
    "literal": "Si una expresión admite doble sentido, juega con su lectura literal; si no, responde normalmente.",
    "detail": "Observa un detalle concreto que el otro pasó por alto; no abras un tema ni una pregunta solo por jugar.",
    "reconsider": "Si te convence una razón concreta, cambia o matiza tu propia postura; no finjas acuerdo ni inventes opiniones anteriores.",
    "contagion": "Si el momento realmente te hace gracia, recoge la alegría del otro con una réplica breve o risa contenida; no repitas su chiste.",
    "callback": "Recupera el detalle real del mismo episodio solo si encaja ahora; dale un giro distinto, sin repetir la frase ni anunciar que la recuerdas.",
    "anticipate": "Si la idea del hablante ya es deducible antes del ancla, el oyente puede completarla o contradecirla brevemente; el hablante recoge esa entrada. No adivines hechos ni cortes palabras.",
}
PLAY = {"tease", "imagine", "literal", "contagion", "callback"}
WARM = {"happy", "amused", "relieved"}
SERIOUS_EMOTION = {"sad", "worried", "afraid", "annoyed"}
STOP = set("""ahora aquello algunos algunas antes asunto aunque cada caso como cosa cosas creo cuando
cuenta cual deben decir deja desde donde ellos entonces estaba estas este esto estos estamos
existe falta forma fuera guia hace hacer hacia hasta hecho hechos historia idea ideas
intercambio les llega llego linea luego mayor mejor menos mismo momento mucha mucho nada
nadie nueva nuevo nunca otra otras otro otros parte pasar pero poco podemos porque
podria punto pues pregunta respuesta relato sigue sobre solo tambien tanto tema tiene
tienen todos toda todo turnos vamos veces verdad volver visto decir dijo dice hablar
gizmito perlita hermano hermana""".split())
ALL_CLEAR = re.compile(r"\b(?:no hay peligro|no era una amenaza|falsa alarma|estamos a salvo|todo est[aá] bien|fue una confusi[oó]n)\b", re.I)
FIGURATIVE = re.compile(r"\b(?:literalmente|como si|parec[ií]a|ni en sue[nñ]os|de otro planeta|me muero de risa|volando|enorme|gigante|millon[a-z]*|siempre|jam[aá]s)\b", re.I)


def key(turn):
    s = turn.script
    return f"{s.revision}:{s.segment_index}:{s.line_index}" if s else f"turn:{turn.index}"


def keywords(text):
    return {w for w in oral.words(text) if len(w) >= 4 and w not in STOP and not w.isdigit()}


def _program(turns):
    return [t for t in turns if not t.comment_id and t.action in {"intro", "narrate", "banter"}]


def _offer(turn):
    return turn.script.spark if turn.script else None


def resting(turns):
    prior=_program(turns)
    return (any(_offer(t) for t in prior[-3:]) or
            sum(bool(t.decision.intent=="humor" or (t.script and t.script.spark_used and
                     t.script.spark in PLAY)) for t in prior[-4:])>=2)


def _quote(text, current):
    # Exact contiguous excerpt, never a generated summary of a past remark.
    if len(text) <= 320:
        return text
    sentences = [s.strip() for s in re.split(r"(?<=[.!?…])\s+", text) if 8 <= len(s.strip()) <= 320]
    if not sentences:
        return ""
    return max(sentences, key=lambda s: len(keywords(s) & current))


def callback(turns, published, current, speaker, used, *, confirmed):
    recent_keys = {key(t) for t in _program(turns)[-6:]}
    marks = keywords(current)
    if not marks:
        return None
    candidates = []
    for t in reversed(_program(published)[-80:]):
        ref = key(t)
        if ref in recent_keys or ref in used or confirmed and not t.airing_completed_at:
            continue
        if behavior.SERIOUS.search(t.dialogue.text):
            continue
        emotion = t.dialogue.performance.emotion
        if t.decision.intent != "humor" and emotion not in WARM | {"surprised"} and not (t.script and t.script.spark_used):
            continue
        quote = _quote(t.dialogue.text, marks)
        overlap = keywords(quote) & marks
        if not overlap:
            continue
        # A single concrete shared detail can recover a running joke, but
        # surprise alone needs more than one shared word.
        if len(overlap) == 1 and emotion == "surprised" and t.decision.intent != "humor":
            continue
        score = 2 * len(overlap) + (emotion == "amused") + (t.decision.intent == "humor") + .25 * (t.speaker != speaker)
        candidates.append((score, t, quote))
    if not candidates:
        return None
    _, t, quote = max(candidates, key=lambda row: row[0])
    return {"ref": key(t), "turn": t.index, "speaker": t.speaker, "text": quote}


def opportunity(turns, published, profile, listener, context, *, confirmed=False):
    """Return at most one optional move, parameterized by the current profiles.

    Cooldown is based on actual/projected prior opportunities and behavior,
    not on an even/odd turn number. Stored offers prevent repeating a declined
    suggestion. Memory sources, unlike cooldowns, never include projections.
    """
    if context.get("agenda_kind") != "exchange" or context.get("phase") != "body":
        return None
    thread = context.get("narrative_state") or {}
    if thread.get("pending_question") or thread.get("returning_from_chat"):
        return None
    if not turns or turns[-1].comment_id or turns[-1].action not in behavior.BODY:
        return None
    prior = _program(turns)
    if not prior or prior[-1] is not turns[-1]:
        return None
    last = prior[-1]
    if last.speaker == profile.character:
        return None
    scene = context.get("behavior_contract", {}).get("opportunities", {})
    point = context.get("punto_aprobado", "")
    if scene.get("sensitive") or scene.get("threat") or scene.get("stealth") or context.get("source_kind") == "factual":
        return None
    if behavior.SERIOUS.search(point + " " + last.dialogue.text):
        return None
    if last.dialogue.text.rstrip().endswith("?") or last.dialogue.performance.emotion in SERIOUS_EMOTION:
        return None
    if context.get("genre") == "horror":
        # Tension is the default; relief has to be explicitly established.
        if not ALL_CLEAR.search(point + " " + last.dialogue.text):
            return None
    relation = context.get("relationship_state") or showrunner.BASE
    if relation.get("tension", 0) >= .30:
        return None
    c, i = profile.settings.cognition, profile.settings.interaction
    lc, li = listener.settings.cognition, listener.settings.interaction
    # One natural response to a genuine playful remark may follow the
    # invitation that produced it; never cascade simulated laughs. This is
    # about the known content/emotion, not proof of audible laughter.
    if (last.dialogue.performance.emotion=="amused" and c.empathy>=.6 and c.playfulness>=.35
            and last.script and last.script.spark_used and last.script.spark in {"tease","imagine","literal","callback"}
            and not any(_offer(t)=="contagion" for t in prior[-4:])):
        return {"kind":"contagion","direction":MOVES["contagion"]}
    if any(_offer(t) for t in prior[-3:]):
        return None
    previous_moves = [_offer(t) for t in prior[-12:] if _offer(t)]
    used = {t.script.spark_ref for t in prior if t.script and t.script.spark_ref}
    recent_jokes = sum(bool(t.decision.intent == "humor" or (t.script and t.script.spark_used and t.script.spark in PLAY))
                       for t in prior[-4:])
    if not keywords(last.dialogue.text):
        return None
    current = point + " " + " ".join(t.dialogue.text for t in prior[-2:])
    old = callback(turns, published, current, profile.character, used, confirmed=confirmed)
    scores = {}
    # Neutral situations may invite play for a playful, proactive character;
    # a quiet personality can still contribute observation or reconsideration.
    if c.playfulness >= .35 and recent_jokes < 2:
        if old and ("callback" not in previous_moves) and (c.initiative >= .4 or c.playfulness >= .65):
            scores["callback"] = .82 + .2 * c.playfulness
        if c.playfulness >= .65 and c.initiative >= .5 and not recent_jokes:
            scores["imagine"] = .45 + .25*c.playfulness + .15*c.initiative
            if relation.get("complicity", .7) >= .6:
                scores["tease"] = .32 + .22*c.playfulness + .18*c.assertiveness + .08*c.empathy
            if FIGURATIVE.search(last.dialogue.text):
                scores["literal"] = .64 + .20*c.playfulness
        if last.dialogue.performance.emotion == "amused" and c.empathy >= .6:
            # The earlier authored emotion can invite real warmth. Never
            # claim an actual laugh was audible without confirmation.
            scores["contagion"] = .63 + .20*c.empathy + .08*c.playfulness
    if c.openness >= .65 and last.decision.intent in {"challenge", "interpret", "clarify"}:
        mine = next((t for t in reversed(prior[-6:-1]) if t.speaker == profile.character), None)
        if mine and mine.decision.intent in showrunner.STANCE and keywords(mine.dialogue.text) & keywords(last.dialogue.text):
            scores["reconsider"] = .55 + .25*c.openness
    if i.curiosity >= .78 and c.initiative >= .4 and len(keywords(last.dialogue.text)) >= 4:
        scores["detail"] = .43 + .20*i.curiosity + .10*c.initiative
    if (context.get("natural_turntaking") and "overlap" in context.get("interaction_options", [])
            and li.interruptions >= .75 and li.impulsiveness >= .65 and lc.initiative >= .65
            and len(oral.words(last.dialogue.text)) >= 8):
        scores["anticipate"] = .44 + .17*li.interruptions + .12*lc.initiative
    # Keep a short refractory period for every move, even if never used.
    available = {m: s for m, s in scores.items() if m not in previous_moves[-2:] and s >= .65}
    if not available:
        return None
    move = max(available, key=available.get)
    result = {"kind": move, "direction": MOVES[move]}
    if move == "callback":
        result["detail"] = old
    return result


def valid_usage(raw, context):
    return bool(raw.get("spark_used") is True and context.get("organic_turn") and
                (context.get("spark") or {}).get("kind") in MOVES)
