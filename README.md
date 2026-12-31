# Gizmito & Perlita · Estudio

Proyecto independiente de podcast autónomo en español. Configura una guía, deja que los hermanos conversen, simula comentarios de espectadores, escucha sus voces de ElevenLabs y revisa los datos que podrán controlar el futuro escenario 3D.

**Versión 1.30.1 · Pulido visual.** Captura horizontal y vertical sin columna fantasma, retratos sin etiquetas sobre la cara, chat seguro en vista inmersiva, navegación móvil compacta y aviso persistente de moderación. Navegación y datos técnicos en módulos independientes. [Cambios y validación](docs/pulido-visual-1.30.1.md).

**Versión 1.30.0 · Estudio en tres pasos.** Reorganiza la interfaz: Episodios primero, Estudio como Guion → En vivo → Publicar, Presentadores, y Datos técnicos aparte. Conserva el motor, la API y el audio. [Guía y pruebas](docs/estudio-1.30.0.md).

**Versión 1.29.2 · Audiencia selectiva y escucha coherente.** JEV escoge quién responde y si vale la pena un intercambio de ambos; respuesta individual habitual y respeto del destinatario explícito. Rechazo de interrupciones sustantivas ignoradas. [Política y pruebas](docs/audiencia-selectiva-1.29.2.md).

**Versión 1.29.1 · Despedida autónoma.** Si no quedan temas ni comentarios aptos, espera 15 segundos (o la ventana mínima configurada), muestra la cuenta regresiva y emite una despedida real. Si llega una pregunta a tiempo, la responde y reinicia la ventana al terminar. La espera indefinida requiere elegir cierre manual. [Cierre y pruebas](docs/cierre-autonomo-1.29.1.md).

**Versión 1.29.0 · Calidad operativa y acceso privado.** Percentiles de proveedor y respuesta al chat, calidad de transporte, límites de estaciones/oyentes, autenticación opcional y CI de regresión sin consumo de IA. [Operación y seguridad](docs/calidad-operativa-1.29.0.md).

**Versión 1.28.0 · Productor autónomo.** Programación de temas en lote, prioridades, rondas acotadas, descansos, comerciales autorizados y cierre automático opcional. [Directrices y pruebas](docs/productor-autonomo-1.28.0.md).

**Versión 1.27.0 · Emisión resistente.** Tramas de audio neutro mientras espera la audiencia, recuperación acotada de la reserva, reconexión de oyentes y métricas de transporte. [Flujo y pruebas](docs/emision-resistente-1.27.0.md).

**Versión 1.26.1 · Costos de producción y prioridad de moderación.** Registro muestra tarifas, tokens, caracteres, consumo estimado y proyección por duración; JEV tiene cupos exclusivos para clasificar chat. [Costos y límites](docs/costos-1.26.1.md).

**Versión 1.26.0 · Emisión continua y moderación de audiencia.** JEV clasifica al recibir el comentario, separa aptos/revisión/rechazados, y solo los aptos pueden llegar al diálogo. Cierre del tema independiente del cierre de la emisión, ronda de audiencia, programación de material adicional y cierre explícito. [Flujo y pruebas](docs/emision-continua-1.26.0.md).

**Versión 1.25.1 · Cabina inmersiva y mezcla.** Refinamiento de la interfaz React de 1.25: vista de emisión con subtítulos/chat opcionales, pantalla completa y captura limpia para captura de ventana; misma sesión de audio. Portada con título separado de los retratos, formulario de preparación por etapas y consola con ganancia y RMS medido por canal. [Guía y validación](docs/cabina-1.25.1.md).

**Versión 1.25.0 · App de podcast.** Interfaz nueva en índigo y naranja con portada del episodio y reproductor siempre visible. La portada ilumina a quien habla y sigue el volumen medido de cada voz; las interrupciones encienden a los dos. Avisos apilados, confirmaciones propias, estados de carga y transiciones que respetan «reducir movimiento». Fuentes incluidas, sin peticiones a Google. Misma API y mismo motor.

**Versión 1.24.0 · Cabina de radio.** Interfaz React con estética de estudio de radio, lámpara ON AIR, bahías de micrófono y layout para celular, tablet y PC. Conserva la API, el motor y los controles de 1.23. [Pruebas de interfaz](docs/cabina-1.23.1.md).

**Versión 1.23.0 · Inteligencia de audiencia.** Prioridad de preguntas por pertinencia, grupos y equidad, ingress autenticado por lotes con recibos persistentes y cola acotada. Moderación JEV independiente. [Roadmap y ensayo](docs/roadmap-1.17-1.23.md).

**Versión 1.22.0 · Reloj de escena y control acústico.** Análisis de mezclas ya guardadas con FFmpeg, picos de muestras, silencio, cobertura y solapamientos de pistas, reloj común de audio y deriva observada del servidor. No se genera audio adicional.

**Versión 1.21.0 · Gateway de rendimiento.** Reutilización de conexiones HTTP, concurrencia acotada y presupuesto opcional de inferencias por episodio, cache exacta de voz en memoria y costes estimados únicamente con tarifas configuradas.

**Versión 1.20.0 · Memoria híbrida y posiciones.** Recuperación léxico-conceptual con encoder semántico local opcional (sin red), bitácora de posturas atribuidas y callbacks revisados por JEV en Estudio libre. No se cambian las fichas de personalidad automáticamente.

**Versión 1.19.0 · Agenda flexible y pausas comerciales.** Pautas comerciales exactas y señalizadas, hasta dos por episodio en límites naturales de bloque. Duración objetivo y presupuesto de exploración acotado, sin alterar hechos obligatorios. Las promociones no alimentan la memoria narrativa.

**Versión 1.18.0 · Orquestador modular.** Separación del reductor de estado y diario transaccional idempotente de publicaciones; validación de borradores y orden de la audiencia.

**Versión 1.17.0 · Observabilidad del motor.** Diagnóstico durable por episodio, llamadas y errores del proveedor, descartes de reserva y decisiones. Sin almacenar prompts, claves ni respuestas completas.

**Versión 1.16.0 · Estudio autónomo (piloto).** Integra las etapas de memoria compartida (1.13), rutas deliberadas y ramas de audiencia (1.14), dirección de voz/sonido coordinada (1.15) y autorización editorial automática con recuperación limitada (1.16). Activable en Estudio libre; conserva los puntos obligatorios y el respaldo. El motor puede responder en dos o cuatro parlamentos y regenerar la reserva posterior sin perder el hilo. [Diseño, límites y ensayo](docs/estudio-autonomo-1.16.0.md). La 2.0 queda pendiente de validar emisiones largas con servicios reales.

**Versión 1.12.0 · Escucha adaptativa y madurez conversacional.** Estudio libre dirige cada réplica a un detalle verificable del intercambio, distingue lo previsto de lo confirmado, modela la influencia emocional entre hermanos según sus perfiles y conserva la pauta. JEV observa la conexión en su petición existente, sin imponer cuota de reacciones. El diagnóstico separa revisión textual, reproducción confirmada y prueba acústica. Ver [diseño y prueba de escucha](docs/escucha-adaptativa-1.12.0.md).

**Versión 1.11.0 · Complicidad y espontaneidad conversacional.** Estudio libre ofrece jugadas opcionales según contexto y personalidad, recupera detalles relevantes del mismo episodio fuera de la ventana de seis turnos, distingue ironía e imaginación de hechos y conserva la revisión JEV. Turnos naturales devuelve obligatoriamente la palabra tras un hold en dos exchange consecutivos, incluso en respaldo o restauración. Ver [diseño, límites y validación](docs/complicidad-1.11.0.md).

**Versión 1.10.0 · Conversación entrecortada natural:** entradas directas sin muletillas redundantes, réplicas con anticipación real y reanudación de la voz original, palabra flexible en agendas de intercambio y telemetría de naturalidad. [Guía de prueba](docs/turnos-naturales-1.10.0.md).

**Versión 1.9.0 · Audio conversacional:** tomas conjuntas ElevenLabs por parejas de intervenciones, señales de escucha superpuestas de bajo nivel, banco perezoso de reacciones, actuación física ocasional, transiciones sincronizadas y prueba A/B. [Guía de escucha y límites](docs/audio-conversacional-1.9.0.md).

**Versión 1.8.0 · Estudio libre:** agenda separada de las palabras de respaldo, momentos de escucha, intención elegida por la IA dentro de opciones contextuales, una consulta JEV menos en turnos ordinarios, voz expresiva consistente y preparación durante la pausa. [Guía y ensayo](docs/estudio-libre-1.8.0.md).

**Versión 1.7.1 · Personalidad observable:** dirección contextual, contraste entre fichas extremas, actuación vocal efectiva, prueba A/B desde Personajes y diagnóstico de origen de las palabras. [Guía de personalidad](docs/personalidad-observable-1.7.1.md).

**Versión 1.7.0 · Dirección sonora natural:** efectos bajo ambas voces, colas finitas de sonido entre intervenciones, murmullo de estudio continuo, ducking sincronizado con alineación, pausas dramáticas breves, prioridad de voz ante audio opcional tardío, y sin otra consulta semántica en la reserva de emisión. [Guía de mezcla y ensayo 1.7.0](docs/mezcla-natural-1.7.0.md).

**Versión 1.6.0 · Conversación para escuchar:** dirección oral contextual, respuestas breves, contraste emocional sin miedo constante, pausas compartidas por directo/reserva/exportación, revisión de muletillas y acotaciones antes de emitir, y ensayo estructural de ritmo. [Guía de prueba y escucha 1.6.0](docs/conversacion-oral-1.6.0.md).

**Versión 1.5.1 · Controles de personalidad observables:** escalas de cinco niveles con significado de ambos extremos, directrices visibles compartidas con la IA y prioridad de los rasgos actuales sobre conductas biográficas contradictorias. Guarda la ficha y genera una nueva pauta para modificar el guion escrito; los turnos autónomos nuevos usan la ficha vigente. La prueba de voz no evalúa el guion.

**Versión 1.5.0 · Director narrativo y trazabilidad de personalidad:** cada rasgo cognitivo y de interacción se convierte en una guía explícita de actuación compartida por DeepSeek y JEV. La pauta archiva las fichas usadas, distingue funciones dramáticas por bloque, conserva una pregunta del programa a través del chat y registra progreso narrativo confirmado. [Guía 1.5.0](docs/direccion-narrativa-1.5.0.md).

**Versión 1.4.0 · Dirección cognitiva y narrativa:** rasgos configurables de los personajes, iniciativa y posturas distintas, dinámica ficticia entre hermanos, intención explícita en el guion, arco por género, ensayo estructural y retroalimentación por intervención. JEV revisa con la ficha utilizada al preparar el guion; los recuerdos y las valoraciones influyen en episodios futuros sin alterar automáticamente las personalidades. [Guía de dirección creativa](docs/direccion-creativa-1.4.0.md).

**Versión 1.3.0 · Memoria narrativa y evolución:** RAG local por fragmentos de conversaciones realmente emitidas, recuperación por relevancia (SQLite FTS5 + normalización/alias temáticos), trazabilidad de callbacks en el guion, contraste de personalidad, subdirector conversacional y evaluación postepisodio persistente. La preproducción usa el contexto recuperado y señales editoriales de episodios del mismo género; no cambia perfiles personalizados ni reescribe guiones aprobados. [Guía de memoria y evolución](docs/memoria-programa-1.3.0.md).

**Versión 1.2.0 · Dirección editorial:** revisión compacta e independiente de fidelidad y conversación, con diagnóstico por criterio y ubicación opcional del bloque. Los defectos de contenido se distinguen de fallos técnicos y del pulido estilístico. Una recuperación limitada de respuestas incompletas y un único intento de corrección puntual validado por JEV reducen regeneraciones. El operador puede volver a revisar el borrador guardado sin generar texto ni audio. DeepSeek recibe dirección de escena, arco emocional, diálogo recíproco y callbacks; todo sigue sujeto a los controles de fidelidad. [Guía de revisión editorial](docs/revision-editorial-1.2.0.md).

**Versión 1.1.0 · Podcast con público:** 28 efectos originales de ElevenLabs añadidos y masterizados localmente (160 archivos SFX), cuatro variantes por familia, apertura con pre-roll de aplausos y ducking de la bienvenida, despedida con fundido, ambiente de cabina y reacciones semánticas contextualizadas. Selector de formato y diagnóstico en el monitor, sin llamadas de generación de efectos en vivo. [Guía de producción](docs/produccion-publico-1.1.0.md).

**Versión 1.0.5 · Director de escena:** ambiente continuo entre intervenciones, 12 bases ambientales derivadas de las 120 variantes originales (132 archivos locales), dos capas sonoras, cooldown de 8 s y 30 s, fundidos y fase de bucle sincronizados en Web Audio y FFmpeg. Marcas manuales de guion y diagnóstico en el monitor. [Guía del director de escena](docs/director-escena-1.0.5.md).

**Versión 1.0.4 · Monitor multipista y audibilidad:** ondas de audio decodificado, medición de señal por canal, diagnóstico de efectos planificados/cargados/ejecutados, calibración del fragmento realmente utilizado de los 120 sonidos y espera editorial Novita configurable (240 s por lectura). [Guía del monitor](docs/monitor-audio-1.0.4.md).

**Versión 1.0.3 · Sonorización narrativa:** 120 efectos de ElevenLabs precargados (30 familias × cuatro variantes), dirección sonora durante el desarrollo del guion, equilibrio por género, refuerzo de acciones explícitas, alineación segura de palabras y mezcla con prioridad a las voces. [Dirección sonora ampliada](docs/sonorizacion-narrativa-1.0.3.md).

**Versión 1.0.2 · Seguimiento editorial en vivo:** estado real de idea, historia, guion y sus revisiones, cronómetro, proveedor en espera, reintentos y bloques incorporados, con historial de actividad y aviso de reconexión. Sin solicitudes adicionales a los modelos. [Guía de seguimiento](docs/seguimiento-editorial-1.0.2.md).

**Versión 1.0.1 · Director sonoro inteligente:** selección semántica del efecto por DeepSeek, intención de JEV, anclas literales sincronizadas por timestamps de ElevenLabs, pausas sonoras, calibración individual de los 48 efectos y evaluación persistente del operador para orientar futuras decisiones. [Guía de dirección sonora](docs/director-sonoro-1.0.1.md).

**Versión 1.0.0 · Motor de audio:** biblioteca reutilizable de 48 efectos ElevenLabs (12 categorías × cuatro variantes), conversación fluida y estado emocional, dirección sonora, ganancia local, identidad inmutable de audio, reserva adaptativa, memoria confirmada por reproducción y emisión MP3 autónoma desde el servidor con programación. Sin OBS ni 3D. [Guía del motor 1.0.0](docs/motor-1.0.0.md).

**Versión 0.8.2:** estudio con cabina de radio en vivo y retratos de Gizmito y Perlita. Taller de idea: propone una premisa, genera historia o pauta y permite afinar el guion antes de aprobar. Las interrupciones y réplicas ceden el turno para que hable una voz cada vez. La memoria de audiencia se puede olvidar por recuerdo o por persona, y al volver un espectador el presentador responde lo de ahora. El cliente precarga el siguiente audio, ajusta la pausa según el momento y el siguiente hablante recoge una reacción ya emitida.

**Versión 0.8.1:** corrige el flujo de pauta libre y relato: los cuatro modos de fuente comparten reserva continua, arranque condicionado a la precarga y chat diferido. Novita devuelve un diálogo compacto con actuación opcional, reintentos con mayor presupuesto y diagnóstico de validación.

**Versión 0.8.0:** reserva de emisión continua para podcast automático: hasta ocho intervenciones futuras, texto y voces en paralelo, precarga inicial, cola independiente de comentarios y retorno natural al tema. Guarda la reserva en SQLite y muestra los segundos realmente disponibles. Conserva el guion fijo/autónomo y las exportaciones de 0.7.

**Versión 0.7.0:** MP3 limpio por defecto (sin superposición de voces), mezcla en vivo opcional y sincronización de FFmpeg corregida a nivel de muestras. Nuevo modo **Podcast autónomo**: los presentadores toman decisiones de intención según su personalidad y lo que escucharon, DeepSeek adapta cada punto aprobado y JEV revisa la adaptación antes de emitir. El guion fijo sigue disponible y los episodios anteriores se conservan.

**Versión 0.6.0:** preparación adaptativa del guion por tamaño y número de réplicas, con presupuesto de tokens ajustable por lote y subdivisión si se alcanza el límite. Nuevo ritmo ágil (4 réplicas por bloque) o extendido (6), con interacciones breves y pausas variables. Al finalizar, transcripción del diálogo realmente emitido y MP3 continuo a partir de las pistas guardadas, sin volver a sintetizarlas.

**Versión 0.5.2:** preparación de guiones más tolerante a respuestas del modelo: contrato compacto, índices y hablantes asignados por el servidor, corrección de parámetros opcionales y recuperación por bloques si el JSON llega incompleto. Los fallos distinguen errores HTTP de validación de contenido e indican el bloque/campo afectado cuando es posible.

**Versión 0.5.1:** el estudio selecciona IA real automáticamente si Novita y JEV están configurados; el ensayo sin IA queda claramente identificado. Los guiones reales pasan un control de repeticiones y relleno, una corrección automática si se detectan y una revisión JEV de fidelidad y naturalidad. Se conserva todo lo anterior.

**Versión 0.5.0:** estudio editorial con resumen, guion dialogado a dos voces, aprobación previa, revisión JEV y actuación expresiva con Eleven v4. Se conservan lectura íntegra, relato adaptado, conversación dinámica, anticipación, memoria, archivo y perfiles de personajes. Los nuevos IDs de voz se aplican también a instalaciones que todavía conservan los IDs predeterminados anteriores.

## Actualizar y arrancar

En el repositorio ya clonado:

```bash
git pull origin main
```

Copia `.env.example` a `.env` si aún no existe. Si ya tienes un `.env`, añade solo las nuevas variables, conservando tus claves existentes.

```dotenv
NOVITA_API_KEY=
NOVITA_MODEL=deepseek/deepseek-v4.1-flash-1214
JEV_API_KEY=
JEV_MODEL=jev-latest
ELEVENLABS_API_KEY=
ELEVENLABS_MODEL=eleven_multilingual_v2
ELEVENLABS_EXPRESSIVE_MODEL=eleven_v4
PODCAST_DATA_DIR=data
```

Las claves se configuran únicamente en el servidor. **No compartas ni subas el archivo `.env`.**

### Docker Compose

```bash
docker compose up --build -d
```

Abre [http://localhost:8000](http://localhost:8000). El puerto se publica únicamente en localhost.

El volumen Docker `podcast_data` conserva SQLite y los audios entre reconstrucciones y reinicios. `docker compose down` conserva esos datos. **No uses `docker compose down -v` si deseas conservar el historial y las fichas.** Haz copias de seguridad del volumen antes de migrar la instalación.

### Python 3.12

```bash
python -m venv .venv
```

Activa el entorno (`source .venv/bin/activate` en Linux/macOS o `.\.venv\Scripts\Activate.ps1` en PowerShell).

```bash
python -m pip install -r requirements.txt
```

Si cambias la interfaz, reconstruye el estudio React (Node 22):

```bash
cd web
npm install
npm run build
cd ..
```

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --env-file .env
```

Para exportar MP3 completo en una instalación Python local, instala FFmpeg y añádelo al PATH (Docker ya lo incluye).

Omite `--env-file .env` si deseas usar la demo sin claves. La base local se crea en `data/podcast.sqlite3` (o en `PODCAST_DATA_DIR`).

## Entrega del episodio terminado

Al llegar al final, el estudio muestra la transcripción cronológica de las intervenciones emitidas, incluidos comentarios respondidos y reacciones habladas efectivamente incorporadas. Puedes copiarla, guardar un TXT con nombres o uno sin etiquetas de hablante, o descargar un MP3 continuo. El **MP3 limpio** (predeterminado) deja cada réplica hablada en su propio turno, sin eliminar la narración principal; conserva pausas e interrupciones en el orden en que se produjeron. La opción **MP3 mezcla en vivo** respeta la línea temporal de la escena: las escenas nuevas ya ceden el turno, y las antiguas pueden conservar un solape. Ambos usan sincronización por muestras, excluyen el tiempo que tardaron las APIs y pueden volver a descargarse de episodios ya terminados. Usa las pistas existentes, no solicita voces nuevas. Si faltan audios, la opción **Completar voces faltantes** requiere confirmación porque puede consumir créditos de ElevenLabs. FFmpeg es necesario para el MP3 y ya está instalado en la imagen Docker. No se mezcla música de fondo.

- `GET /api/episodes/{id}/transcript?style=dialogue|plain`
- `GET /api/episodes/{id}/audio-completo?mix=clean|live` (predeterminado: `clean`)

## Podcast autónomo (v0.7)
 
En **Podcast dialogado · guion previo**, selecciona **Libertad de la conversación → Podcast autónomo · decisiones en directo** y usa IA real. El material puede ser una historia, apuntes o un título. El resumen y la pauta sirven de escaleta: se revisan y aprueban como antes, pero las palabras definitivas se producen en emisión.

- JEV decide la intención de cada presentador en los bloques de desarrollo (avanzar, preguntar, cuestionar, interpretar, tranquilizar o bromear) considerando las fichas editables, el género, el estado emocional reciente y los turnos realmente publicados. Puede también elegir una reacción del oyente si está habilitada.
- DeepSeek redacta una intervención nueva sobre el punto aprobado. Solo conoce el punto vigente y el diálogo anterior, no el final ni los bloques pendientes. Los dos mantienen sus turnos alternados y el recorrido de la pauta. Pueden interpretar y contrastar, sin inventar sucesos del relato ni datos factuales no sustentados.
- JEV revisa esa réplica de forma probabilística. Si la rechaza, no está disponible o falla la generación, el motor reproduce el punto/texto aprobado, claramente identificado como **Respaldo**. Los comentarios moderados no consumen puntos y la anticipación sigue funcionando. El inspector y JSON registran la intención, la entrega y la revisión.
- El modo autónomo realiza más inferencias de Novita y JEV que el guion fijo; puede aumentar el coste y la latencia. El ensayo sin IA usa el respaldo sin simular decisiones reales. Los episodios antiguos conservan el guion fijo por defecto.

## Las cuatro secciones

| Sección | Funcionalidad |
|---|---|
| **Estudio** | Pauta, cabina, manual/automático, chat, escaleta, reproducción de audio, inspector de actuación y exportación JSON. |
| **Personajes** | Edita las fichas de identidad, personalidad, estilo, relación y límites. Ajusta voz, velocidad, estabilidad, similitud y expresividad. Prueba una muestra antes de guardar. |
| **Audiencia** | Lista de espectadores conocidos, número de comentarios atendidos y respuestas por personaje. Consulta el historial, olvida un recuerdo concreto o borra a una persona. |
| **Episodios** | Consulta programas anteriores y retoma los que quedaron pendientes. |

Los cambios guardados de personalidad se aplican a **la siguiente intervención**. La versión de la ficha y los ajustes concretos de voz quedan registrados en cada evento. Los audios ya generados se conservan con la configuración original.

## Voz

| Personaje | Voice ID |
|---|---|
| Gizmito | `JY6NKqWcLjNMyfT0UtgK` |
| Perlita | `kNnKXHPYkQGpo70tymab` |

La actuación clásica usa `eleven_multilingual_v2` (configurable mediante `ELEVENLABS_MODEL`). La nueva actuación expresiva usa `eleven_v4` (configurable mediante `ELEVENLABS_EXPRESSIVE_MODEL`) cuando hay una etiqueta de dirección vocal. En terror modifica ritmo, ganancia y etiquetas como `[whispers]` y `[nervously]`; el efecto acústico depende del modelo. El control de intensidad dramática y la muestra de terror están en Personajes. La migración de la ficha cambia únicamente el ID predeterminado anterior, conserva los ajustes personalizados y no regenera audios ya guardados. Los IDs se pueden editar en las fichas. La síntesis usa el contrato [Create speech with timing](https://elevenlabs.io/docs/api-reference/text-to-speech/convert-with-timestamps), obteniendo MP3 y marcas de tiempo por carácter.

Activa **Voces** al preparar un episodio o durante el programa. La reproducción automática respeta el fin del audio y la pausa expresiva antes de reproducir el siguiente turno. Con **Anticipar** activado, el siguiente texto y su audio se preparan en paralelo mientras su compañero habla. Si ElevenLabs falla, el texto queda guardado: puedes reintentar la voz o desactivar las voces para seguir conversando. El audio se almacena localmente por episodio y turno; reproducirlo de nuevo no vuelve a consumir créditos. Probar una muestra de voz o generar un audio que aún no existe sí consume créditos.

Las voces de biblioteca necesitan los permisos correspondientes en la cuenta de ElevenLabs. Las dos voces elegidas fueron verificadas mediante síntesis real con la suscripción Creator.

## Podcast dialogado con preproducción (v0.5)

0. En **Taller de idea** puedes escribir una premisa y pulsar **Proponer idea** o **Generar historia**. Revisa el texto propuesto, pásalo a la pauta y, si el guion aún no está aprobado, usa **Afinar guion**. En IA real cada paso consume tokens; las voces se generan después.
1. Selecciona **Podcast dialogado · guion previo** en Cómo usar el texto y **DeepSeek + JEV · IA real** en Conversación. Desde v0.5.1 este modo es el predeterminado cuando ambos proveedores están configurados. Si no están disponibles, se muestran las variables faltantes: el **Ensayo técnico · sin IA** es extractivo, no interpreta historias. Si abriste un guion de demo, puedes pulsar **Rehacer esta pauta con IA** para conservar el título, texto y configuración, y preparar un nuevo episodio sin sobreescribir el anterior.
2. Elige tipo de material: historia de ficción, tema general o actualidad. Para ficción, pega el relato completo; para un tema o titular, el material puede quedar vacío. Si quieres hechos de actualidad, aporta fuentes fechadas.
3. Selecciona el género, el conductor que inicia, el ritmo (Clásico: 2; Ágil: 4, predeterminado en el estudio; Extendido: 6 intervenciones por bloque de desarrollo) y actuación vocal expresiva o clásica. Apertura y cierre llevan dos intervenciones cada uno. **Preparar episodio** solicita un resumen y un guion completo. El ensayo sin IA usa extractos distintos del soporte para cada personaje y reacciones variadas; no es una interpretación semántica.
4. En **Guion editorial**, consulta el resumen, los bloques y ambas voces. Puedes editar sus textos, tonos y emociones, guardar y revisar o regenerar. La revisión de JEV es probabilística, no una comprobación de fuentes externas. Además de la fidelidad, comprueba participación y naturalidad; el validador local rechaza frases de relleno conocidas y parlamentos duplicados o casi idénticos en guiones reales, y DeepSeek dispone de un intento de corrección automático. Si no pasa, la preparación devuelve un error en lugar de sustituirlo silenciosamente por una demo. Desde v0.5.2, los índices y hablantes los determina Python; los parámetros opcionales de actuación incorrectos se normalizan sin alterar el texto. Desde v0.6.0, la preparación estima el presupuesto a partir del material y las réplicas, y divide los guiones largos antes de llamar al proveedor en vez de esperar un JSON truncado. Ajusta el máximo solicitado entre 16.000 y 24.000 tokens por llamada; si se trunca, subdivide los lotes con un límite de reintentos. Puede tardar más y consumir tokens adicionales. Los parlamentos faltantes o demasiado largos nunca se rellenan ni truncan. Si falla, el mensaje precisa qué validación ocurrió y los logs del servicio muestran la etapa y causa, sin la respuesta original ni credenciales.

Para diagnóstico local:
```bash
docker compose logs --tail=100 podcast
```
 Si advierte de un problema o no está disponible, la aprobación requiere confirmación manual.
5. **Aprobar guion** habilita Automático, Siguiente y comentarios. Los bloques de desarrollo incluyen 2, 4 o 6 intervenciones alternadas, según el ritmo (1–5 bloques según material o tres para titular sin soporte). En **Guion fijo** las líneas se reproducen tal como se aprobaron, sin regenerarlas. En **Podcast autónomo** se adaptan en emisión con intención y revisión independientes. El editor incluye pausas y réplicas opcionales con ancla textual. En guion fijo con ritmo ágil/extendido el director ejecuta las reacciones planificadas, ya revisadas editorialmente, sin consultar JEV en cada réplica; JEV mantiene la revisión del guion y la moderación del público; estas no consumen líneas del guion. El progreso y versión quedan registrados incluso tras reiniciar.

Ejemplos: para un cuento de terror, usa Historia o relato de ficción + género Historias de terror; para «El Niño y el calor en Perú», usa Actualidad / tema factual, material vacío o fuentes. Sin fuentes no hay investigación automática: el guion puede explicar conceptos de fondo, formular preguntas y discutir hipótesis, pero no debe afirmar temperaturas, alertas, fechas ni hechos actuales sin respaldo. El resumen puede revelar el final al operador; no es una línea del programa.

API: `POST /api/ideas` y `POST /api/stories` proponen premisa o historia; `POST /api/episodes/{id}/plan/refine` afina un guion no aprobado. `PUT /api/episodes/{id}/plan` con `expected_revision` y `draft`; `POST /api/episodes/{id}/plan/regenerate` y `/plan/approve` con `expected_revision` (y `acknowledge_warning` si procede). Cuando se aprueba, la versión queda bloqueada. El JSON 1.4 añade `script` por turno y `plan` y `plan_progress` por episodio. La generación/revisión del borrador usa los proveedores una vez antes de emitir; editar/regenerar puede consumir tokens adicionales.

## Cómo usar un cuento completo (lectura y adaptación secuencial)

El selector **Cómo usar el texto** es independiente de **Género del programa**:

| Modo | Uso |
|---|---|
| Pauta libre | Una directriz, tema o texto de referencia para que ambos conversen e improvisen; el avance por número de turnos no garantiza cubrir todos los detalles. |
| Lectura íntegra | Un cuento completo que debe conservarse palabra por palabra. El narrador seleccionado lee las secciones en su orden original y el compañero reacciona de forma opcional. |
| Relato adaptado | DeepSeek reformula cada fragmento conservando su contenido y perspectiva, y JEV revisa si faltan pistas o han cambiado hechos. Si la revisión rechaza el texto o no está disponible, se lee el fragmento original. |

Para un cuento de terror, selecciona un episodio nuevo, **Género: Historias de terror**, el modo **Lectura íntegra** o **Relato adaptado**, y **Narrador principal: Gizmito** (o Perlita). Pega únicamente el texto del relato, sin instrucciones al narrador. Esas instrucciones se expresan en los selectores. Si el cuento está escrito en primera persona desde la perspectiva de un humano, la lectura lo reproduce como ficción desde la voz narrativa original; la adaptación puede reformularlo desde la voz del copresentador, manteniendo los hechos.

El director divide la fuente en fragmentos de hasta 490 caracteres, dando preferencia a límites naturales de oración y párrafo. En una narración secuencial, los turnos por apartado no se usan. Cada fragmento se confirma una sola vez y el progreso avanza únicamente cuando se confirma su intervención. Un comentario del público puede suspender la narración, pero no consumir un fragmento; al terminar las dos respuestas se vuelve exactamente al fragmento pendiente. El último fragmento no admite interrupciones habladas, para conservar la revelación final. El modelo de lectura recibe el fragmento actual, no el argumento futuro; las respuestas de chat y la introducción no reciben fragmentos que todavía no se han contado.

El panel **Relato · seguimiento** muestra fragmentos procesados y porcentaje por caracteres de la fuente. El inspector y el JSON del relato 1.3 conservan el fragmento original, sus índices y el modo de entrega. El modo Adaptación utiliza una revisión adicional de JEV por fragmento reformulado, con costo y latencia adicionales; la revisión es probabilística y no garantiza equivalencia literaria perfecta. Para conservar el texto de forma determinista utiliza Lectura íntegra. La demo puede leer tu propio relato, pero no lo adapta semánticamente: para ello utiliza DeepSeek + JEV. La UI conserva los episodios existentes en Pauta libre.

## Conversación dinámica (v0.4)

1. Prepara un episodio nuevo. Selecciona **Historias de terror**, **Comedia**, **Podcast casual**, **Debate**, **Cuentacuentos** o **Preguntas del público**.
2. Mantén **Conversación dinámica** activada (valor inicial del formulario). Para probar sin IA real selecciona Demo local; el ensayo sigue patrones deterministas y no interpreta libremente la guía. Activa Voces si quieres escuchar la escena mediante ElevenLabs.
3. Inicia **Automático** y deja **Anticipar** activado. En el género terror la demo contiene una interrupción en el segundo turno si no hay un comentario previamente aceptado. Comedia prueba la superposición.
4. En la cabina verás qué personaje está hablando, si se interrumpen o si la narración se retoma. Cada escena dinámica tiene su propio control de pausa/reanudación.
5. Selecciona una intervención en el registro para revisar las dos pistas, sus intervalos y el JSON. La línea temporal se completa al generar audio. Las fichas permiten editar impulsividad, curiosidad, sensibilidad al miedo, paciencia y tendencia a interrumpir.

JEV elige el estilo y una interacción entre las opciones que permite el director según el género, la personalidad del oyente, el contexto y el límite de frecuencia. DeepSeek devuelve la narración completa y, cuando corresponde, una réplica breve del oyente con un ancla textual en una frase intermedia. El director valida el ancla y el tamaño de la réplica. Los turnos de bienvenida, chat, regreso a la guía y cierre se mantienen claros y no se fragmentan.

- **Interrupción, reacción y réplica:** el narrador termina la frase ancla y cede con un fundido breve; el compañero habla solo; el narrador retoma exactamente el mismo archivo de audio en el punto de corte. No se pierden palabras de la narración.
- **Reacción no verbal:** gesto sincronizado con la voz del narrador; por ahora se refleja en la cabina y en JSON.
- **Pausa expresiva:** silencio intencional dentro de la narración, seguido de la continuación del mismo archivo.

Las reacciones habladas usan una síntesis adicional corta (las dos voces configuradas en Personajes). El búfer conserva ambas pistas. Un fallo en la reacción o el alineamiento no elimina la narración principal; el director degrada la escena de forma segura. El reproductor usa un reloj Web Audio común, por lo que no requiere regenerar audio al pausar, reanudar o reproducir una escena guardada. La pausa inicial y la latencia ante proveedores lentos siguen existiendo. El tono de susurro, miedo y gestos son señales de actuación; el modelo de TTS no garantiza reproducir literalmente esas expresiones.

Los nuevos campos son compatibles con las fichas y episodios existentes. Los episodios antiguos conservan el modo clásico. La API permite habilitar esta función en nuevos episodios con `dynamic_enabled: true` y `genre`; el formulario la activa por defecto. No se modifica la voz ni la personalidad previamente guardada.

## Anticipación y continuidad

- **Anticipar** está activado por defecto. En **todos los modos de fuente** en Automático (v0.8.1), el servidor prepara una cola de hasta ocho intervenciones editoriales con objetivo de 40 segundos listos. Genera texto secuencialmente sobre el historial previsto, mientras sintetiza voces en paralelo (límite existente de dos síntesis simultáneas).
- Al empezar, espera una reserva de al menos tres intervenciones y 25 segundos, o seis intervenciones listas (o todo lo que queda del episodio). Sin voces basta con tres textos. El arranque puede tardar más; después se publica solo la cabecera lista, sin esperar a que se complete todo el lote. La reserva se repone mientras suena el programa. Ante presión sostenida y reserva baja, el modo autónomo puede usar el punto aprobado como respaldo para evitar nuevas inferencias, marcado como tal.
- Los comentarios tienen una cola separada: JEV modera, se preparan ambas respuestas y voces en segundo plano, y solo se insertan si las dos están listas, entre intercambios completos. La segunda voz enlaza naturalmente con el tema ya emitido; luego se vuelve al mismo punto editorial sin descartar las voces anticipadas. Al llegar al cierre no se obliga al programa a esperar un comentario tardío.
- El monitor muestra textos preparados, turnos listos, segundos de reserva, etapa de texto/voz, estado del comentario y pausas reales entre audios. Las pausas medidas incluyen la pausa expresiva, no solo latencia.
- La reserva está en SQLite: cada posición editorial se almacena con su texto y pistas; los índices de publicación y URLs se asignan al emitir, de modo que un comentario no desordena los audios. Los turnos previstos no avanzan la guía ni escriben memoria de espectadores. Pausar detiene nuevas preparaciones; las ya iniciadas pueden terminar y se reutilizan. Los cambios de personalidad invalidan los borradores afectados.
- Al desactivar Anticipar no se generan nuevas posiciones de reserva. Los episodios pueden continuar con la generación manual. Con anticipación activa, un arranque nuevo nunca publica el primer turno antes del umbral de precarga; los errores de la reserva se muestran para reintentar sin perder las voces listas. En pauta libre y relato, cada intervención principal tiene un ordinal estable, separado de las respuestas del chat.
- El diálogo Novita exige solo un texto JSON completo (máximo 600 caracteres); la actuación opcional se normaliza sin cambiar el texto. Presupuesto de 8.000 tokens, segundo intento de 12.000 con solicitud simplificada. Si vuelve a fallar el formato, el productor reintenta una vez más en segundo plano. No se publica texto incompleto ni se utiliza el razonamiento como diálogo. El log incluye motivo, intento, tokens y finish_reason, nunca los textos rechazados ni las claves.
- Prueba de integración opcional con las APIs reales y voces configuradas: python -m scripts.smoke_live_guide (consume créditos). Prueba de navegador sin créditos: python scripts/smoke_browser_scene.py.

La precarga reduce los silencios por latencia intermitente, pero no garantiza emisión sin esperas si los proveedores son más lentos que el consumo durante un periodo prolongado. Puede adelantar el gasto de hasta ocho intervenciones más un intercambio del chat si abandonas el episodio (y eventuales reintentos). No sintetiza una segunda vez las pistas guardadas; una respuesta tardía puede no emitirse si llega el cierre. La aprobación editorial y la alternancia se mantienen.

## Cómo probar la memoria

1. Crea un episodio en **Demo local**, sin voces, o selecciona IA real si ya configuraste Novita y JEV.
2. Inicia la conversación y envía un comentario con nombre, por ejemplo Carlos. Espera las dos respuestas.
3. Selecciona «Nuevo episodio», prepara otro y vuelve a comentar como Carlos. También funciona con variaciones de mayúsculas y espacios.
4. En el inspector revisa `audience_recall`. Cuando el presentador ya le respondió antes, `known_by_speaker` es verdadero; cuando solo su compañero lo conoce, se distingue el recuerdo compartido.
5. Abre Audiencia y consulta los mensajes, las respuestas de cada personaje y el episodio donde se produjeron. Puedes olvidar un recuerdo suelto o a la persona completa. Al volver a comentar, el presentador responde lo de ahora; solo recuerda un detalle anterior si se lo piden.
6. Reinicia el servidor para comprobar que el historial, las fichas y los episodios siguen disponibles.

En este simulador el espectador se identifica mediante su nombre normalizado. La futura integración de chat utilizará el ID estable de cada plataforma. Los recuerdos de demo e IA real se guardan por separado, y los comentarios rechazados u omitidos no se registran en memoria.

## Arquitectura

```mermaid
flowchart TD
  A[Guía y comentarios] --> D[Director del programa]
  D <--> S[(SQLite)]
  D <--> J[JEV]
  D --> L[DeepSeek vía Novita]
  L --> V[Validación JSON]
  V --> S
  V --> T[ElevenLabs]
  T --> S
  S --> U[Estudio y reproductor]
  T -. "Siguiente fase" .-> R[Animación 3D]
```

- FastAPI, Pydantic y frontend web sin dependencias de compilación.
- Novita para diálogo, JEV para elegir estilo y evaluar comentarios.
- SQLite para perfiles versionados, episodios, memoria de espectadores, intervención preparada y caché de MP3.
- ElevenLabs para síntesis por turno con tiempos de caracteres.
- Un único proceso local. Los errores de proveedor no avanzan el estado del director ni eliminan el diálogo ya confirmado.

Más detalles en [docs/diseno.md](docs/diseno.md).

## Contrato de eventos 1.2 (escenas dinámicas), 1.3 (relato) y 1.4 (podcast editorial)

Cada intervención contiene hablante, oyente, acción, apartado, referencia al comentario, actuación, voz, cámara, decisión, versión de personalidad, plan efectivo de voz, memoria y metadatos de audio cuando se ha generado.

- Esquema: `GET /api/schema`.
- En el podcast 1.4, `script` identifica la revisión, bloque y línea exactos del guion.
- En un relato 1.3, el campo `story` contiene fragmento, posición en la fuente, tipo de entrega y veredicto de revisión si corresponde. El objeto `story_progress` del episodio permite verificar el recorrido.
- API interactiva: [http://localhost:8000/docs](http://localhost:8000/docs).
- Ejemplos: [turno clásico 1.1](docs/turn-example.json) y [escena 1.2](docs/scene-example.json) (fixture ilustrativa de tiempos y audio, no archivos de una sesión real).
- Escena completa: `GET /api/episodes/{id}/turns/{index}/scene`.
- Pista del oyente y sus tiempos: `GET /api/episodes/{id}/turns/{index}/reaction` y `/reaction/alignment`.
- Preparación anticipada e idempotente: `POST /api/episodes/{id}/prepare` con `expected_index`, y control `PATCH /api/episodes/{id}/prefetch-mode`.
- Audio: `GET /api/episodes/{id}/turns/{index}/audio`.
- Tiempos: `GET /api/episodes/{id}/turns/{index}/audio/alignment`.

## Pruebas

Pruebas locales sin créditos:

```bash
python -m unittest discover -s tests -v
node --check app/static/app.js
node --check app/static/scene-player.js
node --test tests/test_live_effects_1250.mjs
```

Prueba opcional del navegador (requiere Playwright, FFmpeg y Chromium; usa pistas de prueba, no proveedores reales):

```bash
python -m pip install playwright
python -m playwright install chromium
python scripts/smoke_browser_scene.py
```

Con una instancia de demostración en el puerto 8765, `python scripts/check_workspace_browser.py` recorre toda la interfaz en seis tamaños de celular, tablet y PC.

Si ya existe un binario Chromium, puedes establecer `CHROMIUM_PATH` con su ruta.

Prueba opcional de los proveedores reales (consume créditos, necesita claves en `.env`):

```bash
python scripts/smoke_live.py
python scripts/smoke_voice.py
```

## Límites actuales

- Estudio local para un operador. Antes de exponerlo a internet se requiere autenticación, aislamiento de sesiones, moderación reforzada, límites de almacenamiento y control de gasto.
- La memoria conserva exclusivamente respuestas a comentarios aceptados; se puede olvidar un recuerdo o a un espectador, y las transcripciones de episodios se mantienen por separado. Al responder, la memoria sirve para reconocer a quien vuelve y contestar el comentario actual, no para recitar el historial salvo que pidan recordar.
- La moderación de JEV es probabilística. La demo utiliza reglas deterministas para probar el flujo, sin moderación real.
- El avance de la guía se controla por apartados y cantidad de turnos. La cobertura semántica requiere evaluación editorial.
- La síntesis entrega audio por intervención completa. No es todavía un flujo incremental de audio ni una transmisión pública. Se registra la latencia de las llamadas y la pausa entre reproducciones.
- No incluye visemas, personajes 3D, ambientación sonora automática, OBS ni conectores de chat real. Los tiempos por carácter son el insumo para la próxima fase de sincronización labial.
- La velocidad, estabilidad y expresividad son ajustes efectivos de ElevenLabs. La emoción, el tono y la altura descriptiva también viajan en el JSON para la futura actuación. La API no garantiza una emoción o altura exacta solo con estos metadatos.
- Los tokens y duraciones corresponden a intervenciones confirmadas. No son una factura ni incluyen intentos fallidos.
