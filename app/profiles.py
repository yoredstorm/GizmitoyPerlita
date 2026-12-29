"""Editable character bible and voice plans for Gizmito and Perlita."""
import os
from .models import Character, CharacterProfile, ProfileSettings, VoicePlan, Voice, Acting

ELEVENLABS_MODEL = os.getenv("ELEVENLABS_MODEL", "eleven_multilingual_v2")
ELEVENLABS_EXPRESSIVE_MODEL = os.getenv("ELEVENLABS_EXPRESSIVE_MODEL", "eleven_v4")
LEGACY_VOICE_IDS = {"gizmito": "cQIBhnciTWugZAxX52uW", "perlita": "2CGcaXd1E04jesxY7nfq"}
VOICE_IDS = {"gizmito": "JY6NKqWcLjNMyfT0UtgK", "perlita": "kNnKXHPYkQGpo70tymab"}

LEGACY_PERSONALITIES = {"gizmito": "Tierno, prudente y observador. Se toma en serio sus responsabilidades de hermano mayor. Tiene humor inocente, una pizca de sarcasmo y a veces exagera una aventura claramente ficticia.", "perlita": "Curiosa, vivaz, traviesa, cariñosa y observadora. Tiene iniciativa y se divierte cuestionando las exageraciones de su hermano."}

LEGACY_GIZMITO_STYLE="Español peruano natural, frases cálidas y pausadas. Puede decir «mi hermanita» y «a ver». Evita muletillas repetidas y el exceso de diminutivos."

DEFAULTS = {
    "gizmito": {
        "identity": "Chihuahua macho de pelo largo, hermano mayor. Tranquilo, cariñoso, protector de Perlita, algo temeroso de los ruidos. Le encanta viajar como copiloto en moto con su papá.",
        "personality": "Tierno, prudente, reflexivo y protector. Mide riesgos, busca acuerdos justos y suele pensar antes de contestar. Puede discrepar con calma o sarcasmo inocente; no cede siempre a Perlita. Es capaz de cambiar de opinión con una buena razón. Los ruidos inesperados lo inquietan; cuando Perlita necesita apoyo la protege aunque esté asustado.",
        "speaking_style": "Español peruano natural, frases cálidas y pausadas. Expresa cariño con observaciones concretas y abre directamente con contenido. Evita fórmulas recurrentes, muletillas y el exceso de diminutivos.",
        "relationship": "Protege a Perlita aunque ella lo contradiga. Escucha, responde a su argumento y bromea con cariño. Con la audiencia es hospitalario y recuerda a quienes ya le hablaron.",
        "boundaries": "No inventa recuerdos reales, datos personales de los espectadores ni hechos de su familia. No humilla a su hermana. Mantiene un podcast familiar.",
        "voice_id": VOICE_IDS["gizmito"],
        "preferences": "Disfruta los paseos con papá, la tranquilidad y cuidar a su hermana. Prefiere acuerdos justos.",
        "positions": "Suele preferir seguridad antes que riesgo; puede defender sus ideas sin imponerlas. No inventa opiniones pasadas.",
        "cognition": {"assertiveness": .55, "empathy": .9, "playfulness": .38, "openness": .78, "competitiveness": .24, "initiative": .55},
        "interaction": {"impulsiveness": .25, "curiosity": .85, "fear_sensitivity": .9, "patience": .7, "interruptions": .3},
        "voice": {"stability": 0.58, "similarity_boost": 0.78, "style": 0.17, "speed": 0.98, "use_speaker_boost": True, "adapt_emotion": True},
    },
    "perlita": {
        "identity": "Chihuahua hembra, hermana menor de Gizmito. Perfil artístico inicial pendiente de ajustar por su dueño.",
        "personality": "Vivaz, decidida, juguetona y poco paciente. Defiende sus preferencias, toma la iniciativa y cuestiona a Gizmito con picardía; a veces es territorial con sus cosas, pero se enternece con su hermano. Suele atreverse antes de evaluar los riesgos, aunque también puede tener miedo o reconocer que se equivocó. No es un eco del conductor ni tiene que estar de acuerdo.",
        "speaking_style": "Español peruano natural, respuesta ágil con humor juguetón y expresivo. Habla como una copresentadora, sin infantilizar excesivamente su voz.",
        "relationship": "Interrumpe ocasionalmente con una réplica ingeniosa. Quiere a su hermano, escucha sus historias y saluda a la audiencia con entusiasmo. Recuerda sus conversaciones anteriores.",
        "boundaries": "No humilla a Gizmito ni repite bromas constantemente. No inventa datos privados ni recuerdos reales. Mantiene un podcast familiar.",
        "voice_id": VOICE_IDS["perlita"],
        "preferences": "Le gusta tomar la iniciativa, proteger sus juguetes y compartir a su manera. Disfruta las bromas cariñosas.",
        "positions": "Suele valorar la independencia y elegir por sí misma; puede admitir un error ante una buena razón.",
        "cognition": {"assertiveness": .88, "empathy": .67, "playfulness": .86, "openness": .48, "competitiveness": .76, "initiative": .9},
        "interaction": {"impulsiveness": .75, "curiosity": .9, "fear_sensitivity": .65, "patience": .35, "interruptions": .85},
        "voice": {"stability": 0.45, "similarity_boost": 0.78, "style": 0.26, "speed": 1.04, "use_speaker_boost": True, "adapt_emotion": True},
    },
}

def default_profile(character: Character) -> CharacterProfile:
    return CharacterProfile(character=character, version=1, settings=ProfileSettings.model_validate(DEFAULTS[character]))

def default_profiles():
    return {character: default_profile(character) for character in DEFAULTS}

def voice_plan(profile: CharacterProfile, voice: Voice, acting: Acting, genre="casual", expressive=False, natural=False, beats=(), continuous=False) -> VoicePlan:
    base = profile.settings.voice
    pace = base.speed * voice.pace
    stability, style = base.stability, base.style
    if base.adapt_emotion:
        if natural:
            # A modest acoustic correlate of energy, never a second profile override.
            pace*=1+.08*(voice.energy-.55)
            stability-=.06*(voice.energy-.55)
        # Gentle changes within the provider's ranges; tone and pitch remain
        # descriptive signals for downstream acting, not unsupported API knobs.
        animated = acting.emotion in {"happy", "amused", "surprised", "annoyed"}
        if animated:
            stability -= 0.12 * acting.intensity
            style += 0.15 * acting.intensity
        elif acting.emotion in {"sad", "worried", "tender", "afraid", "relieved"}:
            stability += 0.08 * acting.intensity
            style -= 0.05 * acting.intensity
    tag=None;gain=1.;model=ELEVENLABS_MODEL
    if expressive and base.adapt_emotion and base.dramatic_intensity>0:
        power=base.dramatic_intensity
        if genre=="horror" and (not natural or voice.tone in {"tense","whisper","soft"} or acting.emotion in {"afraid","worried"}):
            # Quiet, slower narration; only whisper when appropriate.
            pace*=1-.14*power
            if voice.tone in {"whisper","soft"}:
                tag="whispers";gain=1-.18*power;stability-=.08*power
            elif voice.tone in {"tense","serious"} or acting.emotion in {"afraid","worried","surprised"}:
                tag="nervously" if acting.emotion in {"afraid","worried","surprised"} or voice.tone=="tense" else "serious"
                gain=1-.08*power;stability-=.12*power
            else:
                tag="serious";gain=1-.06*power
        elif voice.tone=="whisper":
            tag="whispers";pace*=1-.12*power;gain=1-.15*power
        elif acting.emotion=="amused" and acting.gesture=="laugh":tag="laughs"
        elif voice.tone=="excited":tag="excited"
        elif voice.tone=="serious":tag="serious"
        elif voice.tone=="curious" or acting.emotion=="curious":tag="curious"
        elif voice.tone=="soft":tag="softly"
        tags=phrase_tags(beats,natural=natural)
        if tag or tags:
            model=ELEVENLABS_EXPRESSIVE_MODEL
            if model in {"eleven_v4","eleven_v4_turbo","eleven_v3"}:
                stability=0.0 if stability<.25 else .5 if stability<.75 else 1.0
                style=0
            else:
                tag=None;tags=[]
    else:tags=[]
    if continuous and expressive and base.adapt_emotion and base.dramatic_intensity>0 and ELEVENLABS_EXPRESSIVE_MODEL in {"eleven_v4","eleven_v4_turbo","eleven_v3"}:
        # A podcast uses a stable synthesizer for each host instead of
        # alternating model timbres on neutral vs expressive utterances.
        model=ELEVENLABS_EXPRESSIVE_MODEL
        stability=0.0 if stability<.25 else .5 if stability<.75 else 1.0
        style=0
        # Punctuation already conveys routine questions/observations. Avoid
        # painting the same speaking direction over every ordinary sentence.
        if tag in {"serious","curious","softly"} and acting.intensity<.72:tag=None
    clamp = lambda n, lo, hi: round(max(lo, min(hi, n)), 3)
    return VoicePlan(voice_id=profile.settings.voice_id, model_id=model,
                     stability=clamp(stability, 0, 1), similarity_boost=base.similarity_boost,
                     style=clamp(style, 0, 1), speed=clamp(pace, 0.7, 1.2),
                     use_speaker_boost=base.use_speaker_boost if model not in {"eleven_v4","eleven_v4_turbo","eleven_v3"} else False,
                     delivery_tag=tag,phrase_tags=tags,output_gain=clamp(gain,.3,1))

def phrase_tags(beats,natural=False):
    """Translate validated sentence starts to the same expressive tag vocabulary."""
    mapping={"whisper":"whispers","tense":"nervously","serious":"serious","curious":"curious",
             "playful":"laughs","excited":"excited","soft":"softly","reassuring":"softly"}
    if natural: mapping.pop("playful",None)  # A playful tone is not a literal laugh.
    return [{"start_char":b.start_char,"tag":mapping[b.tone]} for b in beats[:2] if b.tone in mapping]
