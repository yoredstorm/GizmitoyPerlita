# Estudio libre · 1.8.0

El problema de un podcast autónomo que sigue sonando leído puede estar en la arquitectura: generar una réplica bajo la obligación de reformular cada línea aprobada estimula un punto de vista ya escrito, un tamaño de intervención parecido y un intercambio demasiado ordenado.

## Nueva modalidad

Crea un **nuevo episodio** en **IA real → Podcast dialogado → Estudio libre → Ágil (4 réplicas por bloque)**. Elige *Extendido* si necesitas más espacio para escucha, y *Expresiva* o *Clásica* según las voces. Las configuraciones guardadas no se migran automáticamente: el modo autónomo anterior y el guion fijo siguen disponibles. No se modifica la ficha de ninguno de los hermanos.

La pauta editorial se separa en:

- **Agenda / punto:** hechos, pistas o ideas que se deben comunicar, no redacción.
- **Agenda / escucha:** ocasión para una pregunta, breve reacción, respuesta o desacuerdo. No tiene un hecho nuevo obligatorio.
- **Texto de respaldo:** intervención completa revisada que solo se usa en contingencia.

El operador ve y puede editar ambos. JEV revisa agenda y respaldo antes de aprobar; identifica omisiones, cambios de perspectiva y spoilers. Cada punto mantiene su posición, y los turnos de escucha no pueden contener información esencial exclusiva del respaldo. La fuente y los puntos posteriores no se envían al escritor en directo. El orden editorial y el hablante reservado de cada posición se mantienen; todavía no es un sistema de turnos ilimitados ni de habla simultánea.

Al producir el siguiente momento, un director contextual local propone intención y opciones según fichas y contexto; DeepSeek elige cómo responder, puede declarar otra intención válida y emplea una réplica de pocas palabras si corresponde. JEV revisa esa réplica en la misma única consulta de revisión, sobre la agenda y el diálogo precedente. Se elimina la consulta de decisión JEV por cada turno editorial ordinario de Estudio libre; los comentarios siguen pasando por moderación JEV. Una omisión de reacción intercalada no causa un reintento artificial; sí se conservan las validaciones de ancla literal, seguridad y contradicciones de personalidad. Si la generación o revisión falla, o la reserva es demasiado baja, se mantiene exactamente el respaldo aprobado. Los contadores de progreso distinguen las intervenciones libres de las de respaldo.

El escritor recibe un prompt específico, menos redundante, que elimina la exigencia de parafrasear una línea. No se añade una lista fija de muletillas ni una probabilidad arbitraria de tartamudear. El inspector muestra la agenda, la fuente del texto, emoción, duración, pausa e intención.

## Audio

En Estudio libre, la cadencia canónica depende de lo realmente pronunciado: reacciones cortas, preguntas y desarrollos no tienen la misma pausa. Se conserva suspense donde corresponde. Tanto la voz principal como su reacción breve usan el mismo modelo expresivo configurado cuando la actuación expresiva y su adaptación están activadas; evita cambiar de sintetizador entre frases normales y expresivas. Esto puede cambiar consumo relativo de ElevenLabs frente al modo anterior. Los tags rutinarios de curiosidad o seriedad se omiten si la intensidad no los justifica; la identidad, las voces y sus controles siguen siendo los configurados.

En el reproductor web, al terminar una escena en Estudio libre con reserva activa, se pide el siguiente turno inmediatamente y se prepara la voz durante la pausa prevista. Solo se espera el tiempo que aún falte; si el servidor tarda más, no se añade otra pausa completa. Se conserva el chequeo de audio preparado, no se reproduce voz antes de finalizar la escena anterior y no se altera lo que se declara emitido. El exportador y la emisión del servidor usan las pausas canónicas del turno; la optimización de espera de transporte es específica del reproductor web.

## Validación recomendada

1. Prepara un episodio nuevo de 4–6 posiciones por bloque.
2. Reproduce en modo IA real con audio y reserva precargada. No cambies todas las barras simultáneamente: deja las fichas ya ajustadas.
3. Escucha sin mirar personajes: ¿el otro responde a lo que acaba de oír?, ¿hay réplicas cortas donde encajan?, ¿la conversación tiene continuidad?, ¿la voz se mantiene estable?
4. Comprueba el inspector y contador de respaldo. Si sube el respaldo, revisar la reserva, tiempos de generación o revisión, ya que se estaría escuchando el texto aprobado en lugar de la conversación libre.
5. Compara el MP3 limpio con el directo. Si solo el directo tiene huecos, revisar transporte/reserva; si ambos suenan leídos, revisar contenido/actuación.

Las pruebas automatizadas usan respuestas de proveedor simuladas. No acreditan que ElevenLabs o DeepSeek suenen humanos en una emisión real; la prueba auditiva del operador es necesaria.
