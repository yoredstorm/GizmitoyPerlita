# Dirección creativa 1.4.0 · Camino a 2.0.0

## Qué cambia
- **Personajes:** seis rasgos cognitivos editables (firmeza, empatía, espíritu juguetón, apertura, competitividad, iniciativa), gustos y posturas. Se conservan la identidad, voz y preferencias personalizadas de versiones anteriores. Las fichas nuevas parten de diferencias creativas entre Gizmito y Perlita.
- **Dirección en vivo:** JEV selecciona entre intenciones admisibles según el contexto, las fichas, la relación y el ritmo. Responder, aclarar, conceder, reconciliar, recordar y hacer una transición se suman a las anteriores. El punto aprobado sigue siendo el límite de una adaptación; no se permite adelantar información ni inventar recuerdos. El guion fijo conserva la intención anotada.
- **Relación dinámica:** complicidad, confianza, rivalidad y tensión son indicadores creativos reconstructibles de los últimos parlamentos. No son emociones reales de los perros. Miedo en una escena de terror no es hostilidad hacia el hermano. El efecto de episodios pasados está limitado y no modifica la ficha editable; se excluye la tensión de largo plazo. En emisión con confirmación de reproducción, solo se computan turnos confirmados; la anticipación trabaja sobre una proyección sin guardar recuerdos.
- **Preproducción:** mapa orientativo por género y bloque (gancho, desarrollo, cierre), métricas de palabras y preguntas de cada participante, variedad de intenciones y advertencias locales. El ensayo es estructural: no pretende predecir la calidad semántica ni generar el audio. Las fichas empleadas se archivan con la pauta para que una nueva revisión de JEV evalúe el mismo contexto.
- **Retroalimentación editorial:** en el inspector de actuación selecciona una intervención del programa y valora su naturalidad, personalidad, repetición, humor, desacuerdo, respuesta o interrupción. Se guarda en SQLite, una valoración reemplazable por turno. Las sugerencias derivadas se usan con memoria activada, en programas de IA real del mismo género y a partir de episodios terminados. No hay entrenamiento de pesos ni se registran comentarios de espectadores como evidencia creativa.

## Cómo comprobar
1. Actualiza el contenedor con el código nuevo. Conserva el volumen SQLite existente.
2. En Personajes, revisa las nuevas fichas y ajusta sus preferencias.
3. Prepara un episodio real en modo podcast dialogado y revisa el mapa, las intenciones y el ensayo. Para decisiones adaptativas activa la conversación autónoma; el guion fijo conserva el texto aprobado.
4. Emite el episodio y observa los medidores ficticios. Marca una intervención buena (por ejemplo, Buen desacuerdo) y otra que quieras mejorar.
5. Finaliza el episodio. Prepara otro del mismo género con memoria entre episodios activada; comprueba el contexto aprendido. Si desactivas la memoria, no se recupera dicho aprendizaje.

## Alcance
No se agregan llamadas LLM por turno ni síntesis de voz para calcular estos indicadores. Hay más contexto compacto en las peticiones existentes. La aprobación editorial, la política de recuperación, la moderación de comentarios, la reserva de audio y la mezcla sonora se mantienen. No se integra OBS ni se modifica el render 3D.

Esta versión no certifica todavía la transmisión prolongada con proveedores reales. Las siguientes etapas incluyen un planificador narrativo por objetivos y continuidad multiescena, memoria consolidada con controles de contradicción, ensayos semánticos reproducibles, formatos configurables y certificación de sesiones reales de larga duración con telemetría de costos/latencia.
