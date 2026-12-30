"""Continuous programme lifecycle; a topic closure is not station closure."""
from . import moderation, audience
from .models import EpisodeRequest, EditorialPlan
from uuid import uuid4
from copy import deepcopy
from datetime import datetime,timezone

MAX_TOPICS=8
ROUND_LIMIT=6

def pending(ep):
    return any(moderation.eligible(ep,c) or c.status=="classifying" for c in ep.comments)

def round_count(ep):
    return len({t.comment_id for t in ep.turns[ep.topic_end_turn or len(ep.turns):] if t.action=="answer_comment"})

def can_switch(ep):
    if not ep.request.continuous_show or not ep.topic_done or ep.complete or ep.finish_requested or ep.active_comment_id or not ep.topic_queue:return False
    if ep.request.audio_enabled and ep.request.track_playback and ep.turns and not ep.turns[-1].airing_completed_at:return False
    if ep.topic_end_turn:
        closing=ep.turns[ep.topic_end_turn-1]
        stamp=closing.airing_completed_at if ep.request.audio_enabled and ep.request.track_playback else closing.created_at
        if not stamp:return False
        try:
            elapsed=(datetime.now(timezone.utc)-datetime.fromisoformat(stamp)).total_seconds()
        except (TypeError,ValueError):elapsed=0
        if elapsed<ep.request.audience_break_seconds:return False
    return not pending(ep) or round_count(ep)>=ROUND_LIMIT

def waiting(ep):
    return bool(ep.request.continuous_show and ep.topic_done and not ep.complete and not ep.active_comment_id
        and not any(moderation.eligible(ep,c) for c in ep.comments)
        and not (ep.finish_requested and not pending(ep)) and not can_switch(ep))

def phase(ep):
    if ep.complete:return "finished"
    if not ep.request.continuous_show:return "topic"
    if ep.finish_requested:return "closing"
    if ep.topic_done:return "waiting" if waiting(ep) else "audience"
    return "topic"

def state(ep):
    return {"continuous":ep.request.continuous_show,"phase":phase(ep),"waiting":waiting(ep),
            "topic_index":ep.topic_index,"program_title":ep.program_title,"topic_title":ep.request.title,
            "topic_start_turn":ep.topic_start_turn,"topic_done":ep.topic_done,
            "topic_end_turn":ep.topic_end_turn,"finish_requested":ep.finish_requested,
            "queued":[{"id":x["id"],"title":x["config"]["title"],"review":(x.get("plan") or {}).get("review"),"ready":True} for x in ep.topic_queue],
            "history":[{k:x[k] for k in ("index","title","first_turn","last_turn")} for x in ep.topic_history],
            "round_answered":round_count(ep) if ep.topic_done else 0,"audience_break_seconds":ep.request.audience_break_seconds}

def enqueue(ep,request,plan):
    if not ep.request.continuous_show or ep.complete or ep.finish_requested:raise ValueError("La emisión continua no está abierta.")
    if ep.topic_index+len(ep.topic_queue)>=MAX_TOPICS-1:raise ValueError("Límite de ocho temas por emisión.")
    if request.mode!=ep.request.mode:raise ValueError("El material debe usar el mismo motor.")
    if request.source_mode=="podcast" and (not plan or not plan.approved or plan.review not in {"grounded","demo"}):raise ValueError("La pauta siguiente debe estar validada y aprobada.")
    item={"id":str(uuid4()),"config":request.model_dump(),"plan":plan.model_dump() if plan else None}
    ep.topic_queue.append(item)
    try:
        if ep.store:ep.store.save_episode(ep)
    except Exception:ep.topic_queue.pop();raise
    return item["id"]

def activate(ep):
    if not can_switch(ep):return False
    previous=deepcopy(ep.checkpoint()) if ep.store else None
    item=ep.topic_queue.pop(0)
    previous_revision=ep.plan.revision if ep.plan else ep.topic_index+1
    ep.topic_history.append({"index":ep.topic_index,"title":ep.request.title,"first_turn":ep.topic_start_turn+1,
        "last_turn":len(ep.turns),"config":ep.request.model_dump(),"plan":ep.plan.model_dump() if ep.plan else None})
    # Transport/mix belong to the live programme, not the queued editorial material.
    request=EpisodeRequest.model_validate(item["config"])
    request=request.model_copy(update={k:getattr(ep.request,k) for k in ("audio_enabled","prefetch_enabled","track_playback","automatic_moderation","continuous_show","audience_intelligence","audience_break_seconds")})
    ep.request=request
    ep.plan=EditorialPlan.model_validate(item["plan"]) if item["plan"] else None
    if ep.plan:ep.plan.revision=previous_revision+1
    ep.__post_init__()
    ep.topic_index+=1;ep.topic_start_turn=len(ep.turns);ep.topic_done=False;ep.topic_end_turn=None
    ep.cursor=ep.turns_in_beat=ep.cooldown=0;ep.resume_required=False;ep.prepared=None
    try:
        if ep.store:
            ep.store.save_topic_activation(ep)
    except Exception:
        if previous:ep.load_state(previous)
        raise
    return True
