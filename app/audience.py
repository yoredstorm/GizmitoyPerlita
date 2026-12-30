"""Bounded audience intake and scheduling. Only JEV authorizes speech.

Grouping/priority are local signals, not moderation or proof of sentiment.
External clients must supply normalized IDs and authenticate at ingress.
"""
import unicodedata
from collections import Counter
from uuid import uuid4
from datetime import datetime,timezone
from . import semantic_memory, moderation
from .models import Comment

MAX_PENDING=40
MAX_HISTORY=500
MAX_VIEWER_PENDING=3

def enabled(request):return request.audience_intelligence

def normalized(text):return " ".join(unicodedata.normalize("NFKC",text).casefold().split())

def viewer(c):return (c.platform,c.viewer_id or normalized(c.name))

def rank(ep):
    pending=[c for c in ep.comments if moderation.eligible(ep,c) and c.id!=ep.active_comment_id]
    played=Counter(viewer(c) for c in ep.comments if c.status=="answered")
    topic=ep.request.title+" "+" ".join(t.dialogue.text for t in ep.turns[-6:] if t.action in {"narrate","banter"})
    q=semantic_memory.vector(topic)
    vectors={c.id:semantic_memory.vector(c.text) for c in pending}
    result=[]
    for i,c in enumerate(pending):
        relevance=semantic_memory.cosine(q,vectors[c.id])
        cluster=1+sum(1 for other in pending if other.id!=c.id and viewer(other)!=viewer(c)
                      and len(vectors[c.id])>=3 and semantic_memory.cosine(vectors[c.id],vectors[other.id])>=.72)
        # Earlier, unanswered viewers get a chance even when topical questions are frequent.
        fairness=1/(1+played[viewer(c)])
        age=(len(pending)-i)/max(1,len(pending))
        score=2.5*relevance+.65*("?" in c.text)+.8*fairness+.5*age+min(.6,(cluster-1)*.2)
        result.append((score,i,c,{"relevance":round(relevance,3),"similar_questions":cluster,"viewer_answered":played[viewer(c)]}))
    return sorted(result,key=lambda x:(-x[0],x[1]))

def pick(ep):
    rows=rank(ep)
    return rows[0][2] if rows else None

def priority(ep,c):
    return next((m for _,_,x,m in rank(ep) if x.id==c.id),{})

def summary(ep):
    rows=rank(ep);counts=Counter(c.status for c in ep.comments)
    return {"pending":counts["pending"],"answered":counts["answered"],"rejected":counts["rejected"],"skipped":counts["skipped"],
            "classifying":counts["classifying"],"review":counts["review"],"top":[{"id":c.id,**m} for _,_,c,m in rows[:5]],"max_pending":MAX_PENDING}

def ingest_batch(ep,requests):
    if not ep.request.automatic_moderation:ep.require_plan()
    if ep.complete or ep.finish_requested:raise ValueError("El episodio ya terminó.")
    if not enabled(ep.request):raise ValueError("Activa inteligencia de audiencia al crear el episodio.")
    if any(r.platform=="sim" for r in requests):raise ValueError("Los lotes requieren IDs externos.")
    keys=[(r.platform,r.external_id) for r in requests]
    previous=ep.store.ingress_receipts(ep.id,keys) if ep.store else {}
    # Existing single-message ingress remains idempotent across the two endpoints.
    for c in ep.comments:
        if c.external_id:previous.setdefault((c.platform,c.external_id),("accepted",c.id))
    pending=[c for c in ep.comments if c.status in {"pending","classifying"}]
    per_viewer=Counter(viewer(c) for c in pending)
    seen_text={normalized(c.text) for c in pending}
    committed=[];new_receipts=[];results=[]
    for r in requests:
        key=(r.platform,r.external_id)
        if key in previous:
            old_status,cid=previous[key]
            results.append({"platform":r.platform,"external_id":r.external_id,"status":"duplicate","original_status":old_status,"comment_id":cid});continue
        if len(pending)>=MAX_PENDING or len(ep.comments)+len(committed)>=MAX_HISTORY:
            disposition,cid="capacity",None
        elif per_viewer[viewer(r)]>=MAX_VIEWER_PENDING:
            disposition,cid="viewer_limit",None
        elif normalized(r.text) in seen_text:
            disposition,cid="grouped",None
        else:
            c=moderation.initialize(ep,Comment(id=str(uuid4()),**r.model_dump(),received_at=datetime.now(timezone.utc).isoformat()))
            committed.append(c);pending.append(c);per_viewer[viewer(c)]+=1;seen_text.add(normalized(c.text))
            disposition,cid="accepted",c.id
        previous[key]=(disposition,cid)
        new_receipts.append((r.platform,r.external_id,disposition,cid))
        results.append({"platform":r.platform,"external_id":r.external_id,"status":disposition,"comment_id":cid})
    old_len=len(ep.comments);ep.comments.extend(committed)
    try:
        if ep.store:ep.store.save_ingress_receipts(ep,new_receipts)
    except Exception:
        del ep.comments[old_len:];raise
    return {"received":len(requests),"accepted":len(committed),"results":results,"pending":len(pending)}
