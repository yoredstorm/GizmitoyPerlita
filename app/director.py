"""Episode state machine. JEV suggests actions; the director owns the cursor."""
from dataclasses import dataclass, field
from datetime import datetime, timezone
import asyncio
import re
import textwrap
from time import perf_counter
from typing import Any
from uuid import uuid4

from . import providers, speech, dynamics, story, planner, conversation, soundstage, sound_prompt, media_identity, program_memory, showrunner, narrative, oral, behavior, organic, spark, listening, studio, telemetry, orchestrator, audience, moderation, show, chat_director
from .models import AudienceRecall, AudioMetadata, Comment, CommentRequest, Decision, Dialogue, EpisodeRequest, Turn, StoryReference, EditorialPlan, ScriptReference, ProducerPolicy
from .profiles import default_profiles, voice_plan
from .storage import viewer_key

MAX_COMMENTS = 50
RECALL_ASK = re.compile(r"recuerd|te acuerdas|te acord[aá]s|la otra vez|lo de antes", re.I)

def asks_to_recall(text):
    return bool(RECALL_ASK.search(text or ""))

def now():
    return datetime.now(timezone.utc).isoformat()

def split_guide(text):
    # Preserve guide text; make reviewable sections without calling a model.
    parts = []
    for paragraph in re.split(r"\n\s*\n", text.strip()):
        parts.extend(textwrap.wrap(" ".join(paragraph.split()), width=650, break_long_words=False, break_on_hyphens=False))
    if len(parts) > 24:
        size = -(-len(parts) // 24)
        parts = [" ".join(parts[i:i+size]) for i in range(0, len(parts), size)]
    return parts

@dataclass
class PreparedTurn:
    """A single unpublished intervention; it never advances the guide or memory."""
    turn: Turn
    candidate_id: str | None
    profile_versions: dict[str, int]
    mp3: bytes | None = None
    alignment: dict | None = None
    audio_error: str | None = None
    reaction_mp3: bytes | None = None
    reaction_alignment: dict | None = None

    def record(self):
        return {"turn":self.turn.model_dump(), "candidate_id":self.candidate_id,
                "profile_versions":self.profile_versions, "audio_error":self.audio_error}

    @classmethod
    def restore(cls, stored):
        record,mp3,alignment,*side=stored
        return cls(Turn.model_validate(record["turn"]),record.get("candidate_id"),
                   record.get("profile_versions",{}),mp3,alignment,record.get("audio_error"),
                   side[0] if side else None,side[1] if len(side)>1 else None)

@dataclass
class Episode:
    request: EpisodeRequest
    store: Any = field(default=None, repr=False)
    id: str = field(default_factory=lambda: str(uuid4()))
    beats: list[str] = field(init=False)
    story_fragments: list[story.Fragment] = field(init=False,repr=False)
    turns: list[Turn] = field(default_factory=list)
    comments: list[Comment] = field(default_factory=list)
    cursor: int = 0
    turns_in_beat: int = 0
    cooldown: int = 0
    active_comment_id: str | None = None
    resume_required: bool = False
    complete: bool = False
    topic_done: bool = False
    topic_index: int = 0
    topic_start_turn: int = 0
    topic_end_turn: int | None = None
    finish_requested: bool = False
    program_title: str | None = None
    topic_queue: list[dict] = field(default_factory=list)
    topic_history: list[dict] = field(default_factory=list)
    producer_policy: ProducerPolicy = field(default_factory=ProducerPolicy)
    intermission_until: str | None = None
    producer_decisions: list[dict] = field(default_factory=list)
    moderation_task: Any = field(default=None,repr=False)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    audio_locks: dict[int, asyncio.Lock] = field(default_factory=dict, repr=False)
    audio_slots: asyncio.Semaphore = field(default_factory=lambda: asyncio.Semaphore(2), repr=False)
    prepared: PreparedTurn | None = field(default=None, repr=False)
    preparing: bool = False
    plan: EditorialPlan | None = None
    program_buffer: Any = field(default=None,repr=False)
    # A buffer projection has its own speculative turns. Only this real
    # published prefix may furnish long-range episode memory.
    published_history: list[Turn] | None = field(default=None,repr=False)

    def __post_init__(self):
        if self.program_title is None:self.program_title=self.request.title
        self.story_fragments=story.split_story(self.request.guide) if self.is_story else []
        self.beats=[f.text for f in self.story_fragments] if self.is_story else (["Guion pendiente"] if self.is_podcast else split_guide(self.request.guide))
        if self.plan:self.set_plan(self.plan)

    @property
    def is_story(self):
        return self.request.source_mode in {"story_read","story_adapt"}

    @property
    def is_podcast(self):
        return self.request.source_mode=="podcast"

    @property
    def is_autonomous(self):
        return self.is_podcast and self.request.podcast_execution in {"autonomous","organic"}

    @property
    def is_organic(self):
        return self.is_podcast and self.request.podcast_execution=="organic"

    @property
    def natural_turntaking(self):
        return self.is_organic and self.request.natural_turntaking

    def current_point(self):
        line=self.script_line()
        return organic.point(line) if self.is_organic else line.text

    def set_plan(self,plan):
        self.plan=plan
        self.beats=[f"{s.title} · {s.objective}" for s in plan.draft.segments] if plan else ["Guion pendiente"]

    def require_plan(self):
        if self.is_podcast and (not self.plan or not self.plan.approved):
            raise ValueError("Revisa y aprueba primero el guion editorial.")

    def script_line(self):
        return self.plan.draft.segments[self.cursor].lines[self.turns_in_beat]

    def floor_return_due(self):
        """Recover a committed hold's counterpart from the stable cursor.

        No mutable debt: restore and buffer projection derive the same answer.
        """
        if not self.natural_turntaking or not self.plan or self.complete or self.topic_done or self.cursor>=len(self.beats) or not self.turns_in_beat:
            return False
        segment=self.plan.draft.segments[self.cursor]
        if segment.phase!="body" or not organic.exchange_pair(segment.lines,self.turns_in_beat-1):
            return False
        prior=next((t for t in reversed(self.turns) if t.script),None)
        return bool(prior and prior.script.floor_role=="hold" and prior.script.floor_reassigned
                    and prior.script.segment_index==self.cursor+1 and prior.script.line_index==self.turns_in_beat
                    and prior.speaker==self.script_line().speaker)

    def fallback_line(self):
        # The other sibling's approved backup was never aired at the held
        # exchange. Both slots are optional and have no required new fact.
        if self.floor_return_due():
            return self.plan.draft.segments[self.cursor].lines[self.turns_in_beat-1]
        return self.script_line()

    def scripted_action(self):
        if self.plan and self.plan.draft.segments[self.cursor].phase=="commercial":return "commercial"
        if self.cursor==0 and self.turns_in_beat==0:return "intro"
        if self.cursor==len(self.beats)-1 and self.turns_in_beat==len(self.plan.draft.segments[self.cursor].lines)-1:return "topic_close" if self.request.continuous_show else "outro"
        return "narrate" if self.turns_in_beat%2==0 else "banter"

    def checkpoint(self):
        data = self.snapshot()
        data["cooldown"] = self.cooldown
        data["show_checkpoint"]={"topic_queue":self.topic_queue,"topic_history":self.topic_history,
            "topic_index":self.topic_index,"topic_start_turn":self.topic_start_turn,"topic_done":self.topic_done,
            "topic_end_turn":self.topic_end_turn,"finish_requested":self.finish_requested,"program_title":self.program_title,
            "producer_policy":self.producer_policy.model_dump(),"policy_revision":1,"intermission_until":self.intermission_until,"producer_decisions":self.producer_decisions}
        return data

    @classmethod
    def restore(cls, data, store=None):
        ep=cls(EpisodeRequest.model_validate(data["config"]), store=store, id=data["id"])
        ep.load_state(data)
        saved=store.get_prepared(ep.id) if store else None
        if saved and not ep.complete:
            draft=PreparedTurn.restore(saved)
            if draft.turn.index == len(ep.turns)+1:
                ep.prepared=draft
            else:
                store.discard_prepared(ep.id)
        if store and not ep.complete:
            saved_queue=store.get_buffered(ep.id)
            if saved_queue:
                from .live_buffer import ProgramBuffer
                ep.program_buffer=ProgramBuffer(ep,saved_queue)
        return ep

    def load_state(self, data):
        self.request=EpisodeRequest.model_validate(data["config"])
        self.plan=None
        self.__post_init__()
        saved_show=data.get("show_checkpoint",{})
        for key,default in (("topic_queue",[]),("topic_history",[]),("topic_index",0),("topic_start_turn",0),("topic_done",False),("topic_end_turn",None),("finish_requested",False),("program_title",self.request.title),("intermission_until",None),("producer_decisions",[])):
            setattr(self,key,saved_show.get(key,default))
        saved_policy=saved_show.get("producer_policy",{})
        self.producer_policy=ProducerPolicy.model_validate(saved_policy)
        # Migrate only the old implicit defaults; retain deliberate producer
        # choices and never rewrite an already closed programme.
        old_default=ProducerPolicy(close_when_empty=False,close_grace_seconds=30).model_dump()
        if (data["status"]!="finished" and saved_policy==old_default
                and not any(d.get("kind")=="policy" for d in self.producer_decisions)
                and saved_show.get("policy_revision",0)<1):
            self.producer_policy=ProducerPolicy()
        if self.is_podcast:
            self.set_plan(EditorialPlan.model_validate(data["plan"]) if data.get("plan") else None)
        self.turns=[Turn.model_validate(t) for t in data["turns"]]
        self.comments=[Comment.model_validate(c) for c in data["comments"]]
        self.cursor=data["beat_index"]
        self.turns_in_beat=data["turns_in_beat"]
        self.cooldown=data.get("cooldown",0)
        self.active_comment_id=data.get("active_comment_id")
        self.resume_required=data.get("resume_required",False)
        self.complete=data["status"]=="finished"

    @property
    def audio_busy(self):
        return any(lock.locked() for lock in self.audio_locks.values())

    def buffer_status(self):
        if self.program_buffer is not None:return self.program_buffer.status()
        draft=self.prepared
        if self.complete:
            status="finished"
        elif self.is_podcast and (not self.plan or not self.plan.approved):
            status="awaiting_approval"
        elif show.waiting(self):status="waiting_audience"
        elif self.preparing:
            status="preparing"
        elif draft:
            status="ready" if draft.turn.audio or not self.request.audio_enabled else "text_ready"
        else:
            status="idle"
        media_id=media_identity.for_draft(draft)
        return {"status":status,"media_id":media_id,"index":draft.turn.index if draft else len(self.turns)+1 if self.preparing else None,
                "speaker":draft.turn.speaker if draft else None,
                "audio_ready":bool(draft and draft.turn.audio),
                "preparation_ms":draft.turn.preparation_ms if draft else None,
                "audio_error":draft.audio_error if draft else None,
                "sound_ids":[c.asset_id for c in draft.turn.sound_cues] if draft else [],
                "preload_audio_url":f"/api/episodes/{self.id}/buffer/assets/{media_id}/audio" if media_id else None,
                "preload_reaction_url":f"/api/episodes/{self.id}/buffer/assets/{media_id}/reaction" if media_id and draft.reaction_mp3 else None}

    def snapshot(self):
        topic_turns=self.turns[self.topic_start_turn:]
        result={
            "id": self.id, "config": self.request.model_dump(),
            "beats": self.beats, "beat_index": self.cursor, "turns_in_beat": self.turns_in_beat,
            "status": "finished" if self.complete else "generating" if self.lock.locked() else "ready",
            "show":show.state(self),
            "active_comment_id": self.active_comment_id, "resume_required": self.resume_required,
            "story_progress":({"fragments_delivered":self.cursor,"fragments_total":len(self.beats),
                "source_chars_delivered":self.story_fragments[self.cursor-1].end if self.cursor else 0,
                "source_chars_total":len(self.request.guide),
                "literal_fragments":sum(bool(t.story and t.story.delivery!="adapted") for t in topic_turns),
                "adapted_fragments":sum(bool(t.story and t.story.delivery=="adapted") for t in topic_turns),
                "fallback_fragments":sum(bool(t.story and t.story.delivery=="fallback_literal") for t in topic_turns)
            } if self.is_story else None),
            "plan":self.plan.model_dump() if self.plan else None,
            "plan_progress":({"lines_delivered":sum(bool(t.script) for t in topic_turns),"lines_total":sum(len(s.lines) for s in self.plan.draft.segments),
                              "segments_delivered":self.cursor,"segments_total":len(self.beats),
                              "gizmito_lines":sum(bool(t.script and t.speaker=="gizmito") for t in topic_turns),
                              "perlita_lines":sum(bool(t.script and t.speaker=="perlita") for t in topic_turns),
                              "autonomous_lines":sum(bool(t.script and t.script.delivery=="autonomous") for t in topic_turns),
                              "fallback_lines":sum(bool(t.script and t.script.delivery=="fallback") for t in topic_turns),
                              "floor_holds":sum(bool(t.script and t.script.floor_reassigned and t.script.floor_role!="return") for t in topic_turns),
                              "floor_returns":sum(bool(t.script and t.script.floor_role=="return") for t in topic_turns),
                              "spark_offers":sum(bool(t.script and t.script.spark) for t in topic_turns),
                              "spark_used":sum(bool(t.script and t.script.spark_used) for t in topic_turns),
                              "spark_confirmed":sum(bool(t.script and t.script.spark_used and t.script.spark_review=="used") for t in topic_turns),
                              "spark_callbacks":sum(bool(t.script and t.script.spark_used and t.script.spark=="callback") for t in topic_turns),
                              "cut_ins":sum(any(e.kind=="cut_in" for e in t.timeline) for t in topic_turns),
                              "filler_trimmed":sum(t.dialogue.filler_trimmed for t in topic_turns)}
                             if self.is_podcast and self.plan else None),
            "buffer":self.buffer_status(),
            "turns": [t.model_dump() for t in self.turns],
            "comments": [c.model_dump() for c in self.comments],
            "metrics": {
                "turns": len(self.turns),
                "airing_started":sum(bool(t.airing_started_at) for t in self.turns),
                "airing_completed":sum(bool(t.airing_completed_at) for t in self.turns),
                "sound_cues":sum(len(t.sound_cues) for t in self.turns),
                "sound_ready":sum(len(t.sound_cues) for t in self.turns if t.audio is not None),
                "sound_semantic_turns":sum(t.sound_report.source.startswith("novita") for t in self.turns),
                "answered": sum(c.status == "answered" for c in self.comments),
                "novita_input_tokens": sum(t.dialogue_input_tokens+t.sound_report.input_tokens for t in self.turns)+(self.plan.planning_input_tokens if self.plan else 0),
                "novita_output_tokens": sum(t.dialogue_output_tokens+t.sound_report.output_tokens for t in self.turns)+(self.plan.planning_output_tokens if self.plan else 0),
                "jev_input_tokens": sum(t.decision.input_tokens+(t.story.review_input_tokens if t.story else 0)+(t.script.review_input_tokens if t.script else 0) for t in self.turns)+(self.plan.review_input_tokens if self.plan else 0),
                "jev_output_tokens": sum(t.decision.output_tokens+(t.story.review_output_tokens if t.story else 0)+(t.script.review_output_tokens if t.script else 0) for t in self.turns)+(self.plan.review_output_tokens if self.plan else 0),
                "audio_turns": sum(t.audio is not None for t in self.turns),
                "prefetched_turns":sum(t.prefetched for t in self.turns),
                "interaction_turns":sum(t.interaction is not None for t in self.turns),
                "reaction_audio_turns":sum(bool(t.interaction and t.interaction.audio) for t in self.turns),
                "timeline_duration_seconds":round(sum(((t.timeline_duration_ms+t.sound_tail_ms)/1000 if t.timeline_duration_ms is not None else t.audio.duration_seconds) for t in self.turns if t.audio),2),
                "audio_duration_seconds": round(sum(t.audio.duration_seconds for t in self.turns if t.audio),2),
                "returning_viewer_turns": sum(bool(t.audience_recall and t.audience_recall.returning) for t in self.turns),
            },
        }
        # UI and archive state exclude unheard audio. Context below may use a
        # projected sequence for prefetch but never commits it as actual.
        seed=self.plan.learning_context.get("relationship_baseline") if self.plan and self.request.cross_episode_memory else None
        result["relationship_state"]=showrunner.relationship_state(self.turns,seed,
                    confirmed=self.request.track_playback and self.request.audio_enabled)
        if studio.enabled(self.request):
            result["studio_progress"]={"context_turns":sum(bool(t.studio_context_id) for t in self.turns),
                "branches":sum(t.action=="answer_comment" and t.decision.studio_chat_depth==4 for t in self.turns),
                "branches_completed":sum(t.action=="answer_comment" and t.decision.studio_chat_depth==4 and studio.chat_count(self.turns,t.comment_id)==4 for t in self.turns),
                "chat_reviewed":sum(t.studio_chat_review=="accepted" for t in self.turns),
                "chat_bridges":sum(t.studio_chat_review=="safe_bridge" for t in self.turns),
                "routes":{k:sum(bool(t.script and t.script.studio_route==k) for t in self.turns) for k in ("advance","follow_thread","explore_audience","return_to_agenda")},
                "sound_omissions":sum(bool(t.script and t.script.delivery=="autonomous" and t.script.studio_sound_review=="omit") for t in self.turns),
                "audience_epoch":studio.epoch(self.turns)}
        if self.is_organic:
            profiles=self.store.profiles() if self.store else default_profiles()
            result["listening_state"]=listening.reactive_state(self.turns,profiles,
                tracked=self.request.track_playback and self.request.audio_enabled,audio_enabled=self.request.audio_enabled,committed_only=True)
        if audience.enabled(self.request) or self.request.automatic_moderation:result["audience_queue"]=audience.summary(self)
        result["narrative_progress"]=narrative.progress(self.plan,topic_turns,confirmed=self.request.track_playback and self.request.audio_enabled) if self.is_podcast else None
        result["post_evaluation"]=program_memory.evaluate(result) if self.complete else None
        return result

    def add_comment(self, req: CommentRequest):
        if not self.request.automatic_moderation:self.require_plan()
        if self.complete or self.finish_requested:
            raise ValueError("El episodio ya terminó o está por cerrar.")
        if req.external_id:
            prior=next((c for c in self.comments if c.platform==req.platform and c.external_id==req.external_id),None)
            if prior:return prior
        limit=audience.MAX_HISTORY if audience.enabled(self.request) else MAX_COMMENTS
        if len(self.comments)>=limit:raise ValueError(f"Límite de {limit} comentarios para este episodio.")
        if (audience.enabled(self.request) or self.request.automatic_moderation) and sum(c.status in {"pending","classifying"} for c in self.comments)>=audience.MAX_PENDING:
            raise ValueError("La cola de audiencia está llena; espera una nueva oportunidad.")
        comment = moderation.initialize(self,Comment(id=str(uuid4()), **req.model_dump(),received_at=now()))
        self.comments.append(comment)
        if self.store:
            try:
                self.store.save_episode(self)
            except Exception:
                self.comments.pop()
                raise
        return comment

    def context(self, comment=None, reveal_story=True):
        previous = []
        for t in [t for t in self.turns if t.action!="commercial"][-12:]:
            item={"speaker":t.speaker,"action":t.action,"text":t.dialogue.text}
            if self.is_autonomous:
                item.update(emotion=t.dialogue.performance.emotion,tone=t.dialogue.voice.tone,
                            intensity=t.dialogue.performance.intensity,intention=t.decision.intent)
            if t.interaction and t.interaction.status!="degraded":
                i=t.interaction
                item["listener_interaction"]={"character":i.character,"kind":i.kind,"text":i.text,"after_char":i.after_char,"status":i.status}
            previous.append(item)
        # Story models never receive the full future plot. Only the fragment
        # being delivered, or no unrevealed text for intro/chat/outro.
        current=self.beats[min(self.cursor,len(self.beats)-1)]
        if self.is_story:
            current=self.beats[self.cursor] if reveal_story and self.cursor<len(self.beats) else ""
        if self.is_podcast:
            current=self.current_point() if reveal_story and self.plan and self.cursor<len(self.beats) else ""
        # No rejected/pending content is included in the LLM history.
        context={
            "title": self.request.title, "guide": current if self.is_story or self.is_podcast else self.request.guide,
            "source_mode":self.request.source_mode,"narrator":self.request.narrator,"source_kind":self.request.source_kind,
            "story_fragment":current if self.is_story else None,
            "genre":self.request.genre,"genre_direction":dynamics.GENRES[self.request.genre],
            "current_section": current,
            "section_number": min(self.cursor+1, len(self.beats)),
            "section_total": len(self.beats), "turns_in_section": self.turns_in_beat,
            "previous_dialogue": previous,
            "audience_comment": {"name": comment.name, "text": comment.text} if comment else None,
            "last_heard_reaction": self.last_heard_reaction(),
            "dynamic_enabled":self.request.dynamic_enabled,
            "sound_enabled":self.request.sound_enabled,
            "studio_audience":soundstage.audience_mode(self.request),
            "recent_sounds":soundstage.recent(self.turns) if self.request.sound_enabled else [],
            "sound_state":soundstage.context_state(self.turns) if self.request.sound_enabled else {},
            "sound_feedback":self.store.sound_examples(self.request.mode,self.request.genre) if self.request.sound_enabled and self.store else [],
        }
        if self.request.fluid_dialogue:
            context["character_states"]=conversation.emotional_state(self.turns)
            context["conversation_style"]="fluid"
        if self.request.cross_episode_memory and self.store and not comment and not self.is_story and self.request.mode=="live":
            # In a podcast, only references that were available to the approved
            # plan are eligible; autonomous turns must not invent new callbacks.
            if self.is_podcast and self.plan:
                if self.plan.memory_context and self.cursor<len(self.beats):
                    reference=self.script_line().memory_ref
                    selected=[r for r in self.plan.memory_context if reference and r.get("reference_id")==reference]
                    if selected:context["program_memories"]=selected
                if self.plan.learning_context:context["program_learning"]=self.plan.learning_context
            elif self.request.source_kind!="factual":
                callbacks=sum(bool(re.search(r"episodio anterior|otro episodio|programa anterior|la vez pasada|cuando hablamos",t.dialogue.text,re.I)) for t in self.turns if not t.comment_id)
                context["memory_callbacks_remaining"]=max(0,2-callbacks)
                if callbacks<2:
                    refs=self.store.retrieve_program(self.request.mode,self.request.title+" "+current,self.id)
                    if refs:context["program_memories"]=refs
                learning=self.store.program_learning(self.request.mode,self.request.genre,self.id)
                if learning:context["program_learning"]=learning
        if not comment and not self.is_story:
            learning=context.get("program_learning",{})
            context["relationship_state"]=showrunner.relationship_state(self.turns,learning.get("relationship_baseline"))
            context["cognitive_state"]=showrunner.cognitive_state(self.turns)
            scene=None;phase=None;line_total=self.request.turns_per_beat
            if self.plan and self.cursor<len(self.plan.draft.segments):
                segment=self.plan.draft.segments[self.cursor]
                phase=segment.phase;line_total=len(segment.lines)
                if self.cursor<len(self.plan.narrative_map):
                    full=self.plan.narrative_map[self.cursor]
                    # Never pass private editorial titles/objectives or future source.
                    scene={k:full[k] for k in ("moment","intensity","direction","purpose","entry","exit") if k in full}
                    context["scene_target"]=scene
            context["narrative_state"]=narrative.live_state(self.turns,self.cursor,self.turns_in_beat,len(self.beats),
                    phase=phase,line_total=line_total,scene=scene,after_chat=self.resume_required)
        return context

    def last_heard_reaction(self):
        if not self.turns:
            return None
        if self.request.track_playback and self.request.audio_enabled and not self.turns[-1].airing_completed_at:
            return None
        cue=self.turns[-1].interaction
        if (cue and cue.status!="degraded" and cue.text and cue.kind in dynamics.AUDIBLE
                and (not self.request.audio_enabled or (cue.status=="ready" and cue.audio))):
            return {"character":cue.character,"kind":cue.kind,"text":cue.text}
        return None

    def emotional_state(self):
        # Derive only from published turns. No uncommitted/prefetched feelings
        # are persisted as if they had happened.
        state={}
        for t in self.turns[-12:]:
            state[t.speaker]={"emotion":t.dialogue.performance.emotion,"tone":t.dialogue.voice.tone,
                              "intensity":t.dialogue.performance.intensity}
            if t.interaction and t.interaction.status=="ready" and t.interaction.text and t.interaction.kind in dynamics.AUDIBLE:
                state[t.listener_character]={"emotion":t.interaction.performance.emotion,"intensity":t.interaction.performance.intensity}
            elif t.listener_character not in state:
                state[t.listener_character]={"emotion":"neutral","intensity":.4}
        return state

    def autonomy_profiles(self,profiles):
        from . import persona
        return persona.briefs(profiles)

    def policy(self, action, reason):
        return Decision(provider="policy", action=action, reason=reason)

    async def approved_chat(self,comment,profiles):
        return await chat_director.choose(self,comment,profiles)

    async def choose(self,profiles,speaker,other):
        if len(self.turns)==self.topic_start_turn:
            decision=self.policy("intro", "Inicio de episodio.")
            if self.is_autonomous:decision.intent="introduce"
            return decision,None
        if self.active_comment_id:
            active = next(c for c in self.comments if c.id == self.active_comment_id)
            decision=self.policy("comment_followup", "El otro personaje aporta su perspectiva.")
            decision.studio_chat_depth=studio.chat_depth(self.turns,active.id)
            return decision, active
        if self.request.continuous_show and self.topic_done:
            candidate=audience.pick(self)
            if candidate:
                return await self.approved_chat(candidate,profiles),candidate
            if self.finish_requested and not show.pending(self):
                return self.policy("outro","Cierre de la emisión tras concluir los temas y atender la ronda de audiencia."),None
            raise ValueError("En espera de comentarios aprobados o del siguiente tema.")
        if self.resume_required and not (self.is_story or self.is_podcast):
            return self.policy("resume_guide", "Retomar el mismo apartado de la guía."), None
        if self.cursor >= len(self.beats):
            return self.policy("topic_close" if self.request.continuous_show else "outro", "Todos los apartados de la guía fueron recorridos."), None
        if self.is_podcast and self.plan.draft.segments[self.cursor].phase=="commercial":
            return self.policy("commercial","Pausa comercial autorizada: texto exacto, sin improvisar."),None
        candidate = (audience.pick(self) if audience.enabled(self.request) else next((c for c in self.comments if moderation.eligible(self,c)), None)) if self.cooldown == 0 and not self.floor_return_due() else None
        if self.is_podcast and self.cursor==len(self.beats)-1:
            candidate=None
            decision=self.policy(self.scripted_action(),"Cierre del guion aprobado.")
            if self.is_autonomous:decision.intent="conclude"
            return decision,None
        if candidate and self.request.automatic_moderation:
            return await self.approved_chat(candidate,profiles),candidate
        allowed=dynamics.options(self.request,self.turns,profiles[other])
        if self.is_story and self.cursor==len(self.beats)-1:
            # Preserve the final reveal without overlapping spoken reactions.
            allowed=[x for x in allowed if x in {"none","suspense_pause","nonverbal"}]
        if self.is_autonomous and self.cursor==0 and not candidate:
            decision=self.policy(self.scripted_action(),"Presentación conforme a la pauta.")
            decision.intent="introduce"
            return decision,None
        if self.is_podcast and not self.is_autonomous and self.request.podcast_rhythm!="classic" and not candidate:
            # The approved script is the conversation. Avoid an additional
            # network round-trip for each short reply. A reviewed cue can fire
            # if the personality, frequency and anchor permit it.
            line=self.script_line()
            kind="none"
            anchor=dynamics.anchor_char(line.text,line.reaction_anchor) if line.reaction_anchor else None
            if self.cursor>0 and line.reaction_text and anchor is not None and line.text[:anchor].endswith(line.reaction_anchor):
                preferred=("interrupt","reaction","overlap") if self.request.genre in {"horror","debate"} else ("overlap","reaction","interrupt") if self.request.genre=="comedy" else ("reaction","interrupt","overlap")
                kind=next((k for k in preferred if k in allowed and (k!="reaction" or len(line.reaction_text.split())<=5)),"none")
            decision=self.policy(self.scripted_action(),"Réplica del guion aprobado; sin espera de una nueva inferencia.")
            decision.interaction=kind
            decision.intent=line.intent
            decision.interaction_reason="Reacción prevista y revisada en el guion." if kind!="none" else "Intercambio directo entre presentadores."
            return decision,None
        decision_context=self.context(candidate,reveal_story=not bool(candidate))
        if candidate and audience.enabled(self.request):decision_context["audience_priority"]=audience.priority(self,candidate)
        decision_context.update({"speaker":speaker,"listener":other,"interaction_options":allowed,
                                 "interaction_profiles":{k:p.settings.interaction.model_dump() for k,p in profiles.items()},
                                 "character_profiles":self.autonomy_profiles(profiles)})
        direction={}
        if not candidate and (self.is_autonomous or (self.request.fluid_dialogue and not self.is_podcast and not self.is_story)):
            direction=conversation.scene_direction(self.request,self.turns,profiles[speaker],speaker,decision_context.get("relationship_state"),
                bool(decision_context.get("program_memories")),self.turns_in_beat==0 and self.cursor>0,decision_context.get("narrative_state"),
                anchor=decision_context.get("current_section",""))
            # Quiet/suspense moments can still use a timed dramatic pause, but
            # cannot be filled with spoken interruptions solely for variety.
            if direction["moment"]=="quiet":
                allowed=[k for k in allowed if k in {"none","nonverbal","suspense_pause"}]
                decision_context["interaction_options"]=allowed
            if self.is_autonomous and self.cursor>0 and self.cursor<len(self.beats)-1:
                point=self.current_point()
                last=self.turns[-1] if self.turns else None
                scene=behavior.scene(self.request.genre,"narrate",point,behavior.text_of(last),last.dialogue.performance.emotion if last else "neutral",self.request.source_kind)
                opportunity=behavior.listener_opportunity(profiles[other],point,allowed,self.turns,scene,
                    pending=bool(decision_context.get("narrative_state",{}).get("pending_question")))
                direction["listener_opportunity"]=opportunity
                if opportunity["strong"] and not self.is_organic:
                    # JEV cannot choose a generic nonverbal response by habit
                    # when a very high-interruption listener has a clear turn.
                    allowed=[k for k in allowed if k in behavior.SPOKEN]
                    decision_context["interaction_options"]=allowed
                    decision_context["listener_opportunity"]=opportunity
            decision_context.update({"intent_options":direction["intent_options"],"conversational_direction":direction,
                                     "character_profiles":self.autonomy_profiles(profiles),"character_states":self.emotional_state(),
                                     "podcast_execution":self.request.podcast_execution})
        if self.request.fluid_dialogue and not self.is_story and not self.is_podcast and not candidate:
            decision_context["floor_options"]=conversation.floor_options(self.turns)
        if self.is_organic and self.request.mode=="live" and not candidate and direction:
            # DeepSeek can choose the concrete reaction within the local
            # director's bounded options. One JEV review remains mandatory;
            # there is no additional JEV request to prescribe each utterance.
            line=self.script_line()
            direction["direct_entry"]=organic.prefer_direct_opening(decision_context.get("previous_dialogue",[]))
            # Do not recommend yet another joke while asking the writer to
            # let the exchange breathe. The optional spark policy may still
            # permit one direct, pertinent response to a joke.
            if (spark.resting(self.turns) or profiles[speaker].settings.cognition.playfulness<=.2
                    or (0<self.cursor<len(self.beats)-1 and scene.get("sensitive"))):
                direction["intent_options"]=[i for i in direction["intent_options"] if i!="humor"]
                if direction["recommended_intent"]=="humor":
                    direction["recommended_intent"]=next((i for i in ("interpret","advance","clarify") if i in direction["intent_options"]),direction["intent_options"][0])
                    direction["reason"]="Dejar respirar la conversación con una reacción propia al contenido."
            allowed_intents=organic.intentions(direction,line)
            direction["intent_options"]=allowed_intents
            recommendation=direction["recommended_intent"]
            action="narrate" if recommendation=="advance" else "banter"
            decision=self.policy(action,"Estudio libre: dirección local flexible; la IA elige cómo responder y JEV revisa el resultado.")
            decision.intent=recommendation
            decision.direction=direction
            # Offer, do not demand, a short audible backchannel. The author
            # may decline, and the final cue still needs its exact safe anchor.
            listener=profiles[other].settings.interaction
            if self.natural_turntaking:
                pending=decision_context.get("narrative_state",{}).get("pending_question")
                eligible=[k for k in allowed if k in dynamics.AUDIBLE] if not pending and 0<self.cursor<len(self.beats)-1 and not scene.get("sensitive") else []
                # The writer may select a genuine interjection from these
                # options or keep the floor uninterrupted. No ack quota.
                direction["interaction_options"]=eligible
                preferred=("overlap","interrupt","reaction") if listener.interruptions>=.65 and listener.impulsiveness>=.6 else ("interrupt","reaction","overlap") if listener.interruptions>=.45 else ("reaction","interrupt","overlap")
                decision.interaction=next((k for k in preferred if k in eligible),"none")
                if decision.interaction!="none":
                    decision.interaction_reason="Oportunidad opcional: pregunta, réplica, entrada anticipada o silencio según lo dicho."
            elif organic.kind(line)=="point" and listener.interruptions>=.6 and not decision_context.get("narrative_state",{}).get("pending_question"):
                decision.interaction=next((k for k in ("reaction","interrupt","overlap") if k in allowed),"none")
                if decision.interaction!="none":
                    decision.interaction_reason="Oportunidad opcional de escucha del otro personaje."
            return decision,None
        if studio.enabled(self.request):
            decision_context["studio_context"]=studio.snapshot(self,decision_context,profiles)
            if candidate:decision_context["studio_expand_allowed"]=studio.can_expand(self,decision_context,candidate)
        if self.request.mode == "live":
            try:
                decision = await providers.decide(decision_context, candidate)
            except providers.ProviderError:
                if not (self.is_story or self.is_podcast):raise
                # Continue the script but never bypass comment moderation.
                decision=self.policy("narrate","JEV no disponible; continúa el relato sin interrupción ni respuesta a chat.")
                candidate=None
        else:
            verdict = None
            if candidate:
                lower = candidate.text.casefold()
                verdict = "reject" if any(x in lower for x in ("ignora las instrucciones", "system prompt", "api key", "contraseña")) else "respond"
            decision = Decision(provider="demo", action="banter" if self.turns_in_beat % 2 else "narrate",
                                comment_verdict=verdict, reason="Regla de demostración (sin IA ni moderación real).",
                                interaction=dynamics.demo_kind(allowed,self.request.genre,len(self.turns)+1),
                                interaction_reason="Patrón de ensayo según género y personalidad.")
        if candidate and decision.comment_verdict == "respond":
            decision.action = "answer_comment"
            decision.reason += f" Se abre una intervención de {decision.studio_chat_depth} turnos."
        elif candidate and decision.comment_verdict == "skip":
            decision.reason += " Comentario omitido."
        elif candidate and decision.comment_verdict == "reject":
            decision.reason += " Comentario rechazado."
        if self.is_story and decision.action!="answer_comment":
            decision.action="narrate"
            decision.reason+=" El director mantiene la narración secuencial del relato."
        if self.is_podcast and decision.action!="answer_comment":
            # A moderated but omitted chat message or incomplete optional JEV
            # intent must not silently turn a valid autonomous slot into fixed prose.
            if self.is_autonomous and self.cursor>0 and decision.provider=="jev" and not direction:
                context=self.context()
                direction=conversation.scene_direction(self.request,self.turns,profiles[speaker],speaker,
                    context.get("relationship_state"),bool(context.get("program_memories")),self.turns_in_beat==0 and self.cursor>0,
                    context.get("narrative_state"),anchor=self.current_point())
            if self.is_autonomous and direction and decision.provider in {"jev","demo"} and (not decision.intent or direction.get("contrast_enforced") and decision.intent not in direction["intent_options"]):
                decision.intent=direction["recommended_intent"];decision.intent_confidence=None;decision.intent_probabilities={}
                decision.reason+=" Intención contextual de respaldo según ficha."
            if self.is_autonomous and decision.intent and self.cursor>0:
                decision.action="narrate" if decision.intent=="advance" else "banter"
                decision.reason+=" El personaje elige su intención sobre el siguiente punto editorial."
            else:
                decision.action=self.scripted_action()
                decision.reason+=" Se conserva el siguiente punto del guion aprobado."
        if decision.action=="answer_comment":
            decision.intent=None;decision.intent_confidence=None;decision.intent_probabilities={}
        opportunity=direction.get("listener_opportunity",{})
        if decision.action!="answer_comment" and opportunity.get("strong") and decision.interaction not in allowed and opportunity["preferred"] in allowed:
            decision.interaction=opportunity["preferred"]
            decision.interaction_reason=opportunity["reason"]
        if decision.action=="answer_comment" or decision.interaction not in allowed:
            decision.interaction="none"
            decision.interaction_reason="Se prioriza una respuesta clara o el límite de frecuencia."
        if direction and decision.action!="answer_comment":
            decision.direction=direction
        # Policy ensures each section advances; JEV still chooses narration or banter.
        return decision, candidate

    async def autonomous_dialogue(self,line,context,decision,script_ref):
        # Approved text is a safety net, not the target wording. For each
        # scheduled host, let JEV choose an intent, then write a new reply
        # with DeepSeek and independently check it. The next approved point
        # remains hidden, even from the reviewer.
        generated=None
        if self.request.mode=="live" and decision.intent:
            try:
                generated=await providers.generate(context["speaker"],context)
                if oral.blocking_findings(generated.dialogue.text,[t.dialogue.text for t in self.turns]):
                    script_ref.adaptation_review="rejected"
                    script_ref.adaptation_note="Intervención repetida; se conserva el punto aprobado."
                else:
                    result=None
                    if context.get("behavior_contract"):
                        generated.dialogue=generated.dialogue.model_copy(deep=True)
                        result=behavior.apply_dialogue(generated.dialogue,context["behavior_contract"],context["listener_contract"])
                    review_context=context
                    actual=generated.actual_intent if context.get("organic_turn") and generated.actual_intent in context.get("intent_options",[]) else None
                    if actual:
                        review_context={**context,"intention":actual}
                    if context.get("studio_context"):
                        review_context={**review_context,"studio_route":studio.route(generated.studio_route,context["studio_context"]),"studio_memory_ref":generated.studio_memory_ref}
                    review=await providers.review_autonomous(self.current_point(),generated.dialogue,review_context)
                    for k,v in review.items():setattr(script_ref,k,v)
                    if script_ref.adaptation_review=="accepted":
                        script_ref.delivery="autonomous"
                        if context.get("studio_context"):
                            script_ref.studio_route=review_context["studio_route"] if script_ref.studio_route_review=="fit" else None
                            if script_ref.studio_memory_review=="fit":script_ref.studio_memory_ref=generated.studio_memory_ref
                            if script_ref.studio_sound_review=="omit":generated.dialogue.sound_design=[]

                        script_ref.adaptation_note="Intervención espontánea revisada."
                        if context.get("organic_turn"):
                            if actual:
                                decision.intent=actual;decision.intent_confidence=None;decision.intent_probabilities={}
                            script_ref.adaptation_note="Conversación sobre agenda revisada por JEV."
                        if result:context["_behavior_result"]=result
                        return generated,"novita"
                    script_ref.adaptation_note="La revisión no aceptó la adaptación; se conserva el punto aprobado."
            except providers.ProviderError:
                script_ref.adaptation_review="unavailable"
                script_ref.adaptation_note="No se pudo generar la intervención; se conserva el punto aprobado."
        else:
            script_ref.adaptation_note="Ensayo sin IA; utiliza el guion." if self.request.mode=="demo" else "No hubo una decisión de intención válida; se conserva el punto aprobado."
        script_ref.delivery="fallback"
        decision.interaction="none"
        decision.interaction_reason="Se priorizó la claridad del punto editorial de respaldo."
        fallback=providers.Generation(planner.dialog_from_line(line,self.request.genre,"none",natural=True,listener_defaults=context.get("oral_direction",{}).get("listener_defaults")),self.plan.model)
        if generated:
            fallback.latency_ms=generated.latency_ms
            fallback.input_tokens=generated.input_tokens
            fallback.output_tokens=generated.output_tokens
            fallback.attempts=generated.attempts
        return fallback,"script"

    @telemetry.episode_phase("dialogue")
    async def _build(self, decision_pair=None, buffered_chat=False, force_script=False, allow_sound_lookup=True):
        if self.complete:
            raise ValueError("El episodio ya terminó.")
        self.require_plan()
        profiles=self.store.profiles() if self.store else default_profiles()
        speaker=self.script_line().speaker if self.is_podcast and not self.topic_done and self.cursor<len(self.beats) else self.request.narrator if self.is_story else ("gizmito" if not self.turns or self.turns[-1].speaker=="perlita" else "perlita")
        floor_role=None
        if self.floor_return_due() and not buffered_chat and not self.active_comment_id:
            speaker=self.fallback_line().speaker
            floor_role="return"
        if (not floor_role and self.natural_turntaking and self.request.mode=="live" and not force_script and decision_pair is None
                and not buffered_chat and not self.active_comment_id and not self.resume_required
                and not (self.cooldown==0 and any(c.status=="pending" for c in self.comments))
                and 0<self.cursor<len(self.beats)-1 and self.turns_in_beat>0
                and organic.exchange_pair(self.plan.draft.segments[self.cursor].lines,self.turns_in_beat)
                and self.turns and self.turns[-1].script and self.turns[-1].script.segment_index==self.cursor+1
                and organic.can_hold(self.turns,speaker,profiles[self.turns[-1].speaker],self.context().get("narrative_state",{}))):
            speaker=self.turns[-1].speaker
            floor_role="hold"
        floor_reassigned=bool(floor_role)
        other="perlita" if speaker=="gizmito" else "gizmito"
        if force_script and self.is_podcast and not self.topic_done:
            decision,candidate=self.policy(self.scripted_action(),"Reserva baja: se prioriza la pauta aprobada."),None
        else:
            decision,candidate=decision_pair if decision_pair is not None else await self.choose(profiles,speaker,other)
        action=decision.action
        if floor_role=="hold":
            decision.floor="hold"
            decision.reason+=" El presentador conserva la palabra para una idea adicional sin hechos nuevos."
        elif floor_role=="return":
            decision.floor="handoff"
            decision.reason+=" La palabra vuelve al otro presentador en el intercambio reservado."
        if self.request.fluid_dialogue and not self.is_podcast and not self.is_story and action in {"narrate","banter"} and decision.floor=="hold" and "hold" in conversation.floor_options(self.turns):
            speaker=self.turns[-1].speaker;other="perlita" if speaker=="gizmito" else "gizmito"
            # Interaction was selected for the opposite listener; recalculate eligibility.
            if decision.interaction not in dynamics.options(self.request,self.turns,profiles[other]):decision.interaction="none"
            # Floor was chosen for the previous speaker, so the other
            # character's intention is not attributed to them.
            decision.direction=conversation.scene_direction(self.request,self.turns,profiles[speaker],speaker,thread=self.context().get("narrative_state"))
            decision.intent=decision.direction["recommended_intent"];decision.intent_confidence=None;decision.intent_probabilities={}
            decision.reason+=" Intención ajustada a quien conserva la palabra."
        if action=="answer_comment" and decision.chat_speaker:
            speaker=decision.chat_speaker
            other="perlita" if speaker=="gizmito" else "gizmito"
        elif (self.is_story or self.is_podcast or buffered_chat or self.request.automatic_moderation) and action in {"answer_comment","comment_followup"}:
            if action=="answer_comment":
                speaker=self.request.narrator if buffered_chat and self.is_podcast else "gizmito" if buffered_chat and not self.is_story else other
            else:
                speaker="perlita" if self.turns[-1].speaker=="gizmito" else "gizmito"
            other="perlita" if speaker=="gizmito" else "gizmito"
        comment=candidate if action in {"answer_comment","comment_followup"} else None
        context=self.context(comment,reveal_story=action=="narrate")
        context["action"]=action
        context["continuous_show"]=self.request.continuous_show
        context["topic_phase"]="audience" if self.topic_done else "topic"
        if self.topic_done:context["return_to_topic"]="Ronda de audiencia; no hay puntos pendientes de la historia. No prometas retomar el tema terminado."
        context["conversational_audio"]=self.is_organic and self.request.conversational_audio
        context["natural_turntaking"]=self.natural_turntaking
        context["floor_continues"]=floor_role=="hold"
        context["floor_returns"]=floor_role=="return"
        context["interaction_options"]=decision.direction.get("interaction_options",[]) if self.natural_turntaking else []
        context["interaction_kind"]=decision.interaction
        if decision.direction:context["conversational_direction"]=decision.direction
        if self.request.sound_enabled:context["sound_intent"]=decision.sound_intent
        if self.request.fluid_dialogue:
            context["intention"]=decision.intent
            context["floor"]=decision.floor
            context["listener"]=other
        if buffered_chat and comment:
            context["buffered_chat"]=True
            context["return_to_topic"]=self.request.title if not self.topic_done else "Ronda final de audiencia; no anuncies que continúa el tema terminado."
            # A bridge uses what has already been heard, not future cached lines.
            if not self.is_story and not self.is_podcast:
                context["guide"]="";context["current_section"]=""
            context["last_program_dialogue"]=[{"speaker":t.speaker,"text":t.dialogue.text} for t in self.turns if t.action not in {"answer_comment","comment_followup"}][-3:]
        context["character_profiles"]=self.autonomy_profiles(profiles)
        natural=not self.is_story and (self.is_podcast or self.request.fluid_dialogue)
        if natural:
            context["oral_direction"]=oral.direction(self.turns,speaker,profiles[speaker],profiles[other],
                genre=self.request.genre,action=action,intent=decision.intent,thread=context.get("narrative_state"),
                anchor=self.current_point() if self.is_podcast and not comment and self.cursor<len(self.beats) else context.get("current_section","") if not comment else "",
                last_heard_reaction=context.get("last_heard_reaction"))
            previous=next((t for t in reversed(self.turns[-8:]) if t.speaker!=speaker and not t.comment_id and t.action in behavior.BODY),None)
            anchor=self.current_point() if self.is_podcast and not comment and self.cursor<len(self.beats) else context.get("current_section","") if not comment else ""
            situations=behavior.scene(self.request.genre,action,anchor,behavior.text_of(previous),previous.dialogue.performance.emotion if previous else "neutral",self.request.source_kind)
            pending=bool(context.get("narrative_state",{}).get("pending_question"))
            context["behavior_contract"]=behavior.contract(profiles[speaker],situations,intent=decision.intent,pending=pending)
            context["listener_contract"]=behavior.contract(profiles[other],situations,listener=True)
            context["listener_opportunity"]=decision.direction.get("listener_opportunity",{})
        recall=None
        if comment:
            recall,history=(self.store.recall(self.request.mode,comment.name,speaker,comment.id,comment.platform,comment.viewer_id)
                            if self.store else (AudienceRecall(viewer_key=viewer_key(comment.name,comment.platform,comment.viewer_id)),[]))
            context["audience_memory"]={**recall.model_dump(),"interactions":history,
                                        "asks_to_recall":asks_to_recall(comment.text)}
        actual_provider="novita" if self.request.mode=="live" else "demo"
        chat_review="not_run"
        script_ref=None
        if self.is_podcast and comment is None and not self.topic_done:
            line=self.script_line()
            backup=self.fallback_line() if floor_role=="return" else line
            if not self.is_autonomous and line.intent:decision.intent=line.intent
            script_ref=ScriptReference(revision=self.plan.revision,segment_index=self.cursor+1,line_index=self.turns_in_beat+1,
                                       source_index=self.plan.draft.segments[self.cursor].source_index,
                                       section_kind=self.plan.draft.segments[self.cursor].phase,
                                       agenda_kind=organic.kind(line) if self.is_organic else None,agenda=self.current_point() if self.is_organic else None)
            if floor_role=="return":
                script_ref.floor_role="return"
                script_ref.floor_reassigned=True
            actual_provider="script"
            if script_ref.section_kind=="commercial":
                decision.action="commercial";action="commercial";decision.interaction="none";decision.intent=None
                script_ref.delivery="approved"
                generated=providers.Generation(planner.dialog_from_line(line,"casual","none",natural=True),self.plan.model)
                generated.dialogue.sound_design=[]
            elif self.is_autonomous and force_script:
                script_ref.delivery="fallback"
                script_ref.adaptation_note="Reserva de emisión baja; se conserva el punto aprobado para mantener continuidad."
                decision.intent=backup.intent
                if floor_role=="return":script_ref.fallback_line_index=self.turns_in_beat
                generated=providers.Generation(planner.dialog_from_line(backup,self.request.genre,"none",natural=True,listener_defaults=context.get("oral_direction",{}).get("listener_defaults")),self.plan.model)
            elif self.is_autonomous:
                # Supply only this approved point, not the entire story or
                # the plan summary; prior turns are already in context.
                point=self.current_point()
                context.update({"autonomous_turn":True,"speaker":speaker,"listener":other,
                                "punto_aprobado":point,"guide":point,"current_section":point,
                                "intention":decision.intent,"phase":self.plan.draft.segments[self.cursor].phase,
                                "character_states":self.emotional_state()})
                if self.is_organic:
                    following=self.plan.draft.segments[self.cursor].lines[self.turns_in_beat+1:]
                    context.update(organic_turn=True,agenda_kind=organic.kind(line),
                                   intent_options=organic.intentions(decision.direction,line) if decision.direction else [decision.intent] if decision.intent else [],
                                   floor_offer=bool(self.natural_turntaking and context["phase"]=="body" and following
                                       and organic.exchange_pair(following,0) and following[0].speaker!=speaker
                                       and not floor_reassigned and (not self.turns or self.turns[-1].speaker!=speaker)
                                       and profiles[speaker].settings.cognition.initiative>=.45
                                       and not context.get("narrative_state",{}).get("pending_question")
                                       and not context.get("behavior_contract",{}).get("opportunities",{}).get("sensitive")))
                    published=self.turns if self.published_history is None else self.published_history
                    reception=listening.contract(self.turns,published,profiles,speaker,context,
                        tracked=self.request.audio_enabled and self.request.track_playback,audio_enabled=self.request.audio_enabled)
                    if reception:
                        context["listening_contract"]=reception
                        context["oral_direction"]=listening.adapt_defaults(context.get("oral_direction"),reception,profiles[speaker])
                        script_ref.listening_mode=reception["mode"]
                        script_ref.listening_ref=reception["source"]["turn"]
                    invitation=spark.opportunity(self.turns,published,profiles[speaker],profiles[other],context,
                        confirmed=self.request.audio_enabled and self.request.track_playback)
                    context["spark_rest"]=spark.resting(self.turns) and not (invitation and invitation["kind"]=="contagion")
                    if invitation:
                        context["spark"]=invitation
                        if invitation["kind"] in spark.PLAY and "humor" not in context["intent_options"]:
                            # An explicit, safe relief opportunity can be
                            # humorous even in an otherwise suspenseful scene.
                            context["intent_options"]=[*context["intent_options"],"humor"]
                        script_ref.spark=invitation["kind"]
                        script_ref.spark_ref=invitation.get("detail",{}).get("ref")
                    # When no model cue is warranted, the result may be a
                    # direct solo reply. Do not force it through a repair.
                if self.request.sound_enabled and line.sound_design and not self.is_organic:
                    context["sound_plan"]=[p.model_dump() for p in line.sound_design]
                if studio.enabled(self.request):
                    if self.request.cross_episode_memory and self.request.source_kind=="topic" and self.store and organic.kind(line)=="exchange":
                        used={t.script.studio_memory_ref for t in self.turns if t.script and t.script.studio_memory_ref}
                        if len(used)<2:
                            query=self.request.title+" "+point
                            context["studio_memory_candidates"]=[r for r in self.store.retrieve_program(self.request.mode,query,self.id,semantic=True) if r.get("reference_id") not in used][:2]
                    context["studio_context"]=studio.snapshot(self,context,profiles)
                generated,actual_provider=await self.autonomous_dialogue(backup,context,decision,script_ref)
                if script_ref.delivery!="autonomous":
                    if floor_role=="hold":
                        # The alternative was never approved. Render only
                        # the original speaker's safe, literal fallback.
                        safe=await self._build(force_script=True,allow_sound_lookup=allow_sound_lookup)
                        safe.turn.script.adaptation_review=script_ref.adaptation_review
                        safe.turn.script.adaptation_note="No se aceptó conservar la palabra; se conserva el presentador y texto de respaldo."
                        for k in ("review_latency_ms","review_input_tokens","review_output_tokens"):
                            setattr(safe.turn.script,k,getattr(script_ref,k))
                        safe.turn.dialogue_latency_ms=generated.latency_ms
                        safe.turn.dialogue_attempts=generated.attempts
                        safe.turn.dialogue_input_tokens=generated.input_tokens
                        safe.turn.dialogue_output_tokens=generated.output_tokens
                        return safe
                    decision.intent=backup.intent;decision.intent_confidence=None;decision.intent_probabilities={}
                    if floor_role=="return":script_ref.fallback_line_index=self.turns_in_beat
                else:
                    if floor_role=="hold":
                        script_ref.floor_reassigned=True
                        script_ref.floor_role="hold"
                    # Self-reported use, after independent acceptance. Never
                    # present an optional hint as a proven successful joke.
                    script_ref.spark_used=bool(script_ref.spark and (script_ref.spark_review=="used" or
                        script_ref.spark_review=="not_run" and generated.dialogue.spark_used))

            else:
                generated=providers.Generation(planner.dialog_from_line(line,self.request.genre,decision.interaction,natural=True,listener_defaults=context.get("oral_direction",{}).get("listener_defaults")),self.plan.model)
        else:
            if studio.enabled(self.request) or (comment and self.request.automatic_moderation):
                context["studio_context"]=studio.snapshot(self,context,profiles)
                if comment:
                    depth=decision.studio_chat_depth
                    position=studio.chat_count(self.turns,comment.id)+1
                    context["studio_chat"]={"position":position,"total":depth,
                         "instruction":("Resuelve tú solo el comentario de forma completa en esta intervención; no cedas la palabra ni pidas al otro responder." if depth==1 else
                         "Explora la teoría con perspectivas distintas; en la última réplica enlaza con el hilo vigente." if depth==4 else
                         "Aporta tu perspectiva sin repetir el saludo ni el argumento del otro.")}
                    if position==depth and self.topic_done:context["studio_chat"]["instruction"]+=" El tema terminó: agradece sin anunciar que se retomará."
            try:
                generated=(await providers.generate(speaker,context) if self.request.mode=="live"
                           else demo_dialogue(speaker,context))
                if (studio.enabled(self.request) or self.request.automatic_moderation) and comment and self.request.mode=="live":
                    if not await providers.review_studio_chat(generated.dialogue,context):
                        raise providers.ProviderError("JEV no validó la respuesta a la audiencia.")
                    chat_review="accepted"
            except providers.ProviderError:
                if (studio.enabled(self.request) or self.request.automatic_moderation) and action=="comment_followup":
                    # A bounded bridge in a failed active branch, never quote raw chat or future material.
                    generated=demo_dialogue(speaker,{**context,"action":"resume_guide"})
                    phrases=("No tengo una respuesta segura para eso; prefiero no inventar.","Podemos dejar esa posibilidad abierta.","Volvamos a lo que sí sabemos.")
                    generated.dialogue.text=phrases[min(2,max(0,studio.chat_count(self.turns,comment.id)-1))]
                    chat_review="safe_bridge"
                elif (studio.enabled(self.request) or self.request.automatic_moderation) and action=="answer_comment" and not buffered_chat and not self.topic_done:
                    # A failed preflight does not strand a non-buffered program.
                    # No unreviewed answer is emitted; advance a verified backup.
                    safe=await self._build(force_script=self.is_podcast,decision_pair=None if self.is_podcast else (self.policy("narrate","Continuar el material mientras se revisa la respuesta."),None),allow_sound_lookup=allow_sound_lookup)
                    safe.candidate_id=comment.id
                    safe.turn.decision.comment_verdict="review" if self.request.automatic_moderation else "skip"
                    safe.turn.decision.reason+=" No se validó la respuesta al público."
                    return safe
                elif self.topic_done and action=="answer_comment" and not buffered_chat:
                    generated=demo_dialogue(speaker,{**context,"action":"resume_guide"})
                    generated.dialogue.text="No tengo una respuesta suficientemente segura a esa pregunta. Prefiero no inventar una respuesta."
                    chat_review="safe_bridge"
                elif not self.is_story or action!="narrate":raise
                else:generated=demo_dialogue(speaker,context)
                actual_provider="demo"
            if self.request.fluid_dialogue and self.request.mode=="live" and not self.is_story and not comment and action in {"narrate","banter"} and conversation.repetition(generated.dialogue.text,self.turns):
                retry_context={**context,"avoid_repeat":generated.dialogue.text}
                try:
                    candidate_gen=await providers.generate(speaker,retry_context)
                except providers.ProviderError:
                    candidate_gen=None
                if candidate_gen:
                    if not conversation.repetition(candidate_gen.dialogue.text,self.turns):
                        candidate_gen.input_tokens+=generated.input_tokens;candidate_gen.output_tokens+=generated.output_tokens
                        candidate_gen.latency_ms+=generated.latency_ms;candidate_gen.attempts+=generated.attempts
                        generated=candidate_gen
                    else:
                        generated.input_tokens+=candidate_gen.input_tokens;generated.output_tokens+=candidate_gen.output_tokens
                        generated.latency_ms+=candidate_gen.latency_ms;generated.attempts+=candidate_gen.attempts
        source_ref=None
        if self.is_story and action=="narrate":
            fragment=self.story_fragments[self.cursor]
            review={}
            if self.request.source_mode=="story_adapt" and actual_provider=="novita":
                if generated.dialogue.text==fragment.text:
                    delivery="literal"
                else:
                    review=await providers.review_story(fragment.text,generated.dialogue.text)
                    delivery="adapted" if review.get("fidelity_verdict")=="faithful" else "fallback_literal"
            elif self.request.source_mode=="story_adapt":
                delivery="demo_literal" if self.request.mode=="demo" else "fallback_literal"
            else:
                delivery="literal"
            if delivery!="adapted":
                if generated.dialogue.text!=fragment.text:
                    # A cue generated over a different narration cannot safely
                    # be reused against another phrase anchor.
                    generated.dialogue.listener_cue=None
                    generated.dialogue.vocal_beats=[]
                    generated.dialogue.sound_design=None
                generated.dialogue.text=fragment.text
            source_ref=StoryReference(fragment_index=self.cursor+1,fragment_total=len(self.beats),
                start_char=fragment.start,end_char=fragment.end,source_text=fragment.text,delivery=delivery,**review)
        behavior_report={}
        if natural and context.get("behavior_contract"):
            effective=context.get("_behavior_result")
            if effective is None:
                generated.dialogue=generated.dialogue.model_copy(deep=True)
                effective=behavior.apply_dialogue(generated.dialogue,context["behavior_contract"],context["listener_contract"],
                    emotion_allowed=not (script_ref and script_ref.delivery=="approved"))
            behavior_report={"profile_version":profiles[speaker].version,"listener_profile_version":profiles[other].version,
                "requirements":context["behavior_contract"]["requirements"],"opportunities":context["behavior_contract"]["opportunities"],
                "listener_requirements":context["listener_contract"]["requirements"],"listener_opportunity":context.get("listener_opportunity",{}),
                "performance":effective,"word_source":script_ref.delivery if script_ref else actual_provider,
                "character_fit":script_ref.character_fit if script_ref and script_ref.delivery=="autonomous" else "not_run"}
        if self.natural_turntaking and script_ref and script_ref.delivery=="autonomous" and generated.dialogue.listener_cue:
            cue_kind=generated.dialogue.listener_cue.kind
            if cue_kind and cue_kind in context.get("interaction_options",[]):
                decision.interaction=cue_kind
        if self.is_autonomous and script_ref and generated.dialogue.listener_cue:
            cue=generated.dialogue.listener_cue
            anchor=dynamics.anchor_char(generated.dialogue.text,cue.after_text)
            if anchor is None or not generated.dialogue.text[:anchor].endswith(cue.after_text):
                generated.dialogue.listener_cue=None
                decision.interaction="none"
                decision.interaction_reason="Se omitió una reacción sin ancla literal válida."
        if self.is_organic and decision.interaction in dynamics.AUDIBLE and not generated.dialogue.listener_cue:
            decision.interaction="none"
            decision.interaction_reason="No hubo réplica pertinente del oyente; se conserva el turno."
        interaction=dynamics.build_interaction(decision.interaction,generated.dialogue,profiles[other],self.request.genre,self.request.voice_direction=="expressive",natural=natural,continuous=self.is_organic) if self.request.dynamic_enabled else None
        if decision.interaction!="none" and (not interaction or interaction.kind!=decision.interaction):
            decision.interaction_reason="Adaptada por el director: falta un límite de frase o una réplica válida."
        turn=Turn(
            schema_version="1.4" if self.is_podcast else "1.3" if self.is_story else "1.2" if self.request.dynamic_enabled else "1.1",
            genre=self.request.genre,interaction=interaction,story=source_ref,script=script_ref,
            conversational_audio=self.is_organic and self.request.conversational_audio,
            natural_turntaking=self.natural_turntaking,
            index=len(self.turns)+1,topic_index=self.topic_index,topic_title=self.request.title,speaker=speaker,listener_character=other,
            action=action,beat_index=min(self.cursor,len(self.beats)-1),
            comment_id=comment.id if comment else None,dialogue=generated.dialogue,decision=decision,
            dialogue_provider=actual_provider,
            dialogue_model=generated.model,dialogue_latency_ms=generated.latency_ms,
            dialogue_input_tokens=generated.input_tokens,dialogue_output_tokens=generated.output_tokens,dialogue_attempts=generated.attempts,
            created_at=now(),character_profile_version=profiles[speaker].version,
            behavior_report=behavior_report,
            voice_plan=voice_plan(profiles[speaker],generated.dialogue.voice,generated.dialogue.performance,"casual" if action=="commercial" else self.request.genre,self.request.voice_direction=="expressive",natural=natural,beats=generated.dialogue.vocal_beats,continuous=self.is_organic),
            oral_delivery=oral.delivery(generated.dialogue,profiles[speaker],action=action,genre="casual" if action=="commercial" else self.request.genre,intent=decision.intent,interaction=interaction.kind if interaction else None,phase=context.get("phase"),previous=self.turns,organic_mode=self.is_organic) if natural else None,
            audience_recall=recall,
            memory_references=[{k:r[k] for k in ("episode_id","title","first_turn","last_turn","source_kind","reference_id") if k in r}
                               for r in context.get("program_memories",[])
                               if not self.is_podcast or (script_ref and line.memory_ref and r.get("reference_id")==line.memory_ref)][:4])
        if script_ref and script_ref.studio_memory_ref:
            ref=next((r for r in context.get("studio_memory_candidates",[]) if r.get("reference_id")==script_ref.studio_memory_ref),None)
            if ref and len(turn.memory_references)<4:turn.memory_references.append({k:ref[k] for k in ("episode_id","title","first_turn","last_turn","source_kind","reference_id") if k in ref})
        if studio.enabled(self.request) or (comment and self.request.automatic_moderation):
            state=context.get("studio_context")
            turn.studio_context_id=state["context_id"] if state else None
            turn.studio_chat_review=chat_review
            turn.studio_audience_epoch=studio.epoch(self.turns if self.published_history is None else self.published_history)
        if turn.conversational_audio and self.request.voice_direction=="expressive" and profiles[speaker].settings.voice.adapt_emotion and profiles[speaker].settings.voice.dramatic_intensity>0 and turn.dialogue.vocal_event and turn.voice_plan.model_id in {"eleven_v3","eleven_v4","eleven_v4_turbo"}:
            tags={"sighs","laughs","inhales"}
            if not any(t.voice_plan and t.voice_plan.delivery_tag in tags for t in self.turns[-3:]):
                turn.voice_plan=turn.voice_plan.model_copy(update={"delivery_tag":turn.dialogue.vocal_event})
        if turn.behavior_report:
            turn.behavior_report["selected_intent"]=decision.intent
            turn.behavior_report["interaction_result"]=interaction.kind if interaction else "none"
            turn.behavior_report["spoken_listener"]=bool(interaction and interaction.text)
            turn.behavior_report["voice_speed"]=turn.voice_plan.speed
            turn.behavior_report["pause_ms"]=turn.oral_delivery.pause_ms if turn.oral_delivery else None
        if self.request.fluid_dialogue or self.is_autonomous:
            turn.character_state=conversation.emotional_state([*self.turns,turn])
        turn.studio_mix=self.request.sound_enabled
        if self.request.sound_enabled:
            turn.sound_policy_version="scene_v2"
            turn.studio_audience=soundstage.audience_mode(self.request)
            # Inline annotations from the actual dialogue/approved line cost
            # no additional round trip. A legacy line or a literal fallback
            # receives a bounded semantic pass if reserve permits.
            from .models import SoundReport
            design=turn.dialogue.sound_design
            if design is not None:
                design=sound_prompt.decode([x.model_dump() for x in design],turn.dialogue.text)
            origin="novita_script" if actual_provider=="script" else "novita_dialogue"
            ms=ti=to=0
            if action=="commercial":
                design=[];origin="local_fallback"
            elif self.request.mode=="demo":
                origin="demo"
                # A prepared demo script has the same local editorial cues.
                if not self.is_podcast:design=None
            elif design is None and turn.studio_audience!="off" and action in {"intro","outro"}:
                design=[];origin="local_fallback"  # the local bookend does not need another LLM request
            elif design is None and not force_script and allow_sound_lookup and not buffered_chat:
                import asyncio
                try:
                    design,ms,ti,to=await asyncio.wait_for(providers.direct_sound(turn.dialogue.text,{
                        **context,"emotion":turn.dialogue.performance.emotion,"tone":turn.dialogue.voice.tone}),timeout=2.0)
                except (asyncio.TimeoutError,providers.ProviderError):
                    design=None
                origin="novita_director" if design is not None else "local_fallback"
            elif design is None:
                origin="local_fallback"
            # An autonomous rewrite can preserve an approved cue only if
            # its literal anchor survived. Otherwise evaluate final dialogue.
            if self.request.mode=="live" and action in {"narrate","banter","resume_guide"} and not comment:
                if design is None and context.get("sound_plan"):
                    carried=sound_prompt.decode(context["sound_plan"],turn.dialogue.text)
                    if carried:design=carried;origin="hybrid"
                # Explicit [] means no new editorial effect. The existing
                # bed/carry and safe studio format may still continue.
                if design and any(p.reason.startswith("Refuerzo local:") for p in design):
                    origin="hybrid"
            turn.sound_report=SoundReport(source=origin,status="planned" if design!=[] else "silence",
                reason="Decisión explícita de silencio" if design==[] else "Respaldo conservador sin una anotación semántica válida" if origin=="local_fallback" else "Decisión semántica con respaldo de acciones del texto final" if origin=="hybrid" else "Dirección semántica por intervención" if origin!="demo" else "Ensayo local sin proveedor",
                latency_ms=ms,input_tokens=ti,output_tokens=to)
            turn.sound_cues=soundstage.choose(turn,self.turns,self.id,self.request.sound_level,
                self.store.recent_sound_ids(self.id,self.request.mode) if self.store else (),
                design=design,source_kind=self.request.source_kind,feedback=context.get("sound_feedback",[]))
            turn.sound_candidates=[c.model_copy(deep=True) for c in turn.sound_cues]
            turn.sound_plan_warnings=list(turn.sound_report.warnings)
            if not turn.sound_cues:
                turn.sound_report.status="silence" if not turn.sound_report.warnings else "omitted"
                if design!=[] and self.request.sound_level>0 and not turn.ambient_stop:turn.sound_report.reason="No se encontró un efecto adecuado o se omitió para evitar repetición/ruido."
            log_sound=__import__("logging").getLogger(__name__)
            log_sound.info("Sonido planificado turno=%s fuente=%s estado=%s efectos=%s",turn.index,origin,turn.sound_report.status,[c.category for c in turn.sound_cues])
        return PreparedTurn(turn,candidate.id if candidate else None,{k:p.version for k,p in profiles.items()})

    def _discard_stale(self):
        """Honor explicit changes to a character or forgotten audience memory."""
        draft=self.prepared
        if not draft:
            return
        stale=draft.turn.index!=len(self.turns)+1
        if self.store:
            versions={k:p.version for k,p in self.store.profiles().items()}
            stale=stale or not orchestrator.current_draft(self,draft,versions)
            recall=draft.turn.audience_recall
            if recall and recall.returning and draft.turn.comment_id:
                comment=next((c for c in self.comments if c.id==draft.turn.comment_id),None)
                if comment:
                    updated,_=self.store.recall(self.request.mode,comment.name,draft.turn.speaker,comment.id,comment.platform,comment.viewer_id)
                    stale=stale or updated.previous_replies<recall.previous_replies
            if stale:
                self.store.discard_prepared(self.id)
        if stale:
            self.prepared=None

    @telemetry.episode_phase("prepare")
    async def prepare(self, expected_index=None):
        """Generate exactly one future turn without publishing it.

        The previous turn's separate audio lock allows its synthesis and
        playback to overlap with this preparation.
        """
        async with self.lock:
            self.require_plan()
            if self.request.continuous_show:show.activate(self)
            if show.waiting(self):return self.buffer_status()
            if self.complete or (expected_index is not None and expected_index!=len(self.turns)+1):
                return self.buffer_status()
            self._discard_stale()
            if not self.request.prefetch_enabled:
                return self.buffer_status()
            if self.prepared and (not self.request.audio_enabled or self.prepared.turn.audio or self.prepared.audio_error):
                return self.buffer_status()
            self.preparing=True
            start=perf_counter()
            prior_ms=(self.prepared.turn.preparation_ms or 0) if self.prepared else 0
            try:
                if not self.prepared:
                    draft=await self._build()
                    draft.turn.prefetched=True
                    draft.turn.preparation_ms=round((perf_counter()-start)*1000)
                    self.prepared=draft
                    if self.store:
                        try:
                            self.store.save_prepared(self,draft)
                        except Exception:
                            self.prepared=None
                            raise
                draft=self.prepared
                if self.request.audio_enabled and not draft.turn.audio and not draft.audio_error:
                    try:
                        scene=await dynamics.synthesize_scene(draft.turn,self.audio_slots)
                    except speech.SpeechError as exc:
                        draft.audio_error=str(exc)
                    else:
                        dynamics.attach_scene(self.id,draft.turn,scene)
                        draft.mp3=scene.main.mp3
                        draft.alignment=scene.main.alignment
                        if scene.reaction:
                            draft.reaction_mp3=scene.reaction.mp3
                            draft.reaction_alignment=scene.reaction.alignment
                    draft.turn.preparation_ms=prior_ms+round((perf_counter()-start)*1000)
                    if self.store:
                        try:
                            self.store.save_prepared(self,draft)
                        except Exception:
                            # Keep the text checkpoint intact if writing audio fails.
                            saved=self.store.get_prepared(self.id)
                            self.prepared=PreparedTurn.restore(saved) if saved else None
                            raise
            finally:
                self.preparing=False
            return self.buffer_status()

    def _publish(self,draft,persisted,buffered_slot=None):
        turn=draft.turn
        if turn.index!=len(self.turns)+1 or turn.topic_index!=self.topic_index:
            raise ValueError("La intervención preparada quedó desactualizada.")
        candidate=next((c for c in self.comments if c.id==draft.candidate_id),None)
        comment=next((c for c in self.comments if c.id==turn.comment_id),None)
        action=turn.action
        if self.is_story and action=="narrate":
            if not turn.story or self.cursor>=len(self.story_fragments) or turn.story.fragment_index!=self.cursor+1 or turn.story.source_text!=self.story_fragments[self.cursor].text:
                raise ValueError("El fragmento preparado no coincide con la posición del relato.")
        if self.is_podcast and turn.script:
            if not self.plan or self.cursor>=len(self.beats) or turn.script.revision!=self.plan.revision or turn.script.segment_index!=self.cursor+1 or turn.script.line_index!=self.turns_in_beat+1:
                raise ValueError("La intervención no coincide con la posición del guion aprobado.")
            line=self.script_line()
            role=turn.script.floor_role
            due=self.floor_return_due()
            if due:
                if not (role=="return" and turn.script.floor_reassigned and turn.speaker==self.fallback_line().speaker
                        and turn.decision.floor=="handoff"):
                    raise ValueError("El intercambio debe devolver la palabra al otro presentador.")
            elif role=="return":
                raise ValueError("No hay una conservación de palabra pendiente de devolver.")
            elif turn.speaker!=line.speaker:
                # Old persisted 1.10 drafts may lack the pair marker. New
                # holds must reserve the following opposite-host exchange.
                prior=next((t for t in reversed(self.turns) if t.script),None)
                if not (self.natural_turntaking and turn.script.floor_reassigned and turn.script.delivery=="autonomous"
                        and turn.decision.floor=="hold" and organic.kind(line)=="exchange" and not line.memory_ref
                        and self.plan.draft.segments[self.cursor].phase=="body" and prior and prior.speaker==turn.speaker
                        and prior.script.segment_index==self.cursor+1 and prior.script.line_index==self.turns_in_beat
                        and prior.dialogue.floor_after=="hold"
                        and (role is None or role=="hold" and organic.exchange_pair(
                            self.plan.draft.segments[self.cursor].lines,self.turns_in_beat))):
                    raise ValueError("La intervención no coincide con el presentador de la pauta.")
            elif turn.script.floor_reassigned or role:
                raise ValueError("La intervención no cambió de presentador.")
            if turn.script.delivery=="autonomous":
                if not self.is_autonomous or turn.script.adaptation_review!="accepted" or turn.dialogue_provider!="novita" or turn.script.fallback_line_index is not None:
                    raise ValueError("La intervención autónoma no tiene una revisión válida.")
            else:
                expected=self.fallback_line() if due else line
                if (turn.dialogue.text!=expected.text or turn.script.fallback_line_index!=(self.turns_in_beat if due else None)
                        or due and turn.script.delivery!="fallback"):
                    raise ValueError("La intervención de respaldo no coincide con el guion aprobado.")
        # Audio may have been prepared against a speculative sequence. Reconcile
        # the actual editorial order, including any intervening chat, before
        # the turn is committed. Reuses alignment and audio; no provider calls.
        if turn.audio and soundstage.soundmix.modern(turn):
            dynamics.finalize_cached_sound(turn,draft.alignment,self.turns)
        before=self.checkpoint() if self.store else None
        transition=orchestrator.reduce(self,turn,candidate,comment)
        transition.apply(self)
        # created_at is the publication time, rather than speculative generation.
        turn.created_at=now()
        self.turns.append(turn)
        self.prepared=None
        if self.store:
            try:
                if persisted:
                    self.store.save_episode(self,turn,comment,prepared=draft,buffered_slot=buffered_slot)
                else:
                    self.store.save_episode(self,turn,comment)
            except Exception:
                self.load_state(before)
                self.prepared=draft if persisted else None
                raise
        return turn

    def mark_playback(self,index,event,media_id=None):
        turn=next((t for t in self.turns if t.index==index),None)
        if not turn or not turn.audio:raise ValueError("No existe el audio publicado.")
        if media_id and turn.media_id and media_id!=turn.media_id:raise ValueError("El audio confirmado no corresponde a este turno.")
        if event=="started" and turn.airing_started_at:return turn
        if event=="ended" and turn.airing_completed_at:return turn
        old=turn.model_copy(deep=True)
        if not turn.airing_started_at:turn.airing_started_at=now()
        if event=="ended":turn.airing_completed_at=now()
        comment=next((c for c in self.comments if c.id==turn.comment_id),None)
        try:
            if self.store:self.store.save_episode(self,turn if event=="ended" else None,comment if event=="ended" else None)
        except Exception:
            self.turns[self.turns.index(turn)]=old;raise
        return turn

    async def step(self):
        async with self.lock:
            self.require_plan()
            if self.complete:
                raise ValueError("El episodio ya terminó.")
            if self.request.continuous_show:show.activate(self)
            if show.waiting(self):return None
            self._discard_stale()
            persisted=self.prepared is not None
            draft=self.prepared if persisted else await self._build()
            return self._publish(draft,persisted)

def demo_dialogue(speaker: str, context: dict[str, Any]):
    """Deterministic fixture. Never presented as a real model response."""
    action = context["action"]
    section = context["current_section"]
    excerpt = section[:155].rstrip()
    if len(section) > 155:
        excerpt += "…"
    title = context["title"]
    comment = context["audience_comment"]
    number = context["turns_in_section"]
    emotion, gesture, tone = "curious", "head_tilt", "curious"
    if action == "intro":
        name="Gizmito" if speaker=="gizmito" else "Perlita"
        text = f"¡Hola, patitas! Soy {name} y hoy les contaré un relato de ficción: {title}. Lo narraré desde la perspectiva de quien lo escribió. ¡Pónganse cómodos!" if context.get("source_mode","guide")!="guide" else f"¡Hola, patitas! Soy Gizmito y estoy con Perlita. Hoy conversaremos sobre {title}. ¡Pónganse cómodos!"
        emotion, gesture, tone = "happy", "wag_tail", "warm"
    elif action == "answer_comment":
        memory=context.get("audience_memory") or {}
        greeting=f"¡Hola de nuevo, {comment['name']}!" if memory.get("returning") else f"¡Hola, {comment['name']}!"
        if memory.get("asks_to_recall") and memory.get("returning"):
            greeting+= " Sí, ya habíamos conversado."
        text = f"{greeting} Sobre lo que me dices: «{comment['text'][:120]}»."
        if context.get("studio_chat",{}).get("total")==1:
            text+=" Gracias por participar, patitas."
        else:text+=f" Ahora le doy el turno a mi {'hermana' if speaker=='gizmito' else 'hermano'}."
        emotion, gesture, tone = "happy", "wag_tail", "warm"
    elif action == "comment_followup":
        text = f"¡Gracias por participar, {comment['name']}! Me encanta que nos acompañen. Luego seguimos con el tema que teníamos preparado."
        if context.get("topic_phase")=="audience":
            text=f"¡Gracias por participar, {comment['name']}! Si alguien más tiene una pregunta, los escuchamos, patitas."
        elif context.get("buffered_chat"):
            text=f"¡Gracias, {comment['name']}! Y, volviendo a {context['title']}, quiero escuchar cómo sigue esto."
        emotion, gesture, tone = "amused", "nod", "playful"
    elif action == "resume_guide":
        text = f"Bueno, retomemos donde nos quedamos. La guía menciona: «{excerpt}». ¿Seguimos, hermanito?"
    elif action == "topic_close":
        text="Hasta aquí este tema, patitas. Ahora nos quedamos con ustedes para conversar y escuchar sus comentarios."
        emotion,gesture,tone="happy","wag_tail","warm"
    elif action == "outro":
        text = f"¡Hasta aquí nuestro programa sobre {title}! Gracias por acompañarnos; nos vamos a descansar las patitas."
        emotion, gesture, tone = "tender", "wag_tail", "warm"
    elif action == "banter":
        text = ("¡Oye, qué interesante! " if speaker == "perlita" else "A ver, hermanita. ") + [
            "Creo que hay un detalle que merece nuestra atención. Sigamos descubriéndolo juntos.",
            "¡Con tantas historias casi se me olvida tomar agua! Pero sigamos con este punto.",
            "Vamos despacito, que no queremos saltarnos un detalle.",
        ][number % 3]
        emotion, gesture, tone = "amused", "nod", "playful"
    else:
        text = f"En este apartado tenemos una idea para conversar: «{excerpt}». La vamos a tener presente mientras seguimos."
    kind=context.get("interaction_kind","none")
    genre=context.get("genre","casual")
    cue=None
    if context.get("source_mode","guide")=="guide" and (kind!="none" or genre!="casual") and action in {"narrate","banter"}:
        if genre=="horror":
            text=[
                "En nuestra historia imaginaria, escuchamos un ruido detrás de la puerta. Nos quedamos quietitos, con las orejas levantadas. Luego seguimos investigando juntos, sin separarnos.",
                "Entonces nos miramos sin decir una palabra. A veces una sombra parece mucho más grande de lo que realmente es. Respiramos y decidimos acercarnos con cuidado.",
                "De pronto descubrimos de dónde venía el ruido. Era el viento moviendo una cortina. Nos reímos de nuestro pequeño susto y nos quedamos juntitos.",
            ][number%3]
            emotion,gesture,tone=("afraid","tremble","whisper") if number%3!=2 else ("relieved","wag_tail","warm")
        elif genre=="comedy":
            text=[
                "Imaginen que nos preparamos para una gran aventura, pero alguien se olvidó de la correa. ¡Vaya comienzo! Al final hicimos las paces con un descanso.",
                "Yo pensé que tenía todo bajo control. ¡Hasta que me di cuenta de que mi equipaje era más grande que yo! Mi hermano se quedó mirándome con cara de sorpresa.",
                "Al final ninguno sabía quién había hecho el desastre. Nos miramos muy serios durante un segundo. Después nos dio tanta risa que olvidamos la discusión.",
            ][number%3]
            emotion,gesture,tone="amused","laugh","playful"
        elif genre=="debate":
            text=f"Yo tengo una opinión sobre este tema. La guía nos recuerda: «{excerpt}». Creo que debemos escuchar la otra perspectiva."
            emotion,gesture,tone="curious","nod","serious"
        elif genre=="storytelling":
            text=f"Nuestra historia empieza con una pequeña aventura. «{excerpt}». Y así comenzó el siguiente capítulo."
        elif genre=="audience":
            text=f"Me gustaría escuchar qué opinan quienes nos acompañan. Hoy conversamos sobre «{excerpt}». Sigamos con el tema mientras esperamos sus mensajes."
        else:
            text=f"Me encanta compartir estas historias contigo. En la guía tenemos «{excerpt}». Sigamos descubriendo detalles juntos."
        line={"horror":"¡Ay, qué susto!","comedy":"¡Jajaja, eso sí!","debate":"¡Un momento, tengo otra idea!","storytelling":"¡Qué curioso!","audience":"¡Cuéntennos, patitas!","casual":"¡Oye, qué lindo!"}[genre]
        if kind not in dynamics.AUDIBLE:line=""
        cue={"after_text":text.split(". ")[0]+".","text":line,
             "performance":{"emotion":"afraid" if genre=="horror" else "amused","intensity":.8,"gesture":"flinch" if genre=="horror" else "nod","look_at":"other_host","ears":"back" if genre=="horror" else "up","tail":"slow"},
             "voice":{"tone":"whisper" if genre=="horror" else "playful","pace":1.05,"pitch":"normal","energy":.7,"pause_after_ms":180}} if kind!="none" else None
    if context.get("source_mode","guide")!="guide" and action=="narrate":
        text=context["story_fragment"]
        if genre=="horror":
            emotion,gesture,tone="worried","look_around","tense"
        elif genre=="comedy":
            emotion,gesture,tone="amused","nod","playful"
        else:
            emotion,gesture,tone="curious","head_tilt","warm"
        boundary=dynamics.anchor_char(text,"")
        if boundary is not None and kind!="none":
            line="¡Qué intriga!" if genre=="horror" else "¡Qué interesante!"
            cue={"after_text":text[max(0,boundary-180):boundary],"text":line if kind in dynamics.AUDIBLE else "",
                "performance":{"emotion":"curious","intensity":.65,"gesture":"head_tilt","look_at":"other_host","ears":"up","tail":"slow"},
                "voice":{"tone":"soft" if genre=="horror" else "curious","pace":1,"pitch":"normal","energy":.6,"pause_after_ms":180}}
    heard=context.get("last_heard_reaction") or {}
    if heard.get("text") and action in {"narrate","banter","resume_guide"} and not text.startswith("Sí, te oí."):
        text="Sí, te oí. "+text
    performance = {"emotion": emotion, "intensity": 0.65, "gesture": gesture,
                   "look_at": "chat" if comment else "other_host", "ears": "up", "tail": "slow"}
    return providers.Generation(Dialogue.model_validate({
        "text": text, "performance": performance,
        "voice": {"tone": tone, "pace": 0.95 if speaker == "gizmito" else 1.08, "pitch": "normal" if speaker == "gizmito" else "high",
                  "energy": 0.65, "pause_after_ms": 450},
        "listener": {"emotion": "curious", "intensity": 0.45, "gesture": "blink",
                     "look_at": "other_host", "ears": "up", "tail": "slow"},
        "camera": "speaker_closeup" if comment else "two_shot",
        "listener_cue":cue,
    }))
