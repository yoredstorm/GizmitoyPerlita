"""Continuous producer: durable rundown, audience-limited rounds and break policy."""
from . import moderation,audience,semantic_memory
from .models import EpisodeRequest,EditorialPlan,ProducerPolicy
from uuid import uuid4
from copy import deepcopy
from datetime import datetime,timezone,timedelta
from math import ceil

MAX_TOPICS=8
ROUND_LIMIT=6

def now():return datetime.now(timezone.utc)
def policy(ep):return ep.producer_policy
def pending(ep):return any(moderation.eligible(ep,c) or c.status=="classifying" for c in ep.comments)

def round_count(ep):
    return len({t.comment_id for t in ep.turns[ep.topic_end_turn or len(ep.turns):] if t.action=="answer_comment"})

def seconds_since(ep,t):
    stamp=t.airing_completed_at if ep.request.audio_enabled and ep.request.track_playback else t.created_at
    if not stamp:return 0
    try:return max(0,(now()-datetime.fromisoformat(stamp)).total_seconds())
    except (TypeError,ValueError):return 0

def elapsed(ep):
    if not ep.topic_end_turn:return 0
    return seconds_since(ep,ep.turns[ep.topic_end_turn-1])

def final_idle_remaining(ep):
    """Final silence starts after the last aired reply, never while speaking.
    None means a countdown is not applicable (including manual hold).
    """
    p=policy(ep)
    if not boundary(ep) or ep.finish_requested or ep.topic_queue or not p.close_when_empty or pending(ep) or not ep.turns:
        return None
    # A received/approved comment near the deadline earns a fresh window.
    # Rejected or review-only comments do not prolong the show.
    return max(0,ceil(max(ep.request.audience_break_seconds,p.close_grace_seconds)-seconds_since(ep,ep.turns[-1])))

def boundary(ep):
    return bool(ep.request.continuous_show and ep.topic_done and not ep.complete and not ep.active_comment_id
        and (not (ep.request.audio_enabled and ep.request.track_playback) or not ep.turns or ep.turns[-1].airing_completed_at))

def round_closed(ep):
    if not boundary(ep) or ep.finish_requested or not ep.topic_queue:return False
    if ep.intermission_until:return True
    seconds=elapsed(ep);p=policy(ep)
    if seconds<ep.request.audience_break_seconds:return False
    return not pending(ep) or round_count(ep)>=p.round_limit or (p.max_round_seconds is not None and seconds>=p.max_round_seconds)

def in_break(ep):
    if not ep.intermission_until or ep.finish_requested:return False
    try:return now()<datetime.fromisoformat(ep.intermission_until)
    except (TypeError,ValueError):return False

def can_switch(ep):
    return round_closed(ep) and (policy(ep).break_seconds==0 or bool(ep.intermission_until) and not in_break(ep))

def auto_close_due(ep):
    p=policy(ep)
    if not boundary(ep) or ep.finish_requested or ep.topic_queue or not p.close_when_empty:return False
    # Explicit maximum still stops new intake at a boundary, draining approved
    # and classifying comments that arrived before the cut-off.
    seconds=elapsed(ep)
    if p.max_round_seconds is not None and seconds>=max(ep.request.audience_break_seconds,p.close_grace_seconds,p.max_round_seconds):
        return True
    return final_idle_remaining(ep)==0

def waiting(ep):
    if not ep.request.continuous_show or not ep.topic_done or ep.complete or ep.active_comment_id:return False
    if in_break(ep):return True
    if auto_close_due(ep):return False
    return not any(moderation.eligible(ep,c) for c in ep.comments) and not (ep.finish_requested and not pending(ep)) and not can_switch(ep)

def phase(ep):
    if ep.complete:return "finished"
    if not ep.request.continuous_show:return "topic"
    if ep.finish_requested:return "closing"
    if in_break(ep):return "break"
    if ep.topic_done:return "waiting" if waiting(ep) else "audience"
    return "topic"

def state(ep):
    return {"continuous":ep.request.continuous_show,"phase":phase(ep),"waiting":waiting(ep),
            "topic_index":ep.topic_index,"program_title":ep.program_title,"topic_title":ep.request.title,
            "topic_start_turn":ep.topic_start_turn,"topic_done":ep.topic_done,"topic_end_turn":ep.topic_end_turn,"finish_requested":ep.finish_requested,
            "queued":[{"id":x["id"],"title":x["config"]["title"],"review":(x.get("plan") or {}).get("review"),"ready":True,
                       "priority":x.get("priority",0),"promotions":len(x["config"].get("promotions",[]))} for x in ep.topic_queue],
            "history":[{k:x[k] for k in ("index","title","first_turn","last_turn")} for x in ep.topic_history],
            "round_answered":round_count(ep) if ep.topic_done else 0,"audience_break_seconds":ep.request.audience_break_seconds,
            "producer_policy":policy(ep).model_dump(),"final_idle_remaining":final_idle_remaining(ep),"intermission_until":ep.intermission_until,
            "producer_decisions":ep.producer_decisions[-8:]}

def require_open(ep):
    if not ep.request.continuous_show or ep.complete or ep.finish_requested:raise ValueError("La emisión continua no está abierta.")

def note(ep,kind,**details):
    ep.producer_decisions=(ep.producer_decisions+[{"kind":kind,"at":now().isoformat(),"topic_index":ep.topic_index,**details}])[-50:]

def item_for(ep,request,plan,priority=0):
    if request.mode!=ep.request.mode:raise ValueError("El material debe usar el mismo motor.")
    if request.source_mode=="podcast" and (not plan or not plan.approved or plan.review not in {"grounded","demo"}):
        raise ValueError("La pauta siguiente debe estar validada y aprobada.")
    return {"id":str(uuid4()),"config":request.model_dump(),"plan":plan.model_dump() if plan else None,"priority":priority}

def enqueue_many(ep,prepared,new_policy=None):
    require_open(ep)
    if ep.topic_index+len(ep.topic_queue)+len(prepared)>=MAX_TOPICS:raise ValueError("Límite de ocho temas por emisión.")
    items=[item_for(ep,*x) for x in prepared]
    old_queue=list(ep.topic_queue);old_policy=ep.producer_policy;old_decisions=list(ep.producer_decisions)
    ep.topic_queue.extend(items)
    if new_policy is not None:ep.producer_policy=new_policy
    if items:note(ep,"queued",count=len(items))
    if new_policy is not None:note(ep,"policy")
    try:
        if ep.store:ep.store.save_episode(ep)
    except Exception:
        ep.topic_queue=old_queue;ep.producer_policy=old_policy;ep.producer_decisions=old_decisions;raise
    return [x["id"] for x in items]

def enqueue(ep,request,plan,priority=0):return enqueue_many(ep,[(request,plan,priority)])[0]

def edit_queue(ep,order=None,remove=None,new_policy=None):
    require_open(ep);old=list(ep.topic_queue);old_policy=ep.producer_policy
    old_break=ep.intermission_until;old_decisions=list(ep.producer_decisions)
    by_id={x["id"]:x for x in old}
    if remove is not None:
        if remove not in by_id:raise ValueError("El tema ya no está en cola.")
        ep.topic_queue=[x for x in old if x["id"]!=remove];note(ep,"removed",title=by_id[remove]["config"]["title"])
        if not ep.topic_queue:ep.intermission_until=None
    if order is not None:
        if len(order)!=len(by_id) or set(order)!=set(by_id):raise ValueError("La programación cambió; actualiza antes de ordenar.")
        ep.topic_queue=[by_id[x] for x in order];note(ep,"reordered")
    if new_policy is not None:ep.producer_policy=new_policy;note(ep,"policy")
    try:
        if ep.store:ep.store.save_episode(ep)
    except Exception:
        ep.topic_queue=old;ep.producer_policy=old_policy;ep.intermission_until=old_break;ep.producer_decisions=old_decisions;raise

def pick_topic(ep):
    if policy(ep).topic_order=="ordered":return 0,"Orden de programación",None
    # Only approved messages indicate audience interest, never raw hate/review.
    candidates=[c.text for c in ep.comments if c.moderation=="approved" and c.status in {"pending","answered"}][-20:]
    query=semantic_memory.vector(" ".join(candidates))
    ranked=[]
    for i,x in enumerate(ep.topic_queue):
        material=x["config"]["title"]+" "+x["config"]["guide"][:1500]
        relevance=semantic_memory.cosine(query,semantic_memory.vector(material))
        ranked.append((round(2*relevance+.3*x.get("priority",0),6),-i,i,relevance))
    score,_,idx,match=max(ranked)
    return idx,"Interés de audiencia aprobado y prioridad editorial",round(match,4)

def _save(ep,old):
    try:
        if ep.store:ep.store.save_episode(ep)
    except Exception:
        ep.finish_requested,ep.intermission_until,ep.producer_decisions=old;raise

def activate(ep):
    if auto_close_due(ep):
        old=(ep.finish_requested,ep.intermission_until,list(ep.producer_decisions))
        ep.finish_requested=True;ep.intermission_until=None;note(ep,"auto_close",reason="Programación agotada; terminó la ventana de audiencia")
        _save(ep,old);return False
    if round_closed(ep) and policy(ep).break_seconds and not ep.intermission_until:
        old=(ep.finish_requested,ep.intermission_until,list(ep.producer_decisions))
        ep.intermission_until=(now()+timedelta(seconds=policy(ep).break_seconds)).isoformat()
        note(ep,"break",seconds=policy(ep).break_seconds);_save(ep,old);return False
    if not can_switch(ep):return False
    previous=deepcopy(ep.checkpoint()) if ep.store else None
    idx,reason,relevance=pick_topic(ep)
    item=ep.topic_queue.pop(idx);count=round_count(ep)
    previous_revision=ep.plan.revision if ep.plan else ep.topic_index+1
    ep.topic_history.append({"index":ep.topic_index,"title":ep.request.title,"first_turn":ep.topic_start_turn+1,
        "last_turn":len(ep.turns),"config":ep.request.model_dump(),"plan":ep.plan.model_dump() if ep.plan else None})
    note(ep,"switch",title=item["config"]["title"],reason=reason,relevance=relevance,round_answered=count)
    request=EpisodeRequest.model_validate(item["config"])
    request=request.model_copy(update={k:getattr(ep.request,k) for k in ("audio_enabled","prefetch_enabled","track_playback","automatic_moderation","continuous_show","audience_intelligence","audience_break_seconds")})
    ep.request=request;ep.plan=EditorialPlan.model_validate(item["plan"]) if item["plan"] else None
    if ep.plan:ep.plan.revision=previous_revision+1
    ep.__post_init__();ep.topic_index+=1;ep.topic_start_turn=len(ep.turns);ep.topic_done=False;ep.topic_end_turn=None;ep.intermission_until=None
    ep.cursor=ep.turns_in_beat=ep.cooldown=0;ep.resume_required=False;ep.prepared=None
    try:
        if ep.store:ep.store.save_topic_activation(ep)
    except Exception:
        if previous:ep.load_state(previous)
        raise
    return True
