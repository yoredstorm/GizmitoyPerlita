# Diseño del estudio · v0.2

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

## Memoria

Se usa un identificador de simulación derivado del nombre con normalización Unicode, mayúsculas/minúsculas y espacios; no es una identidad verificada. En plataformas reales habrá que utilizar sus IDs estables.

Cada respuesta aceptada guarda el personaje, nombre del espectador, texto del comentario, respuesta, episodio y fecha. La transacción de guardado del episodio incluye la memoria del turno. El sistema recupera hasta cuatro respuestas previas del hablante y dos del compañero, excluyendo el comentario actual. El LLM recibe una distinción explícita entre un recuerdo propio, un recuerdo del compañero y un usuario nuevo.

La demo y el modo IA real tienen espacios de memoria separados. Se puede olvidar un espectador desde Audiencia. Las transcripciones no se eliminan con esta acción.

## Síntesis y reproducción

Se construye un `voice_plan` inmutable por turno a partir de la ficha del hablante y de sus señales de voz/actuación. La velocidad base se combina con `pace` y se limita a 0,7–1,2. Si la adaptación está activa, se ajustan suavemente estabilidad y estilo con la emoción y la intensidad. La similitud de voz y el refuerzo se conservan de la ficha.

La API de ElevenLabs devuelve MP3 y dos alineamientos posibles (texto original y normalizado) con tiempos de inicio y fin de cada carácter. El backend valida y guarda el audio, expone los tiempos en un endpoint independiente y añade metadatos al turno. El reproductor espera el evento `ended` y la pausa prevista antes de iniciar otro turno, evitando superponer voces. En caso de error, detiene el modo automático y conserva el texto. La reproducción de un audio existente no llama al proveedor.

Las pruebas de voces consumen créditos. La ausencia de clave y los errores de plan o permisos de ElevenLabs se muestran al operador.

## Estado persistente

SQLite guarda las fichas, puntos de recuperación de episodios, respuestas de audiencia y audio asociado a cada turno. La aplicación utiliza un solo proceso. El volumen Docker debe conservarse. No se utiliza infraestructura ni recursos de OMNIO o ZENT.

## Eventos 1.1

- `speaker` / `listener_character`: hablante y oyente.
- `dialogue.text`: texto hablado, sin acotaciones.
- `dialogue.voice`, `dialogue.performance`, `dialogue.listener`, `dialogue.camera`: actuación.
- `decision`: motor y acción.
- `character_profile_version`: ficha vigente al generar.
- `voice_plan`: modelo e identificador de voz y los ajustes efectivos para ElevenLabs.
- `audience_recall`: identidad simulada y conteos históricos por presentador.
- `audio`: referencia, duración, marcas de tiempo, tamaño y latencia del MP3; `null` hasta que se sintetiza.

Los eventos son abstractos y versionados. Los visemas y clips de movimiento se mapearán a las capacidades del rig cuadrúpedo de los modelos.

## Siguiente evolución

1. Evaluación de naturalidad con 30 minutos de programa y pruebas de latencia de audio.
2. Generación anticipada de texto y audio, streaming incremental y un motor de tiempos y visemas.
3. Modelos de ForgeGUI/Blender, rigging cuadrúpedo y render Three.js.
4. Cámaras, OBS, chat real, identidad verificada por plataforma, moderación y controles de gastos.
