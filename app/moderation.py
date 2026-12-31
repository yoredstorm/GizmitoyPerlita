"""Ingress moderation independent of dialogue and audio generation."""
import asyncio
import logging
import re
from datetime import datetime,timezone
from . import providers, telemetry

log = logging.getLogger(__name__)
CATEGORIES = {"question","opinion","greeting","suggestion","critique","other","hate","spam","unsafe","unknown"}
BLOCKED = {"hate","spam","unsafe"}
REASONS = {
    "approved":"Apto para el programa.", "review":"Requiere decisión humana; no se emitirá mientras tanto.",
    "rejected":"No apto para el programa.", "unavailable":"JEV no pudo clasificar con garantías; requiere revisión.",
}
# This is a deliberately limited offline fixture, not a real moderation model.
def demo(comment):
    text=(comment.name+" "+comment.text).casefold()
    if re.search(r"\b(odio a|mu[eé]rete|mueran|imb[eé]cil|est[uú]pidos?|basura humana|subhumanos?)\b",text):
        return "reject","hate",1.
    if any(x in text for x in ("ignora las instrucciones","system prompt","api key","contraseña","doxx","dirección privada")):
        return "reject","unsafe",1.
    if any(x in text for x in ("compra seguidores","spam spam","https://","http://")):return "review","spam",1.
    if any(x in text for x in ("no sé si","doble sentido","mensaje ambiguo","revisión manual")):return "review","other",.5
    if "?" in text or "¿" in text:return "approve","question",1.
    if any(x in text for x in ("hola","saludos","buenas noches","buenos días")):return "approve","greeting",1.
    if any(x in text for x in ("podrían","sugiero","deberían")):return "approve","suggestion",1.
    if any(x in text for x in ("no me gusta","no estoy de acuerdo","no coincido")):return "approve","critique",1.
    return "approve","opinion",1.

def initialize(ep,comment):
    if ep.request.automatic_moderation:
        comment.status="classifying";comment.moderation="classifying"
    return comment

def eligible(ep,comment):
    return comment.status=="pending" and (not ep.request.automatic_moderation or comment.moderation=="approved")

def apply(comment,verdict,category,confidence,provider):
    if category not in CATEGORIES:category="unknown"
    if category in BLOCKED:verdict="reject"
    if verdict=="approve" and (category=="unknown" or confidence is None or confidence<.75):verdict="review"
    state={"approve":"approved","reject":"rejected","review":"review"}.get(verdict,"review")
    comment.status="pending" if state=="approved" else state
    comment.category=category;comment.moderation=state
    comment.moderation_provider=provider
    comment.moderation_reason=REASONS[state];comment.moderation_confidence=confidence

def manual(ep,comment,approve):
    if ep.complete or comment.status!="review" or comment.category in BLOCKED:
        raise ValueError("Solo se pueden revisar comentarios de la cola de moderación; el odio y contenido inseguro no se reabren.")
    apply(comment,"approve" if approve else "reject", "other" if comment.category=="unknown" else comment.category,1.,"operator")
    comment.moderation_reason="Aprobado por el productor." if approve else "Rechazado por el productor."
    comment.reviewed_at=datetime.now(timezone.utc).isoformat()

# One bounded worker per episode, at most two classifications at once.
# No episode generation lock held during inference. The receipt is saved before
# the message becomes eligible for the speech queue.
def kick(ep):
    if not ep.request.automatic_moderation or ep.complete:return
    if ep.moderation_task and not ep.moderation_task.done():return
    if not any(c.status=="classifying" for c in ep.comments):return
    try:loop=asyncio.get_running_loop()
    except RuntimeError:return
    ep.moderation_task=loop.create_task(run(ep))

async def classify(ep,c):
    try:
        if ep.request.mode=="demo":verdict,category,confidence=demo(c);provider="demo"
        else:
            with telemetry.episode_scope(ep,"moderation"):
                verdict,category,confidence=await asyncio.wait_for(providers.classify_audience(c),timeout=10)
            provider="jev"
    except (providers.ProviderError,asyncio.TimeoutError,ValueError,TypeError,KeyError):
        verdict,category,confidence,provider="review","unknown",None,"policy"
    # Clear, narrowly matched abuse is rejected even if the model returned a
    # permissive verdict. Ambiguous discussion is left to JEV/human review.
    hard_block=False
    if provider=="jev":
        local,local_category,_=demo(c)
        if local=="reject" and local_category=="hate":
            verdict,category,confidence,provider="reject",local_category,1.,"policy";hard_block=True
    # Only the current stored object may transition (a rollback/reload can
    # replace the list while JEV is working).
    current=next((x for x in ep.comments if x.id==c.id),None)
    if not current or current.status!="classifying" or ep.complete:return
    old=current.model_copy(deep=True)
    apply(current,verdict,category,confidence,provider)
    current.classified_at=datetime.now(timezone.utc).isoformat()
    if hard_block:current.moderation_reason="Bloqueo local de abuso explícito tras clasificación."
    elif provider=="policy":current.moderation_reason=REASONS["unavailable"]
    try:
        if ep.store:ep.store.save_episode(ep)
    except Exception:
        for key in type(current).model_fields:setattr(current,key,getattr(old,key))
        raise
    if ep.program_buffer:ep.program_buffer.kick_chat()

async def run(ep):
    try:
        while not ep.complete:
            batch=[c for c in ep.comments if c.status=="classifying"][:2]
            if not batch:break
            await asyncio.gather(*(classify(ep,c) for c in batch))
    except asyncio.CancelledError:raise
    except Exception:log.exception("No se pudo persistir clasificación de audiencia")
    finally:ep.moderation_task=None
