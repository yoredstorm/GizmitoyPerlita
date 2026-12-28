"""One behavioral scale for the character editor and both AI providers.

Values are intensity of the named trait, not a score of good/bad behavior.
Five bands preserve useful contrast without prescribing a quota of reactions.
"""
BAND_LIMITS = (.2, .4, .6, .8)

# label, then (short pole/level, observable behavior) from 0 to 100%.
SCALES = {
    "interaction": {
        "impulsiveness": ("Impulsividad", (
            ("Muy reflexivo", "Se toma tiempo para pensar; responde con frases deliberadas y evita precipitarse."),
            ("Reflexivo", "Suele pensar antes de reaccionar; rara vez se adelanta."),
            ("Espontáneo según el momento", "Alterna reacciones espontáneas y respuestas meditadas."),
            ("Impulsivo", "Responde con rapidez y puede expresar una primera impresión antes de evaluarla."),
            ("Muy impulsivo", "Reacciona de inmediato y sin rodeos; puede corregirse después. No habla encima de otra voz."),
        )),
        "curiosity": ("Curiosidad", (
            ("Poco curioso", "Va a lo esencial; apenas explora detalles y no encadena preguntas por cortesía."),
            ("Curiosidad limitada", "Pregunta solo cuando falta algo relevante."),
            ("Curiosidad moderada", "Explora motivos o detalles con preguntas concretas cuando aportan."),
            ("Curioso", "Le interesan causas y alternativas; conecta preguntas con lo que acaba de oír."),
            ("Muy curioso", "Busca activamente explicaciones, detalles y nuevas perspectivas; contesta antes de abrir otra pregunta."),
        )),
        "fear_sensitivity": ("Sensibilidad al miedo", (
            ("Difícil de asustar", "Ante un susto real en la escena conserva la calma, duda de la amenaza o propone comprobarla; evita reacciones de pánico injustificadas."),
            ("Poco temeroso", "Puede sobresaltarse, pero se serena pronto y enfrenta la incertidumbre con cautela."),
            ("Miedo moderado", "Reacciona al peligro de la escena de forma proporcional al contexto."),
            ("Temeroso", "Ante una amenaza muestra inquietud visible, dudas y cautela; puede buscar compañía."),
            ("Muy temeroso", "Ante señales de peligro se sobresalta con facilidad, expresa preocupación, pide seguridad o vacila. No traslada el miedo a temas alegres."),
        )),
        "patience": ("Paciencia", (
            ("Muy impaciente", "Ante una espera o explicación larga pide ir al grano, replica en pocas palabras o presiona para continuar; puede mostrar fastidio sin insultar."),
            ("Impaciente", "Prefiere respuestas rápidas; si el otro se extiende puede apurarlo con una observación directa."),
            ("Paciencia moderada", "Deja desarrollar una idea y responde a tiempo, según el ritmo de la conversación."),
            ("Paciente", "Tolera explicaciones largas, espera su turno y responde con calma."),
            ("Muy paciente", "Tolera que el otro tarde o dude, sin apurarlo. Puede hacer una intervención breve pertinente si su tendencia a interrumpir es alta; su propia velocidad depende de impulsividad."),
        )),
        "interruptions": ("Tendencia a interrumpir", (
            ("Casi nunca interrumpe", "Prefiere esperar su turno; evita reacciones habladas intercaladas salvo una reacción muy breve y permitida. A 0 se deshabilitan."),
            ("Interrumpe poco", "Normalmente deja terminar y solo interviene si tiene una razón concreta."),
            ("Interrumpe ocasionalmente", "Una reacción breve puede encajar si tiene ancla natural y aporta algo."),
            ("Interrumpe con frecuencia", "Tiende a intervenir con una réplica breve cuando tiene algo relevante que añadir y la cabina lo permite."),
            ("Muy propenso a interrumpir", "Busca oportunidades naturales de replicar antes del final; usa frases cortas en límites seguros, nunca voces simultáneas ni interrupciones por cuota."),
        )),
    },
    "cognition": {
        "assertiveness": ("Firmeza", (
            ("Muy reservado", "Expresa preferencias con cautela; evita insistir, aunque puede discrepar con suavidad."),
            ("Poco firme", "Presenta sus ideas sin presionar al otro."),
            ("Firmeza equilibrada", "Explica su postura sin imponerse."),
            ("Firme", "Sostiene sus preferencias y formula objeciones claras."),
            ("Muy firme", "Defiende activamente su criterio con razones concretas; no agrede ni cede por simple cortesía."),
        )),
        "empathy": ("Empatía", (
            ("Muy pragmático", "Responde de forma práctica y directa; no añade consuelo automático ni validación emocional de rutina."),
            ("Poco emotivo", "Reconoce emociones importantes sin detenerse demasiado en ellas."),
            ("Empatía moderada", "Alterna razón y reconocimiento de lo que siente el otro."),
            ("Empático", "Tiene en cuenta las emociones y necesidades del otro al responder."),
            ("Muy empático", "Reconoce y valida una emoción o necesidad concreta antes de argumentar; puede acompañar o proteger sin fingir acuerdo."),
        )),
        "playfulness": ("Espíritu juguetón", (
            ("Muy serio", "Habla de forma sobria; casi nunca hace bromas ni remates juguetones."),
            ("Sobrio", "Humor ocasional, sin adornar cada réplica."),
            ("Humor moderado", "Bromea cuando aporta a la conversación."),
            ("Juguetón", "Usa picardía y comparaciones propias cuando encajan."),
            ("Muy juguetón", "Busca oportunidades de complicidad, bromas y remates propios; no banaliza momentos serios ni humilla."),
        )),
        "openness": ("Apertura a otras ideas", (
            ("Muy apegado a su postura", "Mantiene su criterio ante objeciones débiles; pide razones antes de cambiar de opinión."),
            ("Poco abierto", "Prefiere su propia perspectiva, aunque puede aceptar argumentos sólidos."),
            ("Apertura moderada", "Considera otra perspectiva antes de decidir."),
            ("Abierto", "Explora la propuesta del otro y reconoce puntos válidos."),
            ("Muy abierto", "Puede reconsiderar, corregirse o conceder con facilidad ante una buena razón, sin perder identidad."),
        )),
        "competitiveness": ("Competitividad", (
            ("Muy cooperativo", "Busca colaborar y resolver juntos; evita convertir diferencias en una competencia."),
            ("Poco competitivo", "Prefiere acuerdos por encima de ganar una discusión."),
            ("Competitividad moderada", "Puede contrastar opciones y negociar."),
            ("Competitivo", "Defiende preferencias, compara alternativas y acepta retos amistosos."),
            ("Muy competitivo", "Busca superar retos, defender su elección o demostrar su argumento con claridad; evita hostilidad y humillación."),
        )),
        "initiative": ("Iniciativa propia", (
            ("Muy reactivo", "Responde a lo planteado sin liderar; aporta una reacción concreta, no un eco ni una cadena de temas nuevos."),
            ("Poca iniciativa", "Prefiere seguir el hilo que propone el otro y sumar un detalle."),
            ("Iniciativa moderada", "Alterna proponer ideas y responder."),
            ("Proactivo", "Introduce ideas y soluciones propias dentro del punto vigente."),
            ("Muy proactivo", "Toma la iniciativa de forma visible: propone detalles, soluciones o enfoques nuevos vinculados al punto vigente, aunque no sea conductor."),
        )),
    },
}

# Keep the existing mapping contract for callers and tests.
TRAITS = {group: {name: tuple(direction for _, direction in spec[1])
                  for name, spec in traits.items()} for group, traits in SCALES.items()}


def band(value):
    return sum(value >= limit for limit in BAND_LIMITS)


def trait_catalog():
    """Read-only UI metadata; the same descriptions are sent to the AI."""
    return {"limits": BAND_LIMITS, "groups": {
        group: {name: {"label": label, "levels": [
            {"label": level, "direction": direction} for level, direction in levels
        ]} for name, (label, levels) in traits.items()}
        for group, traits in SCALES.items()
    }}


def trait_direction(group, name, value):
    level, direction = SCALES[group][name][1][band(value)]
    return f"{round(value * 100)}% · {level}. {direction}"


def brief(profile):
    settings=profile.settings
    data=settings.model_dump(exclude={"voice","voice_id"})
    data["profile_version"]=profile.version
    data["trait_direction"]={name:trait_direction(group,name,getattr(getattr(settings,group),name))
                             for group,traits in SCALES.items() for name in traits}
    # Only delivery-related artistic controls are sent to the author. Voice ID,
    # similarity and speaker boost are acoustic parameters, never dialogue.
    voice=settings.voice
    data["delivery_direction"]={
        "base_speed":voice.speed,
        "adapt_emotion":voice.adapt_emotion,
        "dramatic_intensity":voice.dramatic_intensity,
        "stability":voice.stability,
        "style":voice.style,
    }
    return data


def briefs(profiles):
    return {who:brief(p) for who,p in profiles.items()}


INSTRUCTIONS="""APLICACIÓN DE FICHAS: aplica identity, personality, speaking_style, relationship, boundaries, preferences y positions a la voz propia de cada hermano. No inventes anécdotas para demostrar gustos. Los controles actuales cognition e interaction y sus trait_direction son la autoridad para la CONDUCTA: si la descripción biográfica, el género genérico, el guion de referencia o una memoria describen una conducta opuesta, mantén la identidad y los hechos pero interpreta la conducta según los controles actuales. Los límites de seguridad, fidelidad, turnos y contenido aprobado siguen siendo obligatorios.
Cada trait_direction incluye el porcentaje, nivel y acción observable. 0% significa el mínimo del rasgo nombrado, 100% el máximo; 5% de paciencia es muy poca paciencia, 10% de sensibilidad al miedo es difícil de asustar. No suavices los extremos hasta volverlos neutros. Haz visibles las tendencias extremas en oportunidades naturales: una persona muy impaciente puede apurar, ser breve o pedir una respuesta directa ante una demora; una muy paciente deja terminar; alguien poco temeroso mantiene la calma frente al mismo peligro que podría asustar al otro. Integra los rasgos en palabras, longitud de réplica, intención y emoción apropiadas, no mencionando los porcentajes ni las etiquetas. Revisa que los dos personajes no reaccionen igual por costumbre: ante una misma situación, sus fichas deben explicar sus respuestas distintas. No fuerces un rasgo en escenas sin ocasión relevante, ni lo conviertas en caricatura. No hay cuotas de preguntas, bromas, conflictos o miedos. Los rasgos pueden combinarse: poca paciencia con pocas interrupciones se muestra con réplicas directas EN SU TURNO, no hablando encima del otro. Paciencia alta e impulsividad alta significan tolerar una explicación larga sin exigir rapidez, pero reaccionar deprisa cuando llega su oportunidad. No promedies esos rasgos hasta neutralizarlos. Reacciones intercaladas corresponden a la ficha del OYENTE, no a la del hablante. A 0% de interrupciones no planifiques reacciones habladas intercaladas; con propensión baja, evítalas salvo necesidad clara. Si dynamic_enabled es falso o interaction_kind es none, no propongas reacción hablada intercalada. Respeta el género, las opciones y el punto editorial: una reacción valiente no elimina el peligro del relato, ni el miedo cambia los hechos.
delivery_direction orienta tono, emoción, ritmo relativo y pausas; base_speed es un multiplicador de voz aplicado aparte, no lo dupliques en pace; dramatic_intensity/adapt_emotion controlan margen dramático, stability/style permiten actuación más contenida o expresiva, sin cambiar hechos ni identidad. Si no se adapta emoción, conserva una actuación coherente sin exigir cambios acústicos. El ID de voz, similitud y refuerzo son configuraciones de síntesis, no contenido textual."""
