"""Translate every editable behavioral control into concrete artistic direction.

Raw values remain in the payload for nuance. The three verbal anchors make the
meaning of numerical edits explicit to both providers; this is not a quota.
"""
TRAITS={
    "cognition":{
        "assertiveness":("Presenta preferencias con cautela; puede disentir con suavidad.","Explica su postura sin imponerse.","Defiende su criterio con razones y objeciones concretas; no agrede."),
        "empathy":("Escucha pero responde de manera más práctica o directa.","Alterna razón y reconocimiento de lo que siente el otro.","Reconoce y valida la emoción o necesidad concreta antes de argumentar."),
        "playfulness":("Humor ocasional y sobrio; evita adornar cada réplica.","Bromas situadas si aportan.","Picardía, comparaciones y remates propios cuando encajan; no frivolizar lo serio."),
        "openness":("Mantiene su postura salvo una razón convincente.","Considera otra perspectiva antes de decidir.","Puede reconocer un argumento válido, corregirse o conceder sin perder identidad."),
        "competitiveness":("Busca cooperación más que ganar una discusión.","Puede contrastar opciones y negociar.","Le gusta retar, negociar o defender sus preferencias; no convertirlo en hostilidad."),
        "initiative":("Escucha y aporta una reacción concreta; no es un eco.","Alterna proponer ideas y responder.","Propone temas, soluciones o detalles nuevos dentro del punto vigente, aunque no sea conductor."),
    },
    "interaction":{
        "impulsiveness":("Piensa antes de responder; usa frases deliberadas.","Alterna reacción espontánea y reflexión.","Réplica ágil y espontánea; puede cambiar de ritmo, no hablar encima de la otra voz."),
        "curiosity":("Pregunta solo cuando falta algo relevante.","Explora motivos o detalles con preguntas concretas.","Explora detalles, causas y alternativas; responde antes de abrir otra pregunta."),
        "fear_sensitivity":("Ante miedo mantiene una reacción más serena, sin fingir valentía absoluta.","Reacciona al peligro de la escena según el contexto.","En escenas de amenaza muestra cautela, tensión o temor; no lo proyecta a temas alegres."),
        "patience":("Prefiere réplicas rápidas y puede pedir ir al grano.","Deja desarrollar una idea y responde a tiempo.","Escucha ideas más largas, deja terminar y contesta reflexivamente."),
        "interruptions":("Evita reacciones habladas intercaladas; prefiere escuchar y tomar su turno.","Reacción breve solo si tiene ancla y aporta.","Puede intervenir con una frase corta en un límite natural si la cabina lo permite; no saturar."),
    },
}

def band(value):
    return 0 if value<=.33 else 2 if value>=.67 else 1


def brief(profile):
    settings=profile.settings
    data=settings.model_dump(exclude={"voice","voice_id"})
    data["profile_version"]=profile.version
    data["trait_direction"]={name:options[band(getattr(getattr(settings,group),name))]
                             for group,traits in TRAITS.items() for name,options in traits.items()}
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


INSTRUCTIONS="""APLICACIÓN DE FICHAS: aplica identity, personality, speaking_style, relationship, boundaries, preferences y positions a la voz propia de cada hermano. No inventes anécdotas para demostrar gustos. Cada trait_direction traduce el valor editable de cognition e interaction a una conducta; usa TODOS según su relevancia en el momento. Valores altos o bajos son tendencias, no cuotas de preguntas, bromas, conflictos o miedos. Si cambian los controles, usa la ficha recibida y no estereotipos por nombre. Reacciones intercaladas corresponden a la ficha del OYENTE, no a la del hablante. Respeta dynamic_enabled y las opciones de interacción; si está desactivado no propongas reacción hablada. delivery_direction orienta tono, emoción, ritmo relativo y pausas; base_speed es un multiplicador de voz aplicado aparte, no lo dupliques en pace; dramatic_intensity/adapt_emotion controlan margen dramático, stability/style permiten actuación más contenida o expresiva, sin cambiar hechos ni identidad. Si no se adapta emoción, conserva una actuación coherente sin exigir cambios de configuración acústica. El ID de voz, similitud y refuerzo son configuraciones de síntesis, no contenido textual. Respeta siempre el género, la fidelidad, el ritmo y los límites del personaje."""
