"""Idea and story workshop for the podcast studio.

Live mode asks DeepSeek for a family-safe premise and story, then JEV reviews
them. Demo mode returns explicit rehearsal templates and never pretends to be AI.
"""
from .models import IdeaDraft, IdeaRequest, StoryDraft, StoryRequest
from .profiles import default_profiles

DEMO_NOTE = (
    "ENSAYO TÉCNICO SIN IA: esta idea o historia es una plantilla local. "
    "Para inventar con DeepSeek y revisar con JEV, usa IA real."
)

DEMO_IDEAS = {
    "storytelling": IdeaDraft(
        title="El mapa que olía a lluvia",
        premise="Gizmito encuentra en la mochila de la moto un mapa dibujado a mano. Perlita cree que es un tesoro; él teme perderse. Recorren pistas del barrio, se contradicen con cariño y descubren que el tesoro es un picnic escondido por papá.",
        genre="storytelling", source_kind="story", source_mode="podcast",
    ),
    "horror": IdeaDraft(
        title="La caja del desván",
        premise="Perlita encuentra una caja con dibujos en el desván. Gizmito no quiere abrirla de noche. Escuchan un ruido suave, se protegen y descubren que era el viento entre las tejas.",
        genre="horror", source_kind="story", source_mode="podcast",
    ),
    "comedy": IdeaDraft(
        title="El calcetín detective",
        premise="Desaparece un calcetín de Perlita. Ella acusa a la lavadora; Gizmito organiza una investigación seria que termina con el calcetín en la oreja de un peluche.",
        genre="comedy", source_kind="story", source_mode="podcast",
    ),
    "casual": IdeaDraft(
        title="El primer charco después de la lluvia",
        premise="Después de llover, Gizmito quiere oler el patio con calma y Perlita quiere saltar el charco más grande. Conversan sobre esperar, jugar y volver a casa secos.",
        genre="casual", source_kind="topic", source_mode="podcast",
    ),
    "debate": IdeaDraft(
        title="¿Se comparte la manta?",
        premise="Hace frío en el sofá y solo hay una manta. Gizmito propone turnos; Perlita quiere quedársela. Debaten con cariño y buscan una regla justa para los dos.",
        genre="debate", source_kind="topic", source_mode="podcast",
    ),
    "audience": IdeaDraft(
        title="Preguntas del parque",
        premise="Los hermanos abren el programa a preguntas imaginarias de oyentes sobre paseos, olores y cómo cuidarse al volver a casa. Responden juntos, sin inventar datos de personas reales.",
        genre="audience", source_kind="topic", source_mode="podcast",
    ),
}

DEMO_STORIES = {
    "El mapa que olía a lluvia": (
        "Un sábado, Gizmito sacó de la mochila de la moto un papel doblado con cruces y flechas. "
        "Olía un poco a lluvia y a cuero. Perlita dijo que era un mapa del tesoro y quiso salir ya. "
        "Gizmito temía perderse, así que propuso mirar primero las pistas sin alejarse demasiado.\n\n"
        "En el parque reconocieron la banca de siempre. Debajo había una piedrita pintada de azul. "
        "Más adelante, un árbol tenía una cinta del mismo color. Perlita corría de una pista a otra; "
        "Gizmito olía el suelo y pedía no saltarse ninguna señal.\n\n"
        "Junto a la reja encontraron una caja de galletas con una nota sencilla: para cuando vuelvan juntos. "
        "Entonces entendieron que papá había dibujado el mapa para que recorrieran el camino de casa, "
        "no para una aventura peligrosa. Compartieron las galletas, se rieron del susto y regresaron despacio."
    ),
}


def demo_idea(req: IdeaRequest) -> IdeaDraft:
    genre = req.genre or "storytelling"
    idea = DEMO_IDEAS.get(genre, DEMO_IDEAS["storytelling"])
    if req.hint:
        premise = (req.hint.strip() + " " + idea.premise)[:1600]
        return idea.model_copy(update={"premise": premise})
    return idea


def demo_story(req: StoryRequest) -> StoryDraft:
    known = DEMO_STORIES.get(req.title)
    if known:
        return StoryDraft(title=req.title, guide=known)
    guide = (
        f"{req.premise.strip()}\n\n"
        "Gizmito observa con calma y pide no adelantarse. Perlita propone una idea traviesa y pregunta qué pasaría si se atreven un poco más. "
        "Los hermanos recorren el problema juntos, se contradicen con cariño y encuentran una salida familiar, sin peligros reales ni datos inventados de personas.\n\n"
        "Al final vuelven a casa, se cuentan lo aprendido y dejan una pregunta amable para quien los escucha."
    )
    return StoryDraft(title=req.title, guide=guide)


def profile_brief(profiles=None):
    return {
        name: profile.settings.model_dump(exclude={"voice", "voice_id"})
        for name, profile in (profiles or default_profiles()).items()
    }


async def propose_idea(req: IdeaRequest, profiles=None):
    from . import progress
    if req.mode != "live":
        progress.report("demo","Preparando una idea de demostración")
        idea = demo_idea(req)
        return {**idea.model_dump(), "review": "demo", "review_note": DEMO_NOTE, "provider": "demo"}
    from . import providers
    idea = await providers.generate_idea(req, profile_brief(profiles))
    review, note = await providers.review_family_text(
        "idea",
        {"title": idea.title, "premise": idea.premise, "genre": idea.genre},
    )
    return {**idea.model_dump(), "review": review, "review_note": note, "provider": "novita"}


async def write_story(req: StoryRequest, profiles=None):
    from . import progress
    if req.mode != "live":
        progress.report("demo","Preparando una historia de demostración")
        story = demo_story(req)
        return {**story.model_dump(), "review": "demo", "review_note": DEMO_NOTE, "provider": "demo"}
    from . import providers
    story = await providers.generate_story(req, profile_brief(profiles))
    review, note = await providers.review_family_text(
        "historia",
        {"title": story.title, "guide": story.guide, "genre": req.genre, "premise": req.premise},
    )
    return {**story.model_dump(), "review": review, "review_note": note, "provider": "novita"}
