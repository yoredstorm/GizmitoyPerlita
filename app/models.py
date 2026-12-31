from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from typing_extensions import Annotated

Character = Literal["gizmito", "perlita"]
Emotion = Literal["neutral", "happy", "curious", "surprised", "amused", "sad", "worried", "annoyed", "tender", "afraid", "relieved"]
Gesture = Literal["idle", "head_tilt", "head_turn", "nod", "shake_head", "wag_tail", "ears_back", "laugh", "look_down", "blink", "small_jump", "tremble", "flinch", "look_around", "lean_back"]
LookAt = Literal["other_host", "camera", "chat", "down"]
Tone = Literal["warm", "playful", "sarcastic", "serious", "excited", "soft", "curious", "reassuring", "whisper", "tense"]
Action = Literal["intro", "narrate", "banter", "answer_comment", "comment_followup", "resume_guide", "commercial", "topic_close", "outro"]
Mode = Literal["demo", "live"]
SourceMode = Literal["guide", "story_read", "story_adapt", "podcast"]
SourceKind = Literal["story","topic","factual"]
VoiceDirection = Literal["classic","expressive"]
PodcastRhythm = Literal["classic","dynamic","extended"]
PodcastExecution = Literal["scripted","autonomous","organic"]
ConversationIntent = Literal["introduce","advance","question","challenge","interpret","reassure","humor","conclude","answer","clarify","concede","reconcile","recall","transition","acknowledge"]
EditorialRating = Literal["excellent","mechanical","out_of_character","repetitive","good_humor","poor_interrupt","good_contrast","clear_answer"]
Genre = Literal["casual", "horror", "comedy", "debate", "storytelling", "audience"]
InteractionKind = Literal["none", "interrupt", "reaction", "overlap", "nonverbal", "suspense_pause"]

def clean(minimum: int, maximum: int):
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=minimum, max_length=maximum)]

class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

class PromotionalSpot(StrictModel):
    product: clean(1,100)
    phrase: clean(1,260)
    benefits: clean(1,260)
    call_to_action: clean(0,100) = ""
    placement: Literal["early","middle","late"] = "middle"

class ProducerPolicy(StrictModel):
    round_limit: int = Field(default=6,ge=1,le=20)
    max_round_seconds: int | None = Field(default=None,ge=10,le=600)
    break_seconds: int = Field(default=0,ge=0,le=120)
    topic_order: Literal["ordered","audience"] = "ordered"
    close_when_empty: bool = True
    close_grace_seconds: int = Field(default=15,ge=5,le=600)

class EpisodeRequest(StrictModel):
    title: clean(1, 140)
    guide: clean(0, 12000) = ""
    mode: Mode = "demo"
    turns_per_beat: int = Field(default=3, ge=2, le=6)
    audio_enabled: bool = False
    prefetch_enabled: bool = True
    genre: Genre = "casual"
    dynamic_enabled: bool = False
    source_mode: SourceMode = "guide"
    narrator: Character = "gizmito"
    source_kind: SourceKind = "topic"
    voice_direction: VoiceDirection = "classic"
    podcast_rhythm: PodcastRhythm = "classic"  # preserve stored v0.5 plans
    fluid_dialogue: bool = False
    sound_enabled: bool = False
    sound_level: float = Field(default=1,ge=0,le=1)
    audience_mode: Literal["off","auto","bookends","live"] = "off"  # existing API clients and saved episodes retain their mix
    track_playback: bool = False
    cross_episode_memory: bool = False
    adaptive_buffer: bool = True
    conversational_audio: bool = False  # opt-in, backwards-compatible stored episodes
    target_minutes: int | None = Field(default=None,ge=2,le=60)
    extra_exchanges: int = Field(default=0,ge=0,le=4)
    promotions: list[PromotionalSpot] = Field(default_factory=list,max_length=2)
    audience_intelligence: bool = False
    automatic_moderation: bool = False
    continuous_show: bool = False
    audience_break_seconds: int = Field(default=15,ge=0,le=120)
    autonomous_studio: bool = False  # opt-in: shared state and adaptive routing
    natural_turntaking: bool = False  # 1.10: new live turn-taking policy
    podcast_execution: PodcastExecution = "scripted"  # preserve previously approved exact delivery

    @model_validator(mode="after")
    def validate_source(self):
        if self.continuous_show:self.automatic_moderation=True
        if self.source_mode!="podcast" and (self.promotions or self.extra_exchanges or self.target_minutes is not None):
            raise ValueError("Las pautas comerciales y exploración se configuran en Podcast dialogado.")
        if self.extra_exchanges and self.podcast_execution!="organic":raise ValueError("La exploración adicional requiere Estudio libre.")
        if self.source_mode!="podcast" and len(self.guide)<10:
            raise ValueError("Para pauta libre o relato, escribe al menos diez caracteres.")
        if self.source_mode=="podcast" and self.source_kind=="story" and len(self.guide)<10:
            raise ValueError("Para un podcast basado en un relato, genera la historia en el estudio o pega el texto.")
        return self


class IdeaRequest(StrictModel):
    mode: Mode = "demo"
    genre: Genre | None = None
    hint: clean(0, 1600) = ""


class StoryRequest(StrictModel):
    mode: Mode = "demo"
    title: clean(1, 140)
    premise: clean(10, 1600)
    genre: Genre = "storytelling"
    source_kind: SourceKind = "story"
    source_mode: SourceMode = "podcast"


class IdeaDraft(StrictModel):
    title: clean(1, 140)
    premise: clean(10, 1600)
    genre: Genre
    source_kind: SourceKind
    source_mode: SourceMode


class StoryDraft(StrictModel):
    title: clean(1, 140)
    guide: clean(10, 12000)

class CommentRequest(StrictModel):
    platform: Literal["sim","youtube","twitch","tiktok","external"] = "sim"
    viewer_id: clean(1,160) | None = None
    external_id: clean(1,160) | None = None
    name: clean(1, 50)
    text: clean(1, 500)

    @model_validator(mode="after")
    def validate_platform(self):
        if self.platform!="sim" and (not self.viewer_id or not self.external_id):
            raise ValueError("Un comentario externo requiere ID estable de usuario y mensaje.")
        return self

class CommentBatch(StrictModel):
    messages: list[CommentRequest] = Field(min_length=1,max_length=50)

class VoiceSettings(StrictModel):
    stability: float = Field(default=0.5, ge=0, le=1)
    similarity_boost: float = Field(default=0.75, ge=0, le=1)
    style: float = Field(default=0.2, ge=0, le=1)
    speed: float = Field(default=1, ge=0.7, le=1.2)
    use_speaker_boost: bool = True
    adapt_emotion: bool = True
    dramatic_intensity: float = Field(default=.8, ge=0, le=1)

class InteractionSettings(StrictModel):
    impulsiveness: float = Field(default=.5, ge=0, le=1)
    curiosity: float = Field(default=.8, ge=0, le=1)
    fear_sensitivity: float = Field(default=.7, ge=0, le=1)
    patience: float = Field(default=.5, ge=0, le=1)
    interruptions: float = Field(default=.5, ge=0, le=1)

class CognitiveSettings(StrictModel):
    assertiveness: float = Field(default=.5, ge=0, le=1)
    empathy: float = Field(default=.7, ge=0, le=1)
    playfulness: float = Field(default=.5, ge=0, le=1)
    openness: float = Field(default=.6, ge=0, le=1)
    competitiveness: float = Field(default=.4, ge=0, le=1)
    initiative: float = Field(default=.5, ge=0, le=1)

class ProfileSettings(StrictModel):
    identity: clean(1, 1500)
    personality: clean(1, 1500)
    speaking_style: clean(1, 1500)
    relationship: clean(1, 1500)
    boundaries: clean(1, 1500)
    voice_id: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[A-Za-z0-9_-]{10,100}$")]
    voice: VoiceSettings
    interaction: InteractionSettings = Field(default_factory=InteractionSettings)
    cognition: CognitiveSettings = Field(default_factory=CognitiveSettings)
    preferences: clean(0,1500) = ""
    positions: clean(0,1500) = ""

class CharacterProfile(StrictModel):
    character: Character
    version: int = Field(ge=1)
    settings: ProfileSettings

class ProfileUpdate(StrictModel):
    expected_version: int = Field(ge=1)
    settings: ProfileSettings

class VoicePlan(StrictModel):
    voice_id: str
    model_id: str
    stability: float = Field(ge=0, le=1)
    similarity_boost: float = Field(ge=0, le=1)
    style: float = Field(ge=0, le=1)
    speed: float = Field(ge=0.7, le=1.2)
    use_speaker_boost: bool
    phrase_tags: list[dict] = Field(default_factory=list,max_length=2)
    delivery_tag: Literal["whispers","nervously","serious","curious","laughs","excited","softly","sighs","inhales"] | None = None
    output_gain: float = Field(default=1, ge=.3, le=1)

    def provider_settings(self):
        result=self.model_dump(exclude={"voice_id", "model_id", "delivery_tag", "output_gain", "phrase_tags"})
        if self.model_id in {"eleven_v4","eleven_v4_turbo","eleven_v3"}:
            result.pop("style",None)
            result.pop("use_speaker_boost",None)
        return result

class AudioMetadata(StrictModel):
    audio_url: str
    alignment_url: str
    voice_id: str
    model_id: str
    duration_seconds: float = Field(ge=0)
    character_count: int = Field(ge=0)
    latency_ms: int = Field(ge=0)
    bytes: int = Field(ge=0)
    created_at: str
    loudness_lufs: float | None = None
    normalization_gain: float = Field(default=1,ge=0,le=1)

class AudienceRecall(StrictModel):
    viewer_key: str
    returning: bool = False
    known_by_speaker: bool = False
    previous_comments: int = 0
    previous_replies: int = 0
    speaker_replies: int = 0
    last_seen: str | None = None

class Voice(StrictModel):
    tone: Tone
    pace: float = Field(ge=0.75, le=1.25)
    pitch: Literal["low", "normal", "high"]
    energy: float = Field(ge=0, le=1)
    pause_after_ms: int = Field(ge=100, le=2000)

class Acting(StrictModel):
    emotion: Emotion
    intensity: float = Field(ge=0, le=1)
    gesture: Gesture
    look_at: LookAt
    ears: Literal["neutral", "up", "back"]
    tail: Literal["still", "slow", "fast"]

class ListenerCue(StrictModel):
    # An exact excerpt ending at a natural phrase boundary in the main text.
    after_text: clean(1, 240)
    kind: Literal["reaction","interrupt","overlap"] | None = None
    text: clean(0, 100) = ""
    performance: Acting
    voice: Voice

class VocalBeat(StrictModel):
    start_char: int = Field(ge=1,le=599)
    tone: Tone

SoundCategory = Literal["applause","laughter","rain","wind","creak","footsteps","thunder","heartbeat","knock","chime","room_tone","rustle",
    "door_open","door_close","scratch","dog_bark","dog_whine","toy_squeak","collar","bowl","clock","object_drop",
    "switch","water","forest","night","traffic","motor","phone","suspense",
    "audience_open","audience_close","audience_applause","audience_laugh","audience_gasp","audience_cheer","audience_room"]
SoundPlacement = Literal["before","during","after"]

class SoundDirection(StrictModel):
    category: SoundCategory
    anchor: clean(1,240)
    placement: SoundPlacement = "during"
    intensity: Literal["subtle","normal","accent"] = "normal"
    reason: clean(0,240) = ""
    scope: Literal["auto","moment","scene","stop"] = "auto"
    mix: Literal["auto","overlap","beat"] = "auto"
    asset_id: str | None = Field(default=None,pattern=r"^[a-z_]+_[0-9]{2}$")

class SoundReport(StrictModel):
    source: Literal["off","novita_dialogue","novita_script","novita_director","local_fallback","hybrid","demo"] = "off"
    status: Literal["off","planned","silence","ready","partial","omitted"] = "off"
    reason: str = ""
    latency_ms: int = Field(default=0,ge=0)
    input_tokens: int = Field(default=0,ge=0)
    output_tokens: int = Field(default=0,ge=0)
    warnings: list[str] = Field(default_factory=list,max_length=8)
    requested: int | None = Field(default=None,ge=0)
    selected: int | None = Field(default=None,ge=0)
    placed: int | None = Field(default=None,ge=0)
    policy_notes: list[str] = Field(default_factory=list,max_length=8)
    ambient_continued: bool = False
    finalized: bool = False
    overlay_count: int = Field(default=0,ge=0)
    carried_count: int = Field(default=0,ge=0)
    inserted_silence_ms: int = Field(default=0,ge=0)

class Dialogue(StrictModel):
    text: clean(1, 600)
    performance: Acting
    voice: Voice
    listener: Acting
    camera: Literal["two_shot", "speaker_closeup", "listener_closeup", "wide"]
    listener_cue: ListenerCue | None = None
    vocal_event: Literal["sighs","laughs","inhales"] | None = None
    floor_after: Literal["hold","handoff"] | None = None
    filler_trimmed: int = Field(default=0,ge=0,le=10)
    spark_used: bool = False
    vocal_beats: list[VocalBeat] = Field(default_factory=list,max_length=2)
    sound_design: list[SoundDirection] | None = Field(default=None,max_length=2)

class Comment(StrictModel):
    platform: Literal["sim","youtube","twitch","tiktok","external"] = "sim"
    viewer_id: str | None = None
    external_id: str | None = None
    id: str
    name: str
    text: str
    status: Literal["classifying", "review", "pending", "answered", "skipped", "rejected"] = "pending"
    category: Literal["question","opinion","greeting","suggestion","critique","other","hate","spam","unsafe","unknown"] = "unknown"
    moderation: Literal["legacy","classifying","approved","review","rejected"] = "legacy"
    moderation_provider: Literal["jev","demo","operator","policy"] | None = None
    moderation_reason: str = ""
    moderation_confidence: float | None = Field(default=None,ge=0,le=1)
    studio_attempts: int = Field(default=0,ge=0,le=2)
    received_at: str | None = None
    classified_at: str | None = None
    reviewed_at: str | None = None

class Decision(StrictModel):
    provider: Literal["jev", "demo", "policy"]
    model: str | None = None
    action: Action
    interaction: InteractionKind = "none"
    interaction_reason: str | None = None
    floor: Literal["handoff","hold"] | None = None
    sound_intent: Literal["silence","ambience","punctuate","reaction"] | None = None
    intent: ConversationIntent | None = None
    direction: dict = Field(default_factory=dict)
    intent_confidence: float | None = Field(default=None,ge=0,le=1)
    intent_probabilities: dict[str,float] = Field(default_factory=dict)
    studio_chat_depth: Literal[1,2,4] = 2
    chat_speaker: Character | None = None  # only the first response owns the selected lead
    comment_verdict: Literal["respond", "skip", "reject", "review"] | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)
    probabilities: dict[str, float] = Field(default_factory=dict)
    reason: str
    latency_ms: int = 0
    input_tokens: int = 0
    output_tokens: int = 0

class Interaction(StrictModel):
    kind: InteractionKind
    character: Character
    after_char: int = Field(ge=0)
    text: str = ""
    performance: Acting
    voice_plan: VoicePlan | None = None
    audio: AudioMetadata | None = None
    status: Literal["planned", "ready", "degraded"] = "planned"
    error: str | None = None

class TimelineEvent(StrictModel):
    kind: Literal["speech", "resume", "reaction", "backchannel", "cut_in", "gesture", "pause"]
    character: Character
    start_ms: int = Field(ge=0)
    end_ms: int = Field(ge=0)
    channel: Literal["main", "listener"] | None = None
    source_start_ms: int = Field(default=0, ge=0)
    gain: float = Field(default=1, ge=0, le=1)
    emotion: Emotion | None = None
    gesture: Gesture | None = None

class StoryReference(StrictModel):
    fragment_index: int = Field(ge=1)
    fragment_total: int = Field(ge=1)
    start_char: int = Field(ge=0)
    end_char: int = Field(ge=0)
    source_text: str
    delivery: Literal["literal", "adapted", "fallback_literal", "demo_literal"]
    fidelity_verdict: Literal["faithful", "incomplete", "changed", "unavailable"] | None = None
    review_latency_ms: int = Field(default=0, ge=0)
    review_input_tokens: int = Field(default=0, ge=0)
    review_output_tokens: int = Field(default=0, ge=0)

class ScriptLine(StrictModel):
    speaker: Character
    intent: ConversationIntent | None = None
    text: clean(1, 600)
    agenda: clean(0,600) = ""  # content without spoken prose; text remains the approved fallback
    agenda_kind: Literal["point","exchange"] = "point"
    tone: Tone = "warm"
    emotion: Emotion = "neutral"
    pace: float = Field(default=1, ge=.75, le=1.25)
    gesture: Gesture = "idle"
    pause_after_ms: int = Field(default=450, ge=100, le=2000)
    reaction_text: clean(0, 80) = ""
    reaction_anchor: clean(0, 200) = ""
    memory_ref: clean(1,100) | None = None
    sound_design: list[SoundDirection] | None = Field(default=None,max_length=2)

class ScriptSegment(StrictModel):
    phase: Literal["opening","body","closing","commercial","explore"]
    title: clean(1, 120)
    objective: clean(1, 400)
    source_index: int | None = Field(default=None, ge=1)
    lines: list[ScriptLine] = Field(min_length=2,max_length=6)

class PlanDraft(StrictModel):
    summary: clean(1, 1600)
    caveats: list[clean(1,400)] = Field(default_factory=list,max_length=8)
    segments: list[ScriptSegment] = Field(min_length=3,max_length=13)

class EditorialCheck(StrictModel):
    criterion: Literal["grounding","naturalness"]
    status: Literal["passed","polish","needs_revision","unavailable"]
    detail: str
    block: int | None = Field(default=None,ge=1,le=8)

class EditorialPlan(StrictModel):
    draft: PlanDraft
    source_blocks: list[str] = Field(default_factory=list)
    review: Literal["grounded","needs_revision","unavailable","demo"]
    review_note: str = ""
    review_checks: list[EditorialCheck] = Field(default_factory=list,max_length=2)
    repair_attempted: bool = False
    repair_applied: bool = False
    memory_context: list[dict] = Field(default_factory=list,max_length=4)
    learning_context: dict = Field(default_factory=dict)
    character_bible: dict = Field(default_factory=dict)
    studio_preproduction: dict = Field(default_factory=dict)
    approved_by_studio: bool = False
    narrative_map: list[dict] = Field(default_factory=list,max_length=13)
    preflight: dict = Field(default_factory=dict)
    provider: Literal["novita","demo"]
    model: str | None = None
    revision: int = Field(default=1,ge=1)
    approved: bool = False
    approved_with_warning: bool = False
    planning_input_tokens: int = 0
    planning_output_tokens: int = 0
    review_input_tokens: int = 0
    review_output_tokens: int = 0

class ScriptReference(StrictModel):
    revision: int = Field(ge=1)
    segment_index: int = Field(ge=1)
    line_index: int = Field(ge=1,le=6)
    source_index: int | None = None
    section_kind: Literal["opening","body","closing","commercial","explore"] | None = None
    delivery: Literal["approved","autonomous","fallback"] = "approved"
    adaptation_review: Literal["accepted","rejected","unavailable","not_run"] = "not_run"
    adaptation_note: str = ""
    agenda_kind: Literal["point","exchange"] | None = None
    agenda: str | None = None
    floor_reassigned: bool = False
    floor_role: Literal["hold","return"] | None = None
    fallback_line_index: int | None = Field(default=None,ge=1,le=6)
    spark: Literal["tease","imagine","literal","detail","reconsider","contagion","callback","anticipate"] | None = None
    spark_ref: str | None = None
    spark_used: bool = False
    spark_review: Literal["used","not_used","not_run"] = "not_run"
    listening_mode: Literal["answer","return","extend","care","consider","connect"] | None = None
    listening_ref: int | None = Field(default=None,ge=1)
    listening_review: Literal["connected","weak","uncertain","not_applicable","not_run"] = "not_run"
    studio_memory_ref: str | None = None
    studio_memory_review: Literal["fit","weak","not_run"] = "not_run"
    studio_route: Literal["advance","follow_thread","explore_audience","return_to_agenda"] | None = None
    studio_route_review: Literal["fit","weak","not_run"] = "not_run"
    studio_sound_review: Literal["fit","omit","not_run"] = "not_run"
    continuation_review: Literal["responsive","ignored","uncertain","not_run"] = "not_run"
    character_fit: Literal["fit","neutralized","not_applicable","not_run"] = "not_run"
    review_latency_ms: int = Field(default=0,ge=0)
    review_input_tokens: int = Field(default=0,ge=0)
    review_output_tokens: int = Field(default=0,ge=0)

class SoundCue(StrictModel):
    asset_id: str
    category: str
    anchor_char: int = Field(default=0,ge=0)
    start_ms: int = Field(default=0,ge=0)
    duration_ms: int = Field(ge=0)
    gain: float = Field(ge=0,le=20)
    bed: bool = False
    anchor_end_char: int | None = Field(default=None,ge=0)
    anchor_text: str = ""
    placement: SoundPlacement = "during"
    intensity: Literal["subtle","normal","accent"] = "normal"
    reason: str = ""
    timing: Literal["planned","exact","normalized","boundary","legacy"] = "legacy"
    hold_ms: int = Field(default=0,ge=0,le=2000)
    source_start_ms: int = Field(default=0,ge=0)
    calibration_level: float | None = Field(default=None,ge=0,le=1)
    calibration_adjust_db: float = Field(default=0,ge=-4,le=4)
    estimated_rms_dbfs: float | None = None
    estimated_peak_dbfs: float | None = None
    loop_length_ms: int = Field(default=0,ge=0)
    loop_phase_ms: int = Field(default=0,ge=0)
    elapsed_bed_ms: int = Field(default=0,ge=0)
    continuation: bool = False
    fade_in_ms: int | None = Field(default=None,ge=0,le=3000)
    fade_out_ms: int | None = Field(default=None,ge=0,le=3000)
    production: Literal["opening","closing","reaction","room"] | None = None
    duck_start_ms: int = Field(default=0,ge=0)
    duck_end_ms: int = Field(default=0,ge=0)
    duck_gain: float = Field(default=1,ge=0.01,le=1)
    mix_mode: Literal["legacy","overlay","beat","bed"] = "legacy"
    remaining_ms: int = Field(default=0,ge=0,le=20000)
    elapsed_event_ms: int = Field(default=0,ge=0)
    gain_envelope: list[tuple[Annotated[int,Field(ge=0)], Annotated[float,Field(ge=0,le=1)]]] = Field(default_factory=list,max_length=64)


class OralDelivery(StrictModel):
    kind: Literal["closing","suspense","handoff","reflection","quick","develop"]
    pause_ms: int = Field(ge=100,le=2000)
    requested_pause_ms: int = Field(ge=100,le=2000)
    reason: str
    words: int = Field(ge=0)


class Turn(StrictModel):
    schema_version: Literal["1.0", "1.1", "1.2", "1.3", "1.4"] = "1.1"
    index: int
    topic_index: int = Field(default=0,ge=0)
    topic_title: str | None = None
    speaker: Character
    listener_character: Character
    action: Action
    beat_index: int
    comment_id: str | None = None
    dialogue: Dialogue
    decision: Decision
    dialogue_provider: Literal["novita", "demo", "script"]
    dialogue_model: str | None = None
    dialogue_latency_ms: int = 0
    dialogue_input_tokens: int = 0
    dialogue_output_tokens: int = 0
    dialogue_attempts: int = 1
    character_profile_version: int | None = None
    voice_plan: VoicePlan | None = None
    audience_recall: AudienceRecall | None = None
    audio: AudioMetadata | None = None
    genre: Genre = "casual"
    story: StoryReference | None = None
    script: ScriptReference | None = None
    interaction: Interaction | None = None
    timeline: list[TimelineEvent] = Field(default_factory=list)
    timeline_duration_ms: int | None = Field(default=None, ge=0)
    prefetched: bool = False
    preparation_ms: int | None = Field(default=None, ge=0)
    media_id: str | None = None
    airing_started_at: str | None = None
    airing_completed_at: str | None = None
    sound_cues: list[SoundCue] = Field(default_factory=list,max_length=4)
    sound_report: SoundReport = Field(default_factory=SoundReport)
    sound_policy_version: Literal["scene_v1","scene_v2"] | None = None
    sound_candidates: list[SoundCue] | None = Field(default=None,max_length=2)
    sound_plan_warnings: list[str] = Field(default_factory=list,max_length=8)
    ambient_stop: SoundDirection | None = None
    sound_tail_ms: int = Field(default=0,ge=0,le=2000)
    sound_feedback: dict[str,Literal["correct","too_quiet","too_loud","wrong_effect","wrong_timing"]] = Field(default_factory=dict)
    sound_missing_feedback: SoundDirection | None = None
    studio_mix: bool = False
    studio_audience: Literal["off","bookends","live"] = "off"
    character_state: dict = Field(default_factory=dict)
    behavior_report: dict = Field(default_factory=dict)
    conversational_audio: bool = False
    target_minutes: int | None = Field(default=None,ge=2,le=60)
    extra_exchanges: int = Field(default=0,ge=0,le=4)
    promotions: list[PromotionalSpot] = Field(default_factory=list,max_length=2)
    autonomous_studio: bool = False  # opt-in: shared state and adaptive routing
    natural_turntaking: bool = False
    audio_render: Literal["single","dialogue","dialogue_fallback"] = "single"
    dialogue_group: str | None = None
    dialogue_join_next: bool = False
    oral_delivery: OralDelivery | None = None
    memory_references: list[dict] = Field(default_factory=list,max_length=4)
    studio_chat_review: Literal["accepted","safe_bridge","not_run"] = "not_run"
    studio_context_id: str | None = None
    studio_audience_epoch: str | None = None
    editorial_feedback: EditorialRating | None = None
    created_at: str
