# Diseño del estudio · v0.8.2

## Presentadores y versiones

Las fichas son editables desde **Personajes**. Las iniciales están definidas en `app/profiles.py`; SQLite conserva los cambios. Cada ficha contiene identidad, personalidad, estilo de hablar, relación, límites, identificador de voz y ajustes de síntesis. Las características de Perlita son una propuesta artística ajustable.

Al preparar cada turno, el director toma una instantánea de las dos fichas vigentes. La versión del hablante y el plan de voz se guardan en el evento. El control de versiones evita que una ficha abierta en otra pestaña sobreescriba silenciosamente cambios recientes.

## Director del programa

1. Bienvenida.
2. Narración o réplica según la guía y los últimos turnos.
3. Evaluación de comentarios por JEV cuando no hay una interrupción activa.
4. Dos intervenciones por comentario aceptado, una de cada personaje.
5. Retorno al mismo apartado y periodo de espera antes de otro comentario.
6. Cierre cuando se recorre la totalidad de apartados.

La alternancia, la posición de la guía y el cierre los controla el backend. El comentario aceptado no consume el contador de apartados. Se guarda un punto de recuperación tras cada turno y tras cada mensaje recibido.

## Relato secuencial (v0.4.1)

La modalidad `source_mode` distingue pauta libre (`guide`), lectura del texto (`story_read`) y adaptación oral revisada (`story_adapt`). `narrator` fija el narrador de la historia. El género no modifica por sí solo la modalidad.

En los modos de relato, `app/story.py` crea una secuencia reproducible de fragmentos de hasta 490 caracteres y guarda sus posiciones relativas al texto original persistido. El director impone una narración por fragmento, independientemente de la selección de estilo de JEV. La introducción, los comentarios y el cierre no incrementan el cursor. El narrador puede cambiar únicamente durante las dos respuestas al público: primero contesta el copiloto y luego el narrador. Las voces pueden reaccionar conforme al contrato de escenas. Las interrupciones habladas se deshabilitan en el último fragmento.

La lectura impone el texto original incluso si el LLM genera una paráfrasis; DeepSeek aporta las señales de actuación y JEV dirige las interacciones. En adaptación, DeepSeek solo recibe el fragmento actual y la conversación anterior; JEV realiza una revisión conservadora adicional de la fuente y la reformulación. Una revisión no afirmativa o no disponible impone el original y evita reutilizar una reacción sobre una frase cambiada. La revisión es probabilística. El texto y la posición se confirman con el checkpoint, no al preparar; se valida la posición antes de publicar cada borrador. JEV y Novita pueden degradarse a lectura si fallan durante la narración, sin responder comentarios sin moderación.

El contrato 1.3 añade `story` y un progreso de fuente. En modo demostración la adaptación se representa explícitamente como una lectura del original. Los episodios anteriores no se reinterpretan.

## Memoria

Se usa un identificador de simulación derivado del nombre con normalización Unicode, mayúsculas/minúsculas y espacios; no es una identidad verificada. En plataformas reales habrá que utilizar sus IDs estables.

Cada respuesta aceptada guarda el personaje, nombre del espectador, texto del comentario, respuesta, episodio y fecha. La transacción de guardado del episodio incluye la memoria del turno. El sistema recupera hasta cuatro respuestas previas del hablante y dos del compañero, excluyendo el comentario actual. El LLM recibe una distinción explícita entre un recuerdo propio, un recuerdo del compañero y un usuario nuevo. Esa memoria sirve para reconocer a quien vuelve y contestar el comentario actual; no se recita el historial salvo que el comentario pida recordar (`asks_to_recall`).

La demo y el modo IA real tienen espacios de memoria separados. Desde Audiencia se puede olvidar un recuerdo concreto (`episode_id` + `turn_index`) o a un espectador completo. Las transcripciones no se eliminan con esta acción.

## Síntesis y reproducción

Se construye un `voice_plan` inmutable por turno a partir de la ficha del hablante y de sus señales de voz/actuación. La velocidad base se combina con `pace` y se limita a 0,7–1,2. Si la adaptación está activa, se ajustan suavemente estabilidad y estilo con la emoción y la intensidad. La similitud de voz y el refuerzo se conservan de la ficha.

La API de ElevenLabs devuelve MP3 y dos alineamientos posibles (texto original y normalizado) con tiempos de inicio y fin de cada carácter. El backend valida y guarda el audio, expone los tiempos en un endpoint independiente y añade metadatos al turno. El reproductor espera el fin del audio o de la escena y la pausa prevista antes de iniciar otro turno; la superposición solo ocurre dentro de una escena dinámica planificada. En caso de error, detiene el modo automático y conserva el texto. La reproducción de un audio existente no llama al proveedor.

Las pruebas de voces consumen créditos. La ausencia de clave y los errores de plan o permisos de ElevenLabs se muestran al operador.

## Búfer de anticipación

En los modos no editoriales, el cliente automático solicita `POST /api/episodes/{id}/prepare` después de confirmar una intervención, en paralelo con la síntesis y reproducción de su audio. El director conserva un solo borrador futuro con decisión, texto, plan de voz, versiones de fichas, audio y alineamientos disponibles. El índice esperado evita solicitudes duplicadas. Los bloqueos del director y los de audio por intervención son independientes; el semáforo limita a dos síntesis simultáneas por episodio.

Preparar no publica el evento, no avanza el apartado ni confirma recuerdos. El siguiente `step` valida el borrador, promueve audio y texto y guarda el avance y la memoria en una única transacción. Una nueva ejecución puede recuperar el borrador. Si falla la síntesis futura, se conserva el texto y se reintenta al llegar al turno. Los cambios de ficha o la eliminación de memoria relacionada pueden invalidarlo.

Los comentarios recibidos durante la preparación quedan en cola para el siguiente turno elegible. Pausar o desactivar anticipación no elimina lo ya preparado. La transición de un turno principal al siguiente no superpone voces: espera el final de la escena actual y su pausa expresiva. La superposición dentro de la escena se controla explícitamente. Las métricas de pausa real se mantienen durante la sesión de reproducción y se incluyen al exportar JSON. La anticipación puede generar una intervención no emitida si el operador abandona un episodio.

## Escenas dinámicas y audio multicanal

La unidad de decisión continúa siendo el turno principal, con una interacción opcional del oyente. No se crea un turno de guía adicional para cada exclamación. Las opciones disponibles se calculan a partir de los cinco controles de personalidad, el género y la interacción anterior; JEV elige entre ellas en la misma petición de decisión. El director excluye bienvenida, cierre y respuestas de chat, limita a un máximo de una intervención dinámica cada dos turnos y reduce el período de espera entre comentarios en el género audiencia. La demo ensaya una interacción cada tres turnos y alterna el oyente.

DeepSeek propone `listener_cue` separado del texto principal y un ancla textual exacta. La reacción solo puede aludir a lo escuchado antes del ancla. El director valida que exista un límite de frase intermedio y que la reacción tenga una longitud acotada. Si falta una frase adecuada, no ejecuta la interrupción. Las marcas de tiempo se cotejan con el texto original; si no corresponden no se adivina un punto de corte audible.

En una escena dinámica, los eventos temporales incluyen `kind`, `character`, `start_ms`, `end_ms`, `channel`, `source_start_ms`, `gain`, emoción y gesto. Todos los tiempos se expresan en milisegundos relativos al inicio de la escena. La pista principal y la del oyente tienen sus propios MP3 y alineamientos. El evento `resume` reutiliza un desplazamiento exacto sobre la pista principal. Las réplicas habladas nuevas ceden el turno: el narrador se detiene en el ancla, el oyente habla solo y la narración continúa. Las escenas antiguas con solape siguen reproduciéndose; el reproductor baja al narrador casi a silencio mientras habla el oyente. Las pausas de suspenso duran 900 ms en terror y 550 ms en otros géneros habilitados. La escena no añade música ni ambiente automático.

Web Audio agenda los segmentos sobre un reloj compartido, cede el turno con un fundido de unos 170 ms y retoma la narración con una entrada suave. Los tramos contiguos del mismo canal no vuelven a silencio en el empalme. Pausar conserva la posición lógica; reanudar reconstruye los segmentos restantes sin nueva síntesis. La UI representa ambos canales y las señales no verbales; el JSON contiene el plan completo para el futuro sistema 3D. La pausa real entre escenas incluye carga, preparación y pausa expresiva posterior.

La síntesis de ambas pistas comparte el semáforo de dos solicitudes concurrentes por episodio, incluyendo prefetch. La reacción puede consumir créditos adicionales, y es posible pagar una reacción si el turno acaba descartado o su anclaje resulta inválido. Un fallo de la pista del oyente degrada a la voz principal y una señal no verbal disponible. La escena anticipada guarda ambas pistas y se promueve en una única transacción. Los comentarios tardíos se mantienen en cola y la memoria conserva su semántica previa.

## Estado persistente

SQLite guarda las fichas, puntos de recuperación de episodios, respuestas de audiencia, el borrador anticipado y audio asociado a cada turno. La aplicación utiliza un solo proceso. El volumen Docker debe conservarse. No se utiliza infraestructura ni recursos de OMNIO o ZENT.

## Eventos 1.2

- `speaker` / `listener_character`: hablante y oyente.
- `dialogue.text`: texto hablado, sin acotaciones.
- `dialogue.voice`, `dialogue.performance`, `dialogue.listener`, `dialogue.camera`: actuación.
- `decision`: motor y acción.
- `character_profile_version`: ficha vigente al generar.
- `voice_plan`: modelo e identificador de voz y los ajustes efectivos para ElevenLabs.
- `audience_recall`: identidad simulada y conteos históricos por presentador.
- `audio`: referencia, duración, marcas de tiempo, tamaño y latencia del MP3; `null` hasta que se sintetiza.
- `genre`, `interaction`, `timeline` y `timeline_duration_ms`: escena dinámica, voz del oyente, estado de preparación/degradación y segmentos temporales. Se conserva el contrato 1.1 para episodios clásicos.

Los eventos son abstractos y versionados. Los visemas y clips de movimiento se mapearán a las capacidades del rig cuadrúpedo de los modelos.

## Siguiente evolución

1. Evaluación de naturalidad con 30 minutos de programa y pruebas de latencia de audio.
2. Streaming incremental de audio, visemas alineados a ambas pistas y evaluación de modelos de voz de baja latencia. Afinar frecuencia, género y controles de dirección con sesiones prolongadas.
3. Modelos de ForgeGUI/Blender, rigging cuadrúpedo y render Three.js.
4. Cámaras, OBS, chat real, identidad verificada por plataforma, moderación y controles de gastos.


## Preproducción editorial v0.5

`planner` construye bloques cronológicos del soporte (o tres ejes para un tema sin soporte), solicita a Novita un `PlanDraft` estructurado y valida localmente cantidad, orden y participación de ambos. JEV revisa fidelidad y afirmaciones no respaldadas. El operador puede editar, regenerar y aprobar la revisión persistida de `EditorialPlan`; una advertencia requiere confirmación explícita. No existe búsqueda de fuentes actualizadas: para temas de actualidad el guion diferencia contexto estable de hechos que requieren respaldo. La revisión del LLM no garantiza exactitud factual.

Durante la emisión en guion fijo, el cursor compuesto (bloque, línea) identifica cada intervención aprobada. El director crea `Dialogue` a partir de la línea, preserva texto y hablante, y confirma el progreso únicamente al publicarla. El seguimiento de chat no modifica el cursor; los turnos de chat se generan en vivo. La preparación anticipada utiliza el mismo mecanismo de persistencia, validando la revisión, posición, texto y hablante antes de publicar. El contrato 1.4 añade la referencia del guion y los metadatos vocales. El productor no adelanta las futuras líneas a las respuestas del público.

`VoicePlan` incorpora etiqueta segura de dirección vocal y ganancia. La actuación expresiva elige Eleven v4 en estados vocales apropiados, reduce la velocidad en terror y adapta el volumen de reproducción; los parámetros excluidos por el modelo no se envían. `speech` antepone la etiqueta al texto solo en modelos compatibles y elimina ese prefijo de las marcas de tiempo cuando coincide exactamente, manteniendo los tiempos absolutos. Las fichas conservan sus propios IDs; la migración de los IDs de fábrica anteriores no altera otras configuraciones ni los audios guardados.


### Control de naturalidad (v0.5.1)

El productor editorial reparte hechos y pistas entre ambos personajes, pide réplicas específicas y funciones conversacionales distintas, y evita relleno o respuestas mecánicas. Antes de persistir un plan real, `quality_issues` normaliza acentos, signos y mayúsculas, identifica fórmulas de relleno conocidas y compara intervenciones completas para detectar duplicación literal o casi idéntica. Este control determinista no mide relevancia semántica; JEV añade una decisión independiente de naturalidad en la misma consulta de revisión de fidelidad. Un rechazo local en generación permite una sola corrección con los bloques y personajes afectados; si persiste, devuelve error. También se valida al editar y aprobar guiones reales. Las advertencias semánticas de JEV requieren revisión del operador. Los episodios ya aprobados no se alteran retroactivamente.

El navegador espera la configuración antes de habilitar la preparación. Si las dos claves LLM están presentes, comienza en modo IA real. Sin ellas, el ensayo técnico se identifica explícitamente; todas sus réplicas proceden de reglas y extractos, no de DeepSeek. Rehacer una pauta de demo con IA abre un episodio nuevo con los campos originales, sin gastar créditos hasta que el operador confirme la preparación.

### Protocolo editorial resiliente (v0.5.2)

`editorial_wire` decodifica el JSON compacto de Novita (resumen y lista ordenada de bloques con los parlamentos lead/cohost). El servidor reconstruye fases, índices de fuente y personajes, valida cantidad y contenido, normaliza metadatos opcionales de actuación y descarta anclas de reacción inválidas. No recorta ni inventa parlamentos. Los errores de formato se distinguen de errores HTTP y de naturalidad; el diagnóstico y logs omiten la respuesta cruda, credenciales y material de referencia. Hay un intento normal, una corrección dirigida (se omite si el proveedor indica fin por límite de tokens), y para respuestas estructuralmente inválidas de más de tres bloques, recuperación por lotes de hasta tres bloques, con un máximo de tres lotes. El lote posterior recibe la cola del diálogo previo. Se valida el resultado completo y solo después se revisa con JEV y persiste. No se llama a ElevenLabs durante preproducción ni se cambia a ensayo local ante errores. Los tokens de intentos anteriores y recuperación se acumulan en las métricas del plan exitoso. Los turnos 1.4 y el esquema de almacenamiento no cambian.


### Ritmo y lotes adaptativos (v0.6.0)

El ritmo define el número de líneas por bloque de desarrollo: clásico (2), ágil (4), extendido (6). La apertura y el cierre mantienen dos líneas. Las fichas de personaje y el género orientan el texto, la actuación, pausas y las reacciones opcionales. El formato compacto admite `exchanges` como pares alternados; el cursor y progreso cuentan las líneas efectivas del guion. Los episodios almacenados sin ritmo conservan el modo clásico. Las réplicas tienen ancla textual exacta; en emisión ágil/extendida, el director selecciona una reacción permitida sin pedir una decisión remota en cada diálogo ya revisado. Se mantiene JEV para revisión editorial y decisiones sobre chat, junto con la anticipación y persistencia del turno.

El estimador fija un presupuesto entre 16.000 y 24.000 tokens y agrupa material extenso o muchas réplicas antes de solicitar la generación. El tamaño del lote limita tanto bloques como líneas; un límite de longitud divide el lote de nuevo. Los reintentos de corrección están acotados a diez llamadas de generación por preparación; no se persiste un guion parcial ni se recortan las intervenciones. La validación global comprueba el resultado concatenado, incluyendo repeticiones entre lotes.

### Entrega final

Los endpoints de entrega operan sobre turnos publicados, no sobre líneas previstas. La transcripción incluye reacciones audibles en el orden de sus anclas. El MP3 utiliza FFmpeg para mezclar pistas cacheadas según los canales y posiciones de cada escena, normalizar su formato, agregar las pausas previstas y concatenarlas sin latencia de proveedores. Solo se habilita si todas las voces principales están guardadas; completar voces faltantes es una operación explícita. Las rutas no sintetizan audio y eliminan archivos temporales al completar la respuesta.


### Entrega autónoma con pauta aprobada (v0.7.0)

`EpisodeRequest.podcast_execution` distingue `scripted` (compatibilidad) y `autonomous`. En este último, las líneas aprobadas son anclas de contenido y respaldo, no palabras obligatorias de la nueva intervención. El director conserva el orden y la alternancia para evitar perder pistas. Una decisión JEV por turno de desarrollo incorpora fichas sin datos de voz, historial emitido, estado emocional e intención específica del hablante. La generación de una réplica por DeepSeek recibe solo el punto vigente, sin resumen ni futuras pistas. JEV revisa la propuesta completa; si acepta, se publica como `ScriptReference.delivery=autonomous`, si no, se publica el texto aprobado marcado `fallback`. El servidor valida revisión, revisión aprobada, cursor y hablante antes de comprometer un turno. La decisión, revisión y tokens se mantienen en JSON y SQLite, incluido el turno anticipado; no se avanza un punto por chat. La revisión probabilística no sustituye la aprobación humana del plan ni constituye verificación independiente de fuentes.

### MP3 limpio y mezcla en vivo

`mix=clean` (predeterminado) convierte cualquier réplica hablada antigua que coincidiera con el narrador en una secuencia sin superposición; mantiene todos los segmentos fuente, el ancla de la reacción y los mismos respiros de cesión que las escenas nuevas. `mix=live` conserva la línea temporal original. Las escenas nuevas ya nacen en serie, así que ambas mezclas dejan oír una voz cada vez. La mezcla de cada evento usa cortes, retardo y relleno en muestras a 44,1 kHz. Se regeneran las marcas PTS antes y después del retardo para impedir que el recorte de FFmpeg mueva segmentos al comienzo. Las pruebas con dos frecuencias de señal verifican que, durante la réplica, solo queda la energía del oyente. Las pistas cacheadas y la escena original no se alteran.


### Reserva editorial continua (v0.8)

El nuevo `ProgramBuffer` separa la producción y la publicación: `POST /api/episodes/{id}/buffer` activa la reserva, `GET .../buffer` informa sobre disponibilidad, `POST .../buffer/step` compromete únicamente el turno listo con índice esperado idempotente, y `POST .../buffer/pause` suspende nuevas tareas. El productor proyecta el cursor y el historial con los borradores narrativos sin publicar ni modificar la sesión real. La generación de texto es secuencial para conservar coherencia; la síntesis avanza en paralelo limitada por el semáforo del episodio. No se mantiene el bloqueo de publicación durante llamadas remotas. Objetivo de 40 segundos, máximo ocho posiciones; arranque con tres turnos y 25 segundos, seis turnos, o el resto del episodio. Si el ritmo autónomo cae bajo el umbral de reserva durante la emisión, se puede usar una línea del guion aprobado sin inferencias adicionales.

La tabla `buffered_turns` contiene borradores y pistas independientes por posición editorial estable o ID de comentario. Al publicar se reasignan índices y URLs, se compromete la sesión y el audio/memoria y se elimina esa posición en la misma transacción. Una restauración recupera la reserva y un eventual segundo turno de chat aún pendiente. La cola de chat toma solo el historial ya emitido; actúa sobre un comentario moderado, prepara las dos respuestas, sintetiza las dos voces y espera un límite entre intercambios antes de insertarlas. El segundo presentador enlaza con el tema; se continúa la cola previa sin volver a sintetizar las voces. No se interrumpe una escena a mitad, ni se garantiza disponibilidad ante un proveedor crónicamente lento. El navegador precarga al pulsar Automático, consulta la reserva sin bloquear el productor y obtiene únicamente la cabecera lista. Desde v0.8.1, la reserva se aplica también a pauta libre, lectura y adaptación de relato. Sus posiciones tienen ordinales independientes de los índices publicados; la cola de chat solo usa historial emitido. El arranque automático no puede saltar la precarga por timeout o error. El contrato de inferencia usa JSON compacto con texto obligatorio y actuación opcional normalizada por el servidor; valida texto y anclas, aumenta el presupuesto en el segundo intento y registra el motivo seguro del rechazo.
