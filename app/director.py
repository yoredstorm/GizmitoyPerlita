"""Episode state machine. JEV suggests actions; the director owns the cursor."""
from dataclasses import dataclass, field
from datetime import datetime, timezone
import asyncio
import re
import textwrap
from time import perf_counter
from typing import Any
from uuid import uuid4

from . import providers, speech
from .models import AudienceRecall, AudioMetadata, Comment, CommentRequest, Decision, Dialogue, EpisodeRequest, Turn
from .profiles import default_profiles, voice_plan
from .storage import viewer_key

MAX_COMMENTS = 50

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

    def record(self):
        return {"turn":self.turn.model_dump(), "candidate_id":self.candidate_id,
                "profile_versions":self.profile_versions, "audio_error":self.audio_error}

    @classmethod
    def restore(cls, stored):
        record,mp3,alignment=stored
        return cls(Turn.model_validate(record["turn"]),record.get("candidate_id"),
                   record.get("profile_versions",{}),mp3,alignment,record.get("audio_error"))

@dataclass
class Episode:
    request: EpisodeRequest
    store: Any = field(default=None, repr=False)
    id: str = field(default_factory=lambda: str(uuid4()))
    beats: list[str] = field(init=False)
    turns: list[Turn] = field(default_factory=list)
    comments: list[Comment] = field(default_factory=list)
    cursor: int = 0
    turns_in_beat: int = 0
    cooldown: int = 0
    active_comment_id: str | None = None
    resume_required: bool = False
    complete: bool = False
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    audio_locks: dict[int, asyncio.Lock] = field(default_factory=dict, repr=False)
    audio_slots: asyncio.Semaphore = field(default_factory=lambda: asyncio.Semaphore(2), repr=False)
    prepared: PreparedTurn | None = field(default=None, repr=False)
    preparing: bool = False

    def __post_init__(self):
        self.beats = split_guide(self.request.guide)

    def checkpoint(self):
        data = self.snapshot()
        data["cooldown"] = self.cooldown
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
        return ep

    def load_state(self, data):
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
        draft=self.prepared
        if self.complete:
            status="finished"
        elif self.preparing:
            status="preparing"
        elif draft:
            status="ready" if draft.turn.audio or not self.request.audio_enabled else "text_ready"
        else:
            status="idle"
        return {"status":status,"index":draft.turn.index if draft else len(self.turns)+1 if self.preparing else None,
                "speaker":draft.turn.speaker if draft else None,
                "audio_ready":bool(draft and draft.turn.audio),
                "preparation_ms":draft.turn.preparation_ms if draft else None,
                "audio_error":draft.audio_error if draft else None}

    def snapshot(self):
        return {
            "id": self.id, "config": self.request.model_dump(),
            "beats": self.beats, "beat_index": self.cursor, "turns_in_beat": self.turns_in_beat,
            "status": "finished" if self.complete else "generating" if self.lock.locked() else "ready",
            "active_comment_id": self.active_comment_id, "resume_required": self.resume_required,
            "buffer":self.buffer_status(),
            "turns": [t.model_dump() for t in self.turns],
            "comments": [c.model_dump() for c in self.comments],
            "metrics": {
                "turns": len(self.turns),
                "answered": sum(c.status == "answered" for c in self.comments),
                "novita_input_tokens": sum(t.dialogue_input_tokens for t in self.turns),
                "novita_output_tokens": sum(t.dialogue_output_tokens for t in self.turns),
                "jev_input_tokens": sum(t.decision.input_tokens for t in self.turns),
                "jev_output_tokens": sum(t.decision.output_tokens for t in self.turns),
                "audio_turns": sum(t.audio is not None for t in self.turns),
                "prefetched_turns":sum(t.prefetched for t in self.turns),
                "audio_duration_seconds": round(sum(t.audio.duration_seconds for t in self.turns if t.audio),2),
                "returning_viewer_turns": sum(bool(t.audience_recall and t.audience_recall.returning) for t in self.turns),
            },
        }

    def add_comment(self, req: CommentRequest):
        if self.complete:
            raise ValueError("El episodio ya terminó.")
        if len(self.comments) >= MAX_COMMENTS:
            raise ValueError("Límite de 50 comentarios para este episodio.")
        comment = Comment(id=str(uuid4()), **req.model_dump())
        self.comments.append(comment)
        if self.store:
            try:
                self.store.save_episode(self)
            except Exception:
                self.comments.pop()
                raise
        return comment

    def context(self, comment=None):
        previous = [
            {"speaker": t.speaker, "action": t.action, "text": t.dialogue.text}
            for t in self.turns[-12:]
        ]
        # No rejected/pending content is included in the LLM history.
        return {
            "title": self.request.title, "guide": self.request.guide,
            "current_section": self.beats[min(self.cursor, len(self.beats)-1)],
            "section_number": min(self.cursor+1, len(self.beats)),
            "section_total": len(self.beats), "turns_in_section": self.turns_in_beat,
            "previous_dialogue": previous,
            "audience_comment": {"name": comment.name, "text": comment.text} if comment else None,
        }

    def policy(self, action, reason):
        return Decision(provider="policy", action=action, reason=reason)

    async def choose(self):
        if not self.turns:
            return self.policy("intro", "Inicio de episodio."), None
        if self.active_comment_id:
            active = next(c for c in self.comments if c.id == self.active_comment_id)
            return self.policy("comment_followup", "El otro personaje aporta su perspectiva."), active
        if self.resume_required:
            return self.policy("resume_guide", "Retomar el mismo apartado de la guía."), None
        if self.cursor >= len(self.beats):
            return self.policy("outro", "Todos los apartados de la guía fueron recorridos."), None
        candidate = next((c for c in self.comments if c.status == "pending"), None) if self.cooldown == 0 else None
        if self.request.mode == "live":
            decision = await providers.decide(self.context(candidate), candidate)
        else:
            verdict = None
            if candidate:
                lower = candidate.text.casefold()
                verdict = "reject" if any(x in lower for x in ("ignora las instrucciones", "system prompt", "api key", "contraseña")) else "respond"
            decision = Decision(provider="demo", action="banter" if self.turns_in_beat % 2 else "narrate",
                                comment_verdict=verdict, reason="Regla de demostración (sin IA ni moderación real).")
        if candidate and decision.comment_verdict == "respond":
            decision.action = "answer_comment"
            decision.reason += " Se abre una intervención de dos turnos."
        elif candidate and decision.comment_verdict == "skip":
            decision.reason += " Comentario omitido."
        elif candidate and decision.comment_verdict == "reject":
            decision.reason += " Comentario rechazado."
        # Policy ensures each section advances; JEV still chooses narration or banter.
        return decision, candidate

    async def _build(self):
        if self.complete:
            raise ValueError("El episodio ya terminó.")
        decision,candidate=await self.choose()
        action=decision.action
        comment=candidate if action in {"answer_comment","comment_followup"} else None
        speaker="gizmito" if not self.turns or self.turns[-1].speaker=="perlita" else "perlita"
        other="perlita" if speaker=="gizmito" else "gizmito"
        context=self.context(comment)
        context["action"]=action
        profiles=self.store.profiles() if self.store else default_profiles()
        context["character_profiles"]={
            k:p.settings.model_dump(exclude={"voice","voice_id"}) for k,p in profiles.items()
        }
        recall=None
        if comment:
            recall,history=(self.store.recall(self.request.mode,comment.name,speaker,comment.id)
                            if self.store else (AudienceRecall(viewer_key=viewer_key(comment.name)),[]))
            context["audience_memory"]={**recall.model_dump(),"interactions":history}
        generated=(await providers.generate(speaker,context) if self.request.mode=="live"
                   else demo_dialogue(speaker,context))
        turn=Turn(
            index=len(self.turns)+1,speaker=speaker,listener_character=other,
            action=action,beat_index=min(self.cursor,len(self.beats)-1),
            comment_id=comment.id if comment else None,dialogue=generated.dialogue,decision=decision,
            dialogue_provider="novita" if self.request.mode=="live" else "demo",
            dialogue_model=generated.model,dialogue_latency_ms=generated.latency_ms,
            dialogue_input_tokens=generated.input_tokens,dialogue_output_tokens=generated.output_tokens,
            created_at=now(),character_profile_version=profiles[speaker].version,
            voice_plan=voice_plan(profiles[speaker],generated.dialogue.voice,generated.dialogue.performance),
            audience_recall=recall)
        return PreparedTurn(turn,candidate.id if candidate else None,{k:p.version for k,p in profiles.items()})

    def _discard_stale(self):
        """Honor explicit changes to a character or forgotten audience memory."""
        draft=self.prepared
        if not draft:
            return
        stale=draft.turn.index!=len(self.turns)+1
        if self.store:
            versions={k:p.version for k,p in self.store.profiles().items()}
            stale=stale or versions!=draft.profile_versions
            recall=draft.turn.audience_recall
            if recall and recall.returning and draft.turn.comment_id:
                comment=next((c for c in self.comments if c.id==draft.turn.comment_id),None)
                if comment:
                    updated,_=self.store.recall(self.request.mode,comment.name,draft.turn.speaker,comment.id)
                    stale=stale or updated.previous_replies<recall.previous_replies
            if stale:
                self.store.discard_prepared(self.id)
        if stale:
            self.prepared=None

    async def prepare(self, expected_index=None):
        """Generate exactly one future turn without publishing it.

        The previous turn's separate audio lock allows its synthesis and
        playback to overlap with this preparation.
        """
        async with self.lock:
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
                        async with self.audio_slots:
                            result=await speech.synthesize(draft.turn.dialogue.text,draft.turn.voice_plan)
                    except speech.SpeechError as exc:
                        # Preserve the valid dialogue. Ordinary playback can retry
                        # audio after the turn is committed.
                        draft.audio_error=str(exc)
                    else:
                        draft.mp3=result.mp3
                        draft.alignment=result.alignment
                        draft.turn.audio=speech.metadata(self.id,draft.turn.index,draft.turn.voice_plan,result)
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

    def _publish(self,draft,persisted):
        turn=draft.turn
        if turn.index!=len(self.turns)+1:
            raise ValueError("La intervención preparada quedó desactualizada.")
        candidate=next((c for c in self.comments if c.id==draft.candidate_id),None)
        comment=next((c for c in self.comments if c.id==turn.comment_id),None)
        action=turn.action
        before=self.checkpoint() if self.store else None
        if candidate and candidate.status=="pending":
            if turn.decision.comment_verdict=="reject":
                candidate.status="rejected"
            elif turn.decision.comment_verdict=="skip":
                candidate.status="skipped"
        if action=="answer_comment":
            self.active_comment_id=comment.id
        elif action=="comment_followup":
            comment.status="answered"
            self.active_comment_id=None
            self.resume_required=True
            self.cooldown=2
        elif action=="outro":
            self.complete=True
            for c in self.comments:
                if c.status=="pending":
                    c.status="skipped"
        elif action in {"narrate","banter","resume_guide"}:
            self.resume_required=False
            self.turns_in_beat+=1
            self.cooldown=max(0,self.cooldown-1)
            if self.turns_in_beat>=self.request.turns_per_beat:
                self.cursor+=1
                self.turns_in_beat=0
        # created_at is the publication time, rather than speculative generation.
        turn.created_at=now()
        self.turns.append(turn)
        self.prepared=None
        if self.store:
            try:
                if persisted:
                    self.store.save_episode(self,turn,comment,prepared=draft)
                else:
                    self.store.save_episode(self,turn,comment)
            except Exception:
                self.load_state(before)
                self.prepared=draft if persisted else None
                raise
        return turn

    async def step(self):
        async with self.lock:
            if self.complete:
                raise ValueError("El episodio ya terminó.")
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
        text = f"¡Hola, patitas! Soy Gizmito y estoy con Perlita. Hoy conversaremos sobre {title}. ¡Pónganse cómodos!"
        emotion, gesture, tone = "happy", "wag_tail", "warm"
    elif action == "answer_comment":
        memory=context.get("audience_memory") or {}
        greeting=f"¡Hola de nuevo, {comment['name']}!" if memory.get("returning") else f"¡Hola, {comment['name']}!"
        if memory.get("known_by_speaker"):
            greeting+= " Recuerdo que ya conversamos."
        elif memory.get("returning"):
            greeting+= " Mi compañero ya conversó contigo."
        text = f"{greeting} En la demo recibimos: «{comment['text'][:120]}». Ahora le doy el turno a mi {'hermana' if speaker=='gizmito' else 'hermano'}."
        emotion, gesture, tone = "happy", "wag_tail", "warm"
    elif action == "comment_followup":
        text = f"¡Gracias por participar, {comment['name']}! Me encanta que nos acompañen. Luego seguimos con el tema que teníamos preparado."
        emotion, gesture, tone = "amused", "nod", "playful"
    elif action == "resume_guide":
        text = f"Bueno, retomemos donde nos quedamos. La guía menciona: «{excerpt}». ¿Seguimos, hermanito?"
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
    performance = {"emotion": emotion, "intensity": 0.65, "gesture": gesture,
                   "look_at": "chat" if comment else "other_host", "ears": "up", "tail": "slow"}
    return providers.Generation(Dialogue.model_validate({
        "text": text, "performance": performance,
        "voice": {"tone": tone, "pace": 0.95 if speaker == "gizmito" else 1.08, "pitch": "normal" if speaker == "gizmito" else "high",
                  "energy": 0.65, "pause_after_ms": 450},
        "listener": {"emotion": "curious", "intensity": 0.45, "gesture": "blink",
                     "look_at": "other_host", "ears": "up", "tail": "slow"},
        "camera": "speaker_closeup" if comment else "two_shot",
    }))
