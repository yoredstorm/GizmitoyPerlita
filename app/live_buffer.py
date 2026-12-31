"""Bounded, rolling production queue for all episode modes.

Narrative slots are stable editorial positions, not publication indices. Chat
can therefore be inserted without throwing away prepared text or speech.
No forecast is published, advances the cursor or writes audience memory.
"""
import asyncio
import copy
import logging
from time import perf_counter, monotonic

from . import dynamics, providers, speech, media_identity, dialogue_audio, studio, telemetry, orchestrator, moderation, show
from .playback import effective_turn_pause
from .director import Episode, PreparedTurn
from .profiles import default_profiles

log=logging.getLogger(__name__)
MAX_TURNS=8
TARGET_SECONDS=40
START_SECONDS=25
START_TURNS=6
LOW_SECONDS=9


def slot_for(turn):
    s=turn.script
    return f"m:{s.segment_index:02}:{s.line_index:02}"


class ProgramBuffer:
    def __init__(self, episode, saved=()):
        self.ep=episode
        self.main=[]
        self.chat=[]
        self.active=False
        self.started=bool(episode.turns)
        self.producer=None
        self.chat_task=None
        self.audio_jobs={}
        self.dialogue_disabled=False
        self.pair_waits={}
        self.dialogue_failures=0
        self.error=None
        self.chat_retry_at=0.
        self.closed=False
        self.production_ratio=None
        self.text_latency_ms=0
        self.voice_latency_ms=0
        self.underruns=0
        self._was_starved=False
        for key,row in saved:
            draft=PreparedTurn.restore(row)
            (self.main if key.startswith("m:") else self.chat).append((key,draft))
        self.main.sort(key=lambda e:e[0])
        self.chat.sort(key=lambda e:e[0])

    @staticmethod
    def program_count(e):
        return sum(t.action not in {"answer_comment","comment_followup"} for t in e.turns[e.topic_start_turn:])

    def keys_remaining(self,e=None):
        e=e or self.ep
        if e.complete:return []
        if e.request.continuous_show and e.topic_done:
            return ["m:final"] if e.finish_requested and not show.pending(e) and not e.active_comment_id else []
        if not e.is_podcast:
            total=2+len(e.beats)*(1 if e.is_story else e.request.turns_per_beat)
            return [f"m:f:{n:05}" for n in range(self.program_count(e)+1,total+1)]
        if not e.plan:return []
        return [f"m:{i+1:02}:{j+1:02}"
                for i,s in enumerate(e.plan.draft.segments) if i>=e.cursor
                for j in range(len(s.lines)) if i>e.cursor or j>=e.turns_in_beat]

    def main_valid(self,d,key):
        t=d.turn
        if t.topic_index!=self.ep.topic_index or t.action in {"answer_comment","comment_followup"} or t.comment_id:return False
        if key=="m:final":return t.action=="outro" and self.ep.finish_requested and self.ep.topic_done
        if self.ep.is_podcast:
            return bool(t.script and t.script.revision==self.ep.plan.revision and slot_for(t)==key)
        return not t.script

    def chat_window(self):
        e=self.ep
        if not e.turns or e.complete:return False
        if e.request.continuous_show and e.topic_done:return not e.cooldown and not show.round_closed(e) and not show.in_break(e)
        if e.cooldown:return False
        if e.is_podcast:return 0<e.cursor<len(e.beats)-1 and e.plan.draft.segments[e.cursor].phase!="commercial"
        return len(self.keys_remaining())>1

    def ready(self,draft):
        return not self.ep.request.audio_enabled or bool(draft.turn.audio and draft.mp3 is not None)

    def reserve(self):
        count=0;seconds=0.
        for _,draft in self.main:
            if not self.ready(draft):break
            t=draft.turn;count+=1
            seconds+=(t.timeline_duration_ms/1000 if t.timeline_duration_ms is not None else
                      t.audio.duration_seconds if t.audio else max(1,len(t.dialogue.text.split())*.4))
            seconds+=effective_turn_pause(t)/1000
        return count,round(seconds,1)

    def chat_ready(self):
        return bool(self.chat) and all(self.ready(d) for _,d in self.chat)

    def boundary(self):
        # Insert after a complete exchange, never between narration and reply,
        # in the introduction or after the closing has started.
        e=self.ep
        if e.request.continuous_show and e.topic_done:return not e.cooldown
        if not e.is_podcast:
            return bool(e.turns and not e.cooldown and (e.is_story or self.program_count(e)%2==0 or len(self.keys_remaining())==1))
        return not e.floor_return_due() and 0<e.cursor<len(e.beats) and e.plan.draft.segments[e.cursor].phase!="commercial" and e.turns_in_beat%2==0 and (
            e.cursor<len(e.beats)-1 or e.turns_in_beat==0) and e.cooldown==0

    def target_seconds(self):
        if not self.ep.request.adaptive_buffer or self.production_ratio is None:return TARGET_SECONDS
        return round(min(90,max(TARGET_SECONDS,40+max(0,self.production_ratio-.65)*50)),1)

    def audio_by_id(self,media_id,channel):
        for _,draft in self.main+self.chat:
            if media_identity.for_draft(draft)==media_id:
                return draft.reaction_mp3 if channel=="reaction" else draft.mp3
        return None

    def head_audio(self, channel="audio"):
        entry=self.next_entry()
        if not entry or not self.ready(entry[1]):
            return None
        draft=entry[1]
        return draft.reaction_mp3 if channel=="reaction" else draft.mp3

    def next_entry(self):
        e=self.ep
        if show.in_break(e):return None
        if e.active_comment_id:
            return self.chat[0] if self.chat and self.chat[0][1].turn.comment_id==e.active_comment_id else None
        if self.chat_ready() and self.boundary():
            return self.chat[0]
        if e.topic_done and show.pending(e):return None
        return self.main[0] if self.main else None

    def status(self):
        e=self.ep;count,seconds=self.reserve()
        next_item=self.next_entry();head=next_item[1] if next_item else None
        working=bool(self.producer and not self.producer.done()) or bool(self.audio_jobs)
        chat_work=bool(self.chat_task and not self.chat_task.done())
        error=(head.audio_error if head and not self.ready(head) else None) or (self.error if not head else None)
        if e.complete:status="finished"
        elif e.is_podcast and (not e.plan or not e.plan.approved):status="awaiting_approval"
        elif head and self.ready(head):status="ready"
        elif error:status="failed"
        elif show.in_break(e):status="waiting_audience"
        elif working or chat_work:status="preparing"
        elif show.waiting(e):status="waiting_audience"
        elif head:status="text_ready"
        else:status="idle"
        remaining=len(self.keys_remaining())
        media_id=media_identity.for_draft(head) if head and self.ready(head) else None
        starved=bool(self.active and self.started and not e.complete and not show.waiting(e) and not (head and self.ready(head)))
        if starved and not self._was_starved:self.underruns+=1
        self._was_starved=starved
        warm=(count>=3 and (seconds>=START_SECONDS or not e.request.audio_enabled)) or count>=START_TURNS or (remaining>0 and count==remaining)
        if e.active_comment_id or e.topic_done:warm=bool(head and self.ready(head))
        chat_status=("responding" if e.active_comment_id else "ready" if self.chat_ready() else
                     "voice_error" if any(d.audio_error for _,d in self.chat) else "preparing" if chat_work or self.chat else "pending" if any(c.status=="pending" for c in e.comments) else "idle")
        return {"kind":"queue","status":status,"index":len(e.turns)+1 if head or working else None,
                "speaker":head.turn.speaker if head else None,"audio_ready":bool(head and head.turn.audio),
                "preparation_ms":head.turn.preparation_ms if head else None,"audio_error":error,
                "ready_turns":count,"text_turns":len(self.main),"ready_seconds":seconds,
                "target_seconds":self.target_seconds(),"media_id":media_id,"production_ratio":self.production_ratio,
                "text_latency_ms":self.text_latency_ms,"voice_latency_ms":self.voice_latency_ms,"reserve_underruns":self.underruns,"max_turns":MAX_TURNS,"warmup_ready":bool(warm and head and self.ready(head)),
                "head_ready":bool(head and self.ready(head)), "active":self.active,
                "sound_ids":list(dict.fromkeys([c.asset_id for c in head.turn.sound_cues]+
                    [c.asset_id for t in e.turns[-1:] for c in t.sound_cues if c.loop_length_ms or c.remaining_ms]))[:4] if head else [],
                "preload_audio_url":f"/api/episodes/{e.id}/buffer/assets/{media_id}/audio" if media_id else None,
                "preload_reaction_url":f"/api/episodes/{e.id}/buffer/assets/{media_id}/reaction" if media_id and head.reaction_mp3 else None,
                "chat_status":chat_status,"chat_ready_turns":sum(self.ready(d) for _,d in self.chat),
                "generation_error":self.error,"reserve_audio_error":next((d.audio_error for _,d in self.main if d.audio_error),None),"generating_text":bool(self.producer and not self.producer.done()),
                "synthesizing":len(self.audio_jobs),"dialogue_failures":self.dialogue_failures,
                "dialogue_available":not self.dialogue_disabled,"show":show.state(e)}

    def versions(self):
        return {k:p.version for k,p in (self.ep.store.profiles() if self.ep.store else default_profiles()).items()}

    def save(self,entries):
        if self.ep.store:self.ep.store.save_buffered(self.ep.id,entries)

    def drop(self,entries):
        if entries and self.ep.store:
            self.ep.store.discard_buffered(self.ep.id,[k for k,_ in entries])
            telemetry.event(self.ep.store,self.ep.id,"discard",count=len(entries))

    def prune(self):
        """Keep a contiguous prefix with the current plan and personality."""
        e=self.ep;expected=self.keys_remaining();versions=self.versions()
        n=0
        for i,(k,d) in enumerate(self.main):
            if i>=len(expected) or k!=expected[i] or not orchestrator.current_draft(e,d,versions,expected_index=False) or not self.main_valid(d,k):
                break
            n+=1
        # A completed audience exchange changes the editorial context. Keep
        # at most the first two cached lines as continuity reserve (and never
        # split a joint take), replace the speculative suffix under the new state.
        if studio.enabled(e.request):
            epoch=studio.epoch(e.turns)
            if epoch:
                keep=min(2,n)
                if keep and keep<n:
                    group=self.main[keep-1][1].turn.dialogue_group
                    if group and group==self.main[keep][1].turn.dialogue_group:keep+=1
                for i in range(keep,n):
                    if self.main[i][1].turn.studio_audience_epoch!=epoch:
                        n=i;break
        stale=self.main[n:];self.main=self.main[:n];self.drop(stale)
        for key,_ in stale:
            timer=self.pair_waits.pop(key,None)
            if timer:timer.cancel()
        if self.chat:
            cid=self.chat[0][1].turn.comment_id
            c=next((c for c in e.comments if c.id==cid),None)
            valid=bool(c and c.status=="pending" and all(d.turn.comment_id==cid for _,d in self.chat))
            if valid and not e.active_comment_id:
                valid=len(self.chat)==self.chat[0][1].turn.decision.studio_chat_depth and all(d.profile_versions==versions for _,d in self.chat)
                # Forgetting an audience memory invalidates unpublished replies.
                if valid and e.store:
                    for _,d in self.chat:
                        r=d.turn.audience_recall
                        if r and r.returning:
                            fresh,_=e.store.recall(e.request.mode,c.name,d.turn.speaker,c.id,c.platform,c.viewer_id)
                            if fresh.previous_replies<r.previous_replies:valid=False
            elif valid and e.active_comment_id:
                valid=cid==e.active_comment_id and len(self.chat)<=studio.chat_depth(e.turns,cid)-studio.chat_count(e.turns,cid) and all(d.turn.action=="comment_followup" and d.profile_versions==versions for _,d in self.chat)
            if not valid:
                self.drop(self.chat);self.chat=[]

    def project(self,forecast=False):
        e=self.ep
        p=Episode(e.request,store=e.store,id=e.id,plan=e.plan)
        p.turns=list(e.turns);p.cursor=e.cursor;p.turns_in_beat=e.turns_in_beat
        # Memory anchors must be from the actual published prefix, not the
        # forecast appended below, even if text-only playback is enabled.
        p.published_history=list(e.turns)
        p.cooldown=e.cooldown;p.complete=e.complete
        p.topic_index=e.topic_index;p.topic_start_turn=e.topic_start_turn;p.topic_done=e.topic_done;p.topic_end_turn=e.topic_end_turn
        p.finish_requested=e.finish_requested;p.program_title=e.program_title
        p.topic_queue=list(e.topic_queue);p.topic_history=list(e.topic_history)
        p.producer_policy=e.producer_policy;p.intermission_until=e.intermission_until;p.producer_decisions=list(e.producer_decisions)
        if forecast:
            # No pending comments enter a forecast. This keeps moderation
            # independent and makes the editorial positions stable.
            for _,d in self.main:self.project_publish(p,d)
        else:
            p.comments=[c.model_copy(deep=True) for c in e.comments]
            p.active_comment_id=e.active_comment_id;p.resume_required=e.resume_required
        return p

    @staticmethod
    def project_publish(p,draft):
        store=p.store;p.store=None
        d=copy.copy(draft);d.turn=draft.turn.model_copy(deep=True)
        d.turn.index=len(p.turns)+1
        try:p._publish(d,False)
        finally:p.store=store

    def _contains(self,key,draft):
        return not self.closed and any(k==key and d is draft for k,d in self.main+self.chat)

    def _audio(self,key,draft):
        if not self.ep.request.audio_enabled or self.ready(draft) or draft.audio_error or key in self.audio_jobs or len(self.audio_jobs)>=2:return
        if not self.dialogue_disabled and self.ep.request.conversational_audio and key.startswith("m:") and dialogue_audio.eligible(draft.turn):
            t=draft.turn;s=t.script
            first=s.line_index if s.line_index%2 else s.line_index-1
            a=f"m:{s.segment_index:02}:{first:02}";b=f"m:{s.segment_index:02}:{first+1:02}"
            entries=dict(self.main)
            left,right=entries.get(a),entries.get(b)
            count,seconds=self.reserve()
            urgent=self.started and count<2 and seconds<LOW_SECONDS
            if not urgent and left and right and all(dialogue_audio.eligible(d.turn) and not self.ready(d) and not d.audio_error for d in (left,right)) and a not in self.audio_jobs and b not in self.audio_jobs and left.turn.speaker!=right.turn.speaker and left.turn.voice_plan.model_id==right.turn.voice_plan.model_id:
                # Reserve both slots; do not race independent synthesis.
                if self.audio_jobs:return
                timer=self.pair_waits.pop(a,None)
                if timer:timer.cancel()
                job=asyncio.create_task(self._synthesize_pair(a,left,b,right))
                self.audio_jobs[a]=self.audio_jobs[b]=job
                return
            if key==a and right is None and b in self.keys_remaining() and not self.error:
                if not urgent:
                    if a not in self.pair_waits:
                        self.pair_waits[a]=asyncio.get_running_loop().call_later(12,self.kick)
                        return
                    if not self.pair_waits[a].when()<=asyncio.get_running_loop().time():return
        timer=self.pair_waits.pop(key,None)
        if timer:timer.cancel()
        self.audio_jobs[key]=asyncio.create_task(self._synthesize(key,draft))

    @telemetry.episode_phase("joint_audio",buffer=True)
    async def _synthesize_pair(self,a,left,b,right):
        start=perf_counter()
        entries=[(a,left),(b,right)]
        try:
            async with self.ep.audio_slots:
                take=await dialogue_audio.synthesize([(d.turn.dialogue.text,d.turn.voice_plan) for _,d in entries])
            if not all(self._contains(k,d) and d.profile_versions==self.versions() for k,d in entries):
                self.prune()
                return
            if len(take.clips)!=2:raise speech.SpeechError("Toma conjunta incompleta.")
            elapsed=round((perf_counter()-start)*1000)
            copies=[]
            group=f"{self.ep.plan.revision}:{a}"
            for i,((k,d),clip) in enumerate(zip(entries,take.clips)):
                new=copy.copy(d);new.turn=d.turn.model_copy(deep=True)
                t=new.turn
                t.audio_render="dialogue";t.dialogue_group=group;t.dialogue_join_next=i==0
                dynamics.attach_scene(self.ep.id,t,dynamics.SceneAudio(clip))
                new.mp3=clip.mp3;new.alignment=clip.alignment;new.audio_error=None
                t.preparation_ms=(t.preparation_ms or 0)+elapsed
                copies.append((k,new))
            # Both clips become durable/visible together, before either is emitted.
            self.save(copies)
            for (_,d),(_,new) in zip(entries,copies):d.__dict__.update(new.__dict__)
            self.voice_latency_ms=elapsed
            duration=sum(c.duration for c in take.clips)
            ratio=elapsed/max(1000,duration*1000)
            self.production_ratio=round(ratio if self.production_ratio is None else .25*ratio+.75*self.production_ratio,3)
        except asyncio.CancelledError:raise
        except Exception:
            log.warning("Diálogo conjunto no disponible; se utilizará voz individual.",exc_info=True)
            self.dialogue_disabled=True
            self.dialogue_failures+=1
            for k,d in entries:
                if self._contains(k,d):d.turn.audio_render="dialogue_fallback"
        finally:
            for k,_ in entries:
                if self.audio_jobs.get(k) is asyncio.current_task():self.audio_jobs.pop(k,None)
            if not self.closed:self.kick()

    @telemetry.episode_phase("audio",buffer=True)
    async def _synthesize(self,key,draft):
        start=perf_counter()
        try:
            for attempt in range(2):
                if not self._contains(key,draft):return
                try:scene=await dynamics.synthesize_scene(draft.turn,self.ep.audio_slots)
                except speech.SpeechError as exc:
                    if attempt==0 and (exc.status==429 or exc.status>=500) and self.active:
                        await asyncio.sleep(1.5);continue
                    draft.audio_error=str(exc);break
                else:
                    if not self._contains(key,draft):return
                    dynamics.attach_scene(self.ep.id,draft.turn,scene)
                    draft.mp3=scene.main.mp3;draft.alignment=scene.main.alignment
                    if scene.reaction:
                        draft.reaction_mp3=scene.reaction.mp3;draft.reaction_alignment=scene.reaction.alignment
                    draft.audio_error=None;break
            if self._contains(key,draft):
                draft.turn.preparation_ms=(draft.turn.preparation_ms or 0)+round((perf_counter()-start)*1000)
                if draft.turn.audio:
                    elapsed=round((perf_counter()-start)*1000)
                    self.voice_latency_ms=elapsed
                    ratio=(draft.turn.preparation_ms or elapsed)/max(1000,draft.turn.timeline_duration_ms or draft.turn.audio.duration_seconds*1000)
                    self.production_ratio=round(ratio if self.production_ratio is None else .25*ratio+.75*self.production_ratio,3)
                self.save([(key,draft)])
        except asyncio.CancelledError:raise
        except Exception:
            log.exception("Error de audio en reserva de emisión")
            if self._contains(key,draft):draft.audio_error="No se pudo guardar o preparar la voz de la reserva."
        finally:
            if self.audio_jobs.get(key) is asyncio.current_task():self.audio_jobs.pop(key,None)
            if not self.closed:self.kick()

    def start(self,retry=False):
        self.ep.require_plan()
        if self.ep.complete or self.closed or not self.ep.request.prefetch_enabled:return self.status()
        self.active=True
        self.prune()
        # Reuse a single unpublished editorial turn left by older versions.
        d=self.ep.prepared
        if d and not self.main and self.keys_remaining() and d.turn.index==len(self.ep.turns)+1 and d.profile_versions==self.versions() and self.main_valid(d,self.keys_remaining()[0]):
            key=self.keys_remaining()[0];self.save([(key,d)]);self.main.append((key,d))
            if self.ep.store:self.ep.store.discard_prepared(self.ep.id)
            self.ep.prepared=None
        elif d and self.ep.active_comment_id and not self.chat and d.turn.action=="comment_followup" and d.turn.comment_id==self.ep.active_comment_id:
            key=f"c:{d.turn.comment_id}:{studio.chat_count(self.ep.turns,d.turn.comment_id)+1}";self.save([(key,d)]);self.chat=[(key,d)]
            if self.ep.store:self.ep.store.discard_prepared(self.ep.id)
            self.ep.prepared=None
        if retry:
            self.error=None;self.chat_retry_at=0.
            for _,d in self.main+self.chat:d.audio_error=None
        self.kick()
        return self.status()

    def pause(self):
        self.active=False
        return self.status()

    def close(self):
        self.active=False;self.closed=True
        for timer in self.pair_waits.values():timer.cancel()
        self.pair_waits.clear()
        for task in [self.producer,self.chat_task,*self.audio_jobs.values()]:
            if task and not task.done():task.cancel()

    def needs_main(self):
        count,seconds=self.reserve()
        return (self.active and self.ep.request.prefetch_enabled and not self.closed and not self.ep.complete and not self.error and
                len(self.main)<MAX_TURNS and len(self.main)<len(self.keys_remaining()) and
                (seconds<self.target_seconds() or count<3))

    def kick(self):
        if not self.active or self.closed or self.ep.complete:return
        moderation.kick(self.ep)
        if self.ep.request.automatic_moderation and self.chat and not self.ep.active_comment_id:
            failed=any(d.audio_error for _,d in self.chat)
            if failed and not any(k in self.audio_jobs for k,_ in self.chat):
                c=next((c for c in self.ep.comments if c.id==self.chat[0][1].turn.comment_id and moderation.eligible(self.ep,c)),None)
                if c:
                    old=c.model_copy(deep=True)
                    c.status="review";c.moderation="review";c.moderation_reason="No se pudo preparar la voz; requiere revisión o reintento del productor."
                    try:
                        if self.ep.store:self.ep.store.save_episode(self.ep)
                    except Exception:
                        for key in type(c).model_fields:setattr(c,key,getattr(old,key))
                        raise
                stale=self.chat;self.chat=[];self.drop(stale)
        # Switch only the real programme, after the finished topic's playback
        # and the bounded audience round. No forecast mutates topic history.
        if not self.ep.lock.locked() and not self.chat and not self.main and show.activate(self.ep):
            self.error=None;self.chat_retry_at=0.
        # Existing text may be voiced even when anticipation is switched off
        # to finish paid/cached material; no additional editorial slots then.
        if self.ep.request.prefetch_enabled:
            count,seconds=self.reserve()
            ordered=self.chat+self.main if self.ep.active_comment_id or count>=3 or seconds>=15 else self.main+self.chat
            for k,d in ordered:self._audio(k,d)
        if self.needs_main() and (not self.producer or self.producer.done()):
            self.producer=asyncio.create_task(self._produce())
        self.kick_chat()

    async def _produce(self):
        try:
            while self.needs_main():
                self.prune()
                p=self.project(forecast=True)
                if p.complete or not self.keys_remaining(p):break
                planned=self.keys_remaining(p)[0]
                start=perf_counter()
                count,seconds=self.reserve()
                # Under sustained pressure prioritize an approved line rather
                # than wait for three more LLM calls. The next point returns
                # to autonomous delivery once the reserve has recovered.
                force=bool(self.started and self.ep.is_autonomous and count<2 and seconds<LOW_SECONDS and self.ep.request.audio_enabled)
                try:
                    draft=await p._build(force_script=force,allow_sound_lookup=False)
                except providers.DialogueFormatError:
                    # One bounded recovery while cached voices keep playing.
                    # Do not publish fabricated dialogue or bypass moderation.
                    log.warning("Reintentando producción de una intervención incompleta; reserva=%s turnos",count)
                    await asyncio.sleep(1.5)
                    if not self.active or self.closed or self.ep.complete:return
                    draft=await p._build(force_script=force,allow_sound_lookup=False)
                if self.closed or self.ep.complete:return
                if studio.enabled(self.ep.request) and draft.turn.studio_audience_epoch!=studio.epoch(self.ep.turns):
                    continue  # do not admit a stale in-flight proposal
                self.prune()
                expected=self.keys_remaining()[len(self.main):]
                if not expected or planned!=expected[0] or not self.main_valid(draft,expected[0]) or draft.profile_versions!=self.versions():
                    continue
                draft.turn.prefetched=True;draft.turn.preparation_ms=round((perf_counter()-start)*1000)
                self.text_latency_ms=draft.turn.preparation_ms
                key=expected[0];self.save([(key,draft)]);self.main.append((key,draft))
                if self.active and self.ep.request.prefetch_enabled:self.kick()
                self.kick_chat()
        except asyncio.CancelledError:raise
        except providers.ProviderError as exc:self.error=str(exc)
        except Exception:
            log.exception("Error de producción de reserva")
            self.error="No se pudo preparar la siguiente intervención de la reserva."
        finally:
            self.producer=None
            if self.active and self.error:self.kick()

    def kick_chat(self):
        e=self.ep
        if not self.active or self.closed or e.complete or self.chat or not e.request.prefetch_enabled:return
        if self.chat_task and not self.chat_task.done():return
        if monotonic()<self.chat_retry_at:return
        count,seconds=self.reserve()
        pending=any(c.status=="pending" for c in e.comments)
        # Give narrative speech priority; a late comment cannot block it.
        if e.active_comment_id or (self.started and pending and self.chat_window() and (count>=2 or e.request.continuous_show and e.topic_done)):
            self.chat_task=asyncio.create_task(self._prepare_chat())

    @telemetry.episode_phase("audience",buffer=True)
    async def _prepare_chat(self):
        e=self.ep
        candidate=None
        try:
            p=self.project();profiles=p.store.profiles() if p.store else default_profiles()
            entries=[]
            if p.active_comment_id:
                cid=p.active_comment_id
                while p.active_comment_id:
                    position=studio.chat_count(p.turns,cid)+1
                    d=await p._build(buffered_chat=True)
                    d.turn.prefetched=True
                    entries.append((f"c:{cid}:{position}",d))
                    self.project_publish(p,d)
            else:
                speaker=p.request.narrator if p.is_story or p.is_podcast else "gizmito";other="perlita" if speaker=="gizmito" else "gizmito"
                legacy=e.prepared
                prior=next((c for c in p.comments if legacy and c.id==legacy.turn.comment_id and c.status=="pending"),None)
                if legacy and prior and legacy.turn.action=="answer_comment" and legacy.profile_versions==self.versions():
                    decision,candidate=legacy.turn.decision.model_copy(deep=True),prior
                else:
                    legacy=None
                    decision,candidate=await p.choose(profiles,speaker,other)
                if not candidate or decision.comment_verdict not in {"respond","skip","reject"}:
                    self.chat_retry_at=monotonic()+8;return
                if decision.comment_verdict!="respond":
                    # Moderation can finish ahead without inventing a spoken
                    # response or writing persistent viewer memory.
                    c=next((x for x in e.comments if x.id==candidate.id),None)
                    if c and c.status=="pending" and not e.complete:
                        previous=c.status;c.status="rejected" if decision.comment_verdict=="reject" else "skipped"
                        try:
                            if e.store:e.store.save_episode(e)
                        except Exception:c.status=previous;raise
                    return
                if self.closed or e.complete or show.in_break(e) or (e.is_podcast and e.cursor>=len(e.beats)-1 and not e.topic_done):return
                start=perf_counter()
                first=legacy if legacy else await p._build(decision_pair=(decision,candidate),buffered_chat=True)
                first.turn.prefetched=True
                if not legacy:first.turn.preparation_ms=round((perf_counter()-start)*1000)
                entries=[(f"c:{candidate.id}:1",first)]
                self.project_publish(p,first)
                while p.active_comment_id:
                    start=perf_counter()
                    position=studio.chat_count(p.turns,candidate.id)+1
                    second=await p._build(buffered_chat=True)
                    second.turn.prefetched=True;second.turn.preparation_ms=round((perf_counter()-start)*1000)
                    entries.append((f"c:{candidate.id}:{position}",second))
                    self.project_publish(p,second)
            if self.closed or e.complete or show.in_break(e) or (e.is_podcast and not e.active_comment_id and e.cursor>=len(e.beats)-1 and not e.topic_done and e.turns_in_beat>0):return
            if any(d.profile_versions!=self.versions() or d.turn.topic_index!=e.topic_index for _,d in entries) or self.chat:return
            self.save(entries);self.chat=entries
            if e.prepared and e.prepared is entries[0][1]:
                if e.store:e.store.discard_prepared(e.id)
                e.prepared=None
            if self.active and e.request.prefetch_enabled:self.kick()
        except asyncio.CancelledError:raise
        except providers.ProviderError:
            # The main stream continues. Bound retries for an unvalidated
            # audience branch; never bypass moderation or block the reserve.
            self.chat_retry_at=monotonic()+10
            if (studio.enabled(e.request) or e.request.automatic_moderation) and candidate and not e.active_comment_id:
                c=next((x for x in e.comments if x.id==candidate.id and x.status=="pending"),None)
                if c:
                    previous=c.model_copy(deep=True)
                    c.studio_attempts=min(2,c.studio_attempts+1)
                    if c.studio_attempts>=2:
                        if e.request.automatic_moderation:
                            c.status="review";c.moderation="review";c.moderation_reason="Respuesta no validada tras dos intentos; requiere revisión."
                        else:c.status="skipped"
                    try:
                        if e.store:e.store.save_episode(e)
                    except Exception:
                        for key in type(c).model_fields:setattr(c,key,getattr(previous,key))
                        raise
        except Exception:
            log.exception("Error preparando comentario en reserva")
            self.chat_retry_at=monotonic()+10
        finally:self.chat_task=None

    def reindex(self,draft):
        d=copy.copy(draft);t=draft.turn.model_copy(deep=True);d.turn=t
        t.index=len(self.ep.turns)+1
        t.media_id=media_identity.for_draft(draft)
        for meta,channel in ((t.audio,"audio"),(t.interaction.audio if t.interaction else None,"reaction")):
            if meta:
                path=f"/api/episodes/{self.ep.id}/turns/{t.index}/{channel}"
                meta.audio_url=path;meta.alignment_url=path+"/alignment"
        return d

    async def consume(self,allow_text=False,expected_index=None):
        e=self.ep
        async with e.lock:
            e.require_plan()
            if expected_index is not None and expected_index!=len(e.turns)+1:return None
            if e.complete:raise ValueError("El episodio ya terminó.")
            self.prune()
            entry=self.next_entry()
            if not entry:
                if show.waiting(e):return None
                raise ValueError("La reserva todavía está preparando el siguiente turno.")
            key,original=entry
            if not self.ready(original) and (not allow_text or key in self.audio_jobs):
                raise ValueError(original.audio_error or "La voz del siguiente turno aún no está lista.")
            # Once a chat reply has begun, the second voice is already cached
            # and stays next even if the program has many ready turns.
            queue=self.main if key.startswith("m:") else self.chat
            queue.remove(entry)
            draft=self.reindex(original)
            try:turn=e._publish(draft,True,buffered_slot=key)
            except Exception:
                queue.insert(0,entry);raise
            self.started=True
            if studio.enabled(e.request) and turn.action in {"answer_comment","comment_followup"} and not e.active_comment_id:
                self.prune()  # discard obsolete suffix before scheduling more audio
            if e.complete:
                self.active=False
                self.drop(self.main+self.chat);self.main=[];self.chat=[]
        self.kick()
        return turn
