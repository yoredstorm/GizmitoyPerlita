"""Select one host by default, with bounded, context-aware editorial exceptions.

Only comments already approved by moderation are eligible. The published
first turn owns the route, so buffering and restoration never select again.
"""
import asyncio
import re
import unicodedata
from . import behavior, moderation, providers, studio, telemetry
from .models import Decision

HOSTS=("gizmito","perlita")
G=r"(?:gizmito|gizmo)"
P=r"(?:perlita|perla)"
H=rf"({G}|{P})"
BOTH=rf"(?:ambos|los dos|{G}\s+(?:y|e)\s+{P}|{P}\s+(?:y|e)\s+{G})"

def addressed_to(text):
    """Narrow explicit Spanish address; merely mentioning a host is not a request."""
    s="".join(c for c in unicodedata.normalize("NFKD",text.casefold()) if not unicodedata.combining(c))
    s=s.strip()
    # A direct request takes precedence over a salutation that names another host.
    direct=re.search(rf"\b(?:que\s+{H}\s+(?:conteste|responda|hable|opine|diga|me\s+responda|me\s+cuente)|(?:pregunta\s+(?:a|para)|respuesta\s+de)\s+{H})\b",s)
    if direct:
        name=next(x for x in direct.groups() if x)
        return "gizmito" if name in ("gizmo","gizmito") else "perlita"
    if (re.search(rf"^(?:[¿¡]\s*)?(?:para\s+)?{BOTH}\s*[,!:¿?]",s)
        or re.search(rf"\b(?:que\s+{BOTH}\s+(?:respondan|contesten|hablen|opinen)|{BOTH}\s+(?:respondan|contesten|que\s+opinan|pueden\s+responder))\b",s)):
        return "both"
    m=re.search(rf"^(?:[¿¡]\s*)?(?:(?:para|solo|solamente)\s+)?{H}\s*[,!:¿?]",s)
    if not m:m=re.search(rf"\b{H}\s+(?:contesta|responde|cuentame|dime|que\s+opinas|por\s+favor\s+(?:responde|contesta)|puedes\s+(?:contestar|responder|decir)|me\s+puedes\s+(?:decir|responder|contestar))\b",s)
    if not m:return None
    name=next((x for x in m.groups() if x),None)
    return "gizmito" if name in ("gizmo","gizmito") else "perlita" if name else None

def fallback_host(ep,comment,explicit=None):
    if explicit in HOSTS:return explicit
    # Recent audience turns only, not the alternating editorial script.
    prior=next((t for t in reversed(ep.turns) if t.action=="answer_comment"),None)
    return ("perlita" if prior.speaker=="gizmito" else "gizmito") if prior else ep.request.narrator

def options(ep,comment,explicit):
    """No more than one optional multi-host branch per three recent answers."""
    if explicit in HOSTS:return [explicit+"_1"]
    recent=[t for t in ep.turns if t.action=="answer_comment"]
    context=ep.context(reveal_story=False)
    latest=next((t.dialogue.text for t in reversed(ep.turns) if not t.comment_id),"")
    scene=behavior.scene(ep.request.genre,"narrate",comment.text,latest,"neutral",ep.request.source_kind)
    pending=bool((context.get("narrative_state") or {}).get("pending_question"))
    sensitive=scene["sensitive"] or ep.request.genre=="horror" or pending or ep.floor_return_due()
    rare=not any(t.decision.studio_chat_depth>1 for t in recent[-3:])
    # Explicit request for both can override the frequency limiter, still no
    # extended discussion on sensitive/factual content or a pending question.
    pair=explicit=="both" or (rare and not sensitive and comment.category in {"question","opinion","critique","suggestion"})
    deeper=(pair and not sensitive and comment.category in {"question","opinion","critique","suggestion"}
            and studio.enabled(ep.request) and ep.request.mode=="live"
            and ep.request.source_kind!="factual"
            and not any(t.decision.studio_chat_depth==4 for t in ep.turns[-12:])
            and (ep.topic_done or studio.can_expand(ep,context,comment)))
    depths=([2] if explicit=="both" else [1,2]) if pair else [1]
    if deeper:depths.append(4)
    return [f"{host}_{depth}" for depth in depths for host in HOSTS]

async def choose(ep,comment,profiles):
    if not moderation.eligible(ep,comment):raise ValueError("El comentario no está aprobado.")
    explicit=addressed_to(comment.text)
    allowed=options(ep,comment,explicit)
    who=fallback_host(ep,comment,explicit)
    fallback=f"{who}_{2 if explicit=='both' else 1}"
    if fallback not in allowed:fallback=allowed[0]
    chosen=fallback;provider="demo" if ep.request.mode=="demo" else "policy"
    model=None;confidence=None;reason="Selección local conservadora"
    if ep.request.mode=="live":
        # Only approved comment, profiles and public dialogue. Never pass the
        # raw review/rejected queue, future points or cached forecasts.
        recent=[{"speaker":t.speaker,"depth":t.decision.studio_chat_depth} for t in ep.turns if t.action=="answer_comment"][-4:]
        tracked=ep.request.audio_enabled and ep.request.track_playback
        published=ep.turns if ep.published_history is None else ep.published_history
        history=[{"speaker":t.speaker,"text":t.dialogue.text[:280]} for t in published
                 if t.action!="commercial" and (not tracked or t.airing_completed_at)][-6:]
        state={"approved_comment":{"text":comment.text,"category":comment.category},
               "explicit_address":explicit,"topic":ep.request.title,"genre":ep.request.genre,
               "source_kind":ep.request.source_kind,"topic_finished":ep.topic_done,
               "hosts":ep.autonomy_profiles(profiles),"published_dialogue":history,
               "recent_answers":recent}
        try:
            with telemetry.episode_scope(ep,"chat_routing"):
                selected,model,confidence=await asyncio.wait_for(providers.route_audience(state,allowed),timeout=8)
            if selected not in allowed:raise ValueError("Ruta fuera de opciones")
            chosen=selected;provider="jev";reason="JEV eligió presentador y extensión según comentario y contexto"
        except (providers.ProviderError,asyncio.TimeoutError,ValueError,TypeError):
            model=None;confidence=None
    speaker,depth=chosen.split("_")
    return Decision(provider=provider,model=model,action="answer_comment",comment_verdict="respond",
                    confidence=confidence,chat_speaker=speaker,studio_chat_depth=int(depth),
                    reason=f"{reason}: {speaker}, {depth} intervención(es)."+(" Petición explícita de audiencia respetada." if explicit else ""))
