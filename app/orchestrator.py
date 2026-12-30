"""Deterministic publication state machine. No LLM or audio I/O.

A forecast proposes content, never mutates the authoritative cursor. Only a
validated, current turn is allowed to reduce the state and commit a receipt.
"""
from dataclasses import dataclass
from . import studio

@dataclass(frozen=True)
class Transition:
    cursor:int
    turns_in_beat:int
    cooldown:int
    active_comment_id:str|None
    resume_required:bool
    complete:bool
    comment_updates:tuple

    def apply(self,episode):
        for key in ("cursor","turns_in_beat","cooldown","active_comment_id","resume_required","complete"):
            setattr(episode,key,getattr(self,key))
        statuses=dict(self.comment_updates)
        for c in episode.comments:
            if c.id in statuses:c.status=statuses[c.id]

def reduce(episode,turn,candidate=None,comment=None):
    cursor=episode.cursor;position=episode.turns_in_beat;cooldown=episode.cooldown
    active=episode.active_comment_id;resume=episode.resume_required;complete=episode.complete
    updates={}
    if complete or turn.index!=len(episode.turns)+1:raise ValueError("Publicación fuera de secuencia.")
    if turn.action in {"answer_comment","comment_followup"}:
        if not comment or comment.status!="pending":raise ValueError("El comentario ya no está pendiente.")
        if turn.action=="answer_comment" and active:raise ValueError("Hay una conversación de audiencia abierta.")
        if turn.action=="comment_followup" and active!=comment.id:raise ValueError("La réplica no coincide con la conversación abierta.")
    if candidate and candidate.status=="pending":
        if turn.decision.comment_verdict=="reject":updates[candidate.id]="rejected"
        elif turn.decision.comment_verdict=="skip":updates[candidate.id]="skipped"
    if episode.is_podcast and turn.script:
        resume=False;cooldown=max(0,cooldown-1);position+=1
        if position==len(episode.plan.draft.segments[cursor].lines):
            resume=turn.action=="commercial"
            if resume:cooldown=max(1,cooldown)
            cursor+=1;position=0
        if cursor>=len(episode.beats):complete=True
    elif turn.action=="answer_comment":
        active=comment.id
    elif turn.action=="comment_followup":
        if not studio.enabled(episode.request) or studio.chat_count(episode.turns,comment.id)+1>=studio.chat_depth(episode.turns,comment.id):
            updates[comment.id]="answered";active=None;resume=True
            cooldown=1 if episode.request.genre=="audience" and episode.request.dynamic_enabled else 2
    elif turn.action=="outro":
        complete=True;resume=False
    elif turn.action in {"narrate","banter","resume_guide"}:
        resume=False;cooldown=max(0,cooldown-1)
        if episode.is_story:
            if turn.action=="narrate":cursor+=1;position=0
        else:
            position+=1
            if position>=episode.request.turns_per_beat:cursor+=1;position=0
    if complete:
        for c in episode.comments:
            if c.status=="pending" and c.id not in updates:updates[c.id]="skipped"
    return Transition(cursor,position,cooldown,active,resume,complete,tuple(updates.items()))

def current_draft(episode,draft,versions,*,expected_index=True):
    if expected_index and draft.turn.index!=len(episode.turns)+1:return False
    if draft.profile_versions!=versions:return False
    if draft.turn.script and (not episode.plan or draft.turn.script.revision!=episode.plan.revision):return False
    return True
