from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from typing_extensions import Annotated

Character = Literal["gizmito", "perlita"]
Emotion = Literal["neutral", "happy", "curious", "surprised", "amused", "sad", "worried", "annoyed", "tender", "afraid", "relieved"]
Gesture = Literal["idle", "head_tilt", "head_turn", "nod", "shake_head", "wag_tail", "ears_back", "laugh", "look_down", "blink", "small_jump", "tremble", "flinch", "look_around", "lean_back"]
LookAt = Literal["other_host", "camera", "chat", "down"]
Tone = Literal["warm", "playful", "sarcastic", "serious", "excited", "soft", "curious", "reassuring", "whisper", "tense"]
Action = Literal["intro", "narrate", "banter", "answer_comment", "comment_followup", "resume_guide", "outro"]
Mode = Literal["demo", "live"]
SourceMode = Literal["guide", "story_read", "story_adapt"]
Genre = Literal["casual", "horror", "comedy", "debate", "storytelling", "audience"]
InteractionKind = Literal["none", "interrupt", "reaction", "overlap", "nonverbal", "suspense_pause"]

def clean(minimum: int, maximum: int):
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=minimum, max_length=maximum)]

class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

class EpisodeRequest(StrictModel):
    title: clean(1, 140)
    guide: clean(10, 12000)
    mode: Mode = "demo"
    turns_per_beat: int = Field(default=3, ge=2, le=6)
    audio_enabled: bool = False
    prefetch_enabled: bool = True
    genre: Genre = "casual"
    dynamic_enabled: bool = False
    source_mode: SourceMode = "guide"
    narrator: Character = "gizmito"

class CommentRequest(StrictModel):
    name: clean(1, 50)
    text: clean(1, 500)

class VoiceSettings(StrictModel):
    stability: float = Field(default=0.5, ge=0, le=1)
    similarity_boost: float = Field(default=0.75, ge=0, le=1)
    style: float = Field(default=0.2, ge=0, le=1)
    speed: float = Field(default=1, ge=0.7, le=1.2)
    use_speaker_boost: bool = True
    adapt_emotion: bool = True

class InteractionSettings(StrictModel):
    impulsiveness: float = Field(default=.5, ge=0, le=1)
    curiosity: float = Field(default=.8, ge=0, le=1)
    fear_sensitivity: float = Field(default=.7, ge=0, le=1)
    patience: float = Field(default=.5, ge=0, le=1)
    interruptions: float = Field(default=.5, ge=0, le=1)

class ProfileSettings(StrictModel):
    identity: clean(1, 1500)
    personality: clean(1, 1500)
    speaking_style: clean(1, 1500)
    relationship: clean(1, 1500)
    boundaries: clean(1, 1500)
    voice_id: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[A-Za-z0-9_-]{10,100}$")]
    voice: VoiceSettings
    interaction: InteractionSettings = Field(default_factory=InteractionSettings)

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

    def provider_settings(self):
        return self.model_dump(exclude={"voice_id", "model_id"})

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
    text: clean(0, 100) = ""
    performance: Acting
    voice: Voice

class Dialogue(StrictModel):
    text: clean(1, 600)
    performance: Acting
    voice: Voice
    listener: Acting
    camera: Literal["two_shot", "speaker_closeup", "listener_closeup", "wide"]
    listener_cue: ListenerCue | None = None

class Comment(StrictModel):
    id: str
    name: str
    text: str
    status: Literal["pending", "answered", "skipped", "rejected"] = "pending"

class Decision(StrictModel):
    provider: Literal["jev", "demo", "policy"]
    model: str | None = None
    action: Action
    interaction: InteractionKind = "none"
    interaction_reason: str | None = None
    comment_verdict: Literal["respond", "skip", "reject"] | None = None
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
    kind: Literal["speech", "resume", "reaction", "gesture", "pause"]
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

class Turn(StrictModel):
    schema_version: Literal["1.0", "1.1", "1.2", "1.3"] = "1.1"
    index: int
    speaker: Character
    listener_character: Character
    action: Action
    beat_index: int
    comment_id: str | None = None
    dialogue: Dialogue
    decision: Decision
    dialogue_provider: Literal["novita", "demo"]
    dialogue_model: str | None = None
    dialogue_latency_ms: int = 0
    dialogue_input_tokens: int = 0
    dialogue_output_tokens: int = 0
    character_profile_version: int | None = None
    voice_plan: VoicePlan | None = None
    audience_recall: AudienceRecall | None = None
    audio: AudioMetadata | None = None
    genre: Genre = "casual"
    story: StoryReference | None = None
    interaction: Interaction | None = None
    timeline: list[TimelineEvent] = Field(default_factory=list)
    timeline_duration_ms: int | None = Field(default=None, ge=0)
    prefetched: bool = False
    preparation_ms: int | None = Field(default=None, ge=0)
    created_at: str
