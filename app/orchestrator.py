"""Deterministic publication state machine. No LLM or audio I/O.

A forecast proposes content, never mutates the authoritative cursor. Only a
validated, current turn is allowed to reduce the state and commit a receipt.
"""
from dataclasses import dataclass
from . import studio, moderation

@dataclass(frozen=True)
class Transition:
    cursor:int
    turns_in_beat:int
    cooldown:int
    active_comment_id:str|None
    resume_required:bool
    complete:bool
    comment_updates:tuple
    topic_done:bool=False
    topic_end_turn:int|None=None

    def apply(self,episode):
        for key in ("cursor","turns_in_beat","cooldown","active_comment_id","resume_required","complete","topic_done","topic_end_turn"):
            setattr(episode,key,getattr(self,key))
        statuses=dict(self.comment_updates)
        for c in episode.comments:
            if c.id in statuses:
                c.status=statuses[c.id]
                if episode.request.automatic_moderation and c.status=="review":
                    c.moderation="review";c.moderation_reason="Respuesta no validada; requiere revisión."

def reduce(episode,turn,candidate=None,comment=None):
    cursor=episode.cursor;position=episode.turns_in_beat;cooldown=episode.cooldown
    active=episode.active_comment_id;resume=episode.resume_required;complete=episode.complete
    updates={}
    topic_done=episode.topic_done;topic_end_turn=episode.topic_end_turn
    if complete or turn.index!=len(episode.turns)+1:raise ValueError("Publicación fuera de secuencia.")
    if turn.action in {"answer_comment","comment_followup"}:
        if not comment or not moderation.eligible(episode,comment):raise ValueError("El comentario ya no está pendiente.")
        if turn.action=="answer_comment" and active:raise ValueError("Hay una conversación de audiencia abierta.")
        if turn.action=="comment_followup" and active!=comment.id:raise ValueError("La réplica no coincide con la conversación abierta.")
    if candidate and moderation.eligible(episode,candidate):
        if turn.decision.comment_verdict=="reject":updates[candidate.id]="rejected"
        elif turn.decision.comment_verdict=="skip":updates[candidate.id]="skipped"
        elif turn.decision.comment_verdict=="review":updates[candidate.id]="review"
    if episode.is_podcast and turn.script:
        resume=False;cooldown=max(0,cooldown-1);position+=1
        if position==len(episode.plan.draft.segments[cursor].lines):
            resume=turn.action=="commercial"
            if resume:cooldown=max(1,cooldown)
            cursor+=1;position=0
        if cursor>=len(episode.beats):
            if episode.request.continuous_show:topic_done=True;topic_end_turn=turn.index;cooldown=0;resume=False
            else:complete=True
    elif turn.action in {"answer_comment","comment_followup"}:
        if turn.action=="answer_comment":
            if turn.decision.chat_speaker and turn.speaker!=turn.decision.chat_speaker:
                raise ValueError("La respuesta no corresponde al presentador seleccionado.")
            depth=turn.decision.studio_chat_depth
            count=1
        else:
            depth=studio.chat_depth(episode.turns,comment.id)
            count=studio.chat_count(episode.turns,comment.id)+1
        if count>=depth:
            updates[comment.id]="answered";active=None;resume=not topic_done
            cooldown=0 if topic_done else 1 if episode.request.genre=="audience" and episode.request.dynamic_enabled else 2
        else:active=comment.id
    elif turn.action=="topic_close":
        topic_done=True;topic_end_turn=turn.index;resume=False;cooldown=0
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
            if c.status=="pending" and c.id not in updates and not episode.request.continuous_show:updates[c.id]="skipped"
    return Transition(cursor,position,cooldown,active,resume,complete,tuple(updates.items()),topic_done,topic_end_turn)

def current_draft(episode,draft,versions,*,expected_index=True):
    if expected_index and draft.turn.index!=len(episode.turns)+1:return False
    if draft.profile_versions!=versions or draft.turn.topic_index!=episode.topic_index:return False
    if draft.turn.script and (not episode.plan or draft.turn.script.revision!=episode.plan.revision):return False
    return True
