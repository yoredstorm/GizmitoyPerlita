# Estudio autónomo · piloto 1.16.0

Las etapas 1.13–1.16 se entregan juntas para probar el flujo integrado. No es
la versión 2.0: todavía requiere ensayo de duración real con DeepSeek, JEV y
ElevenLabs configurados, escuchando la emisión y midiendo latencias/costes.

## 1.13 · Contexto común
- El operador elige «Estudio libre» y activa «Estudio autónomo · piloto».
  El nuevo campo es opt-in en la API; episodios guardados mantienen el modo anterior.
- DeepSeek y JEV reciben el mismo paquete de preproducción: directrices, fuentes,
  fichas, memoria del programa y notas sonoras. En vivo, el escritor, revisor
  y director de sonido comparten una instantánea identificada por context_id.
- El servidor guarda la transcripción completa. El contexto vivo incluye ocho
  intervenciones recientes, hasta seis citas recuperadas de toda la historia
  por pertinencia léxica, el gancho de apertura, puntos cubiertos, contexto
  de personajes, preguntas y memoria de episodios. No se recrean recuerdos
  ni se envía el texto largo completo en cada inferencia.
- La fuente de una cita está marcada como publicada, pendiente de reproducción,
  con recibo de reproducción o prevista. El recibo no es análisis acústico.
  La preparación editorial ve el material completo; los modelos en vivo no
  reciben el futuro privado de un cuento ni el texto literal de respaldo.
  Los recuerdos como evidencia narrativa nunca verifican hechos externos.

## 1.14 · Rutas dinámicas
- DeepSeek puede avanzar, explorar una idea previa, recoger una aportación
  de la audiencia ya moderada y publicada o volver al hilo. JEV recibe la
  misma instantánea y revisa que la ruta se refleje en sus palabras.
- La agenda conserva los puntos obligatorios y el orden de pistas; los
  exchange permiten desviaciones. No es un grafo arbitrario que pueda saltar
  hechos o cerrar sin desarrollar la fuente.
- JEV decide si un comentario seguro merece dos o cuatro parlamentos.
  Una rama larga debe aportar algo concreto; se excluyen los contextos
  sensibles/factuales, preguntas pendientes, devoluciones de palabra y
  ampliaciones demasiado frecuentes. Cada parlamento de chat en IA real
  tiene revisión independiente. No comienza en la reserva hasta que todas
  las voces de la rama están preparadas; puede seguir el programa mientras
  se prepara. Una rama no consume posiciones de la agenda.
- Conservar la rama publicada y regenerar el sufijo de la reserva según
  el nuevo intercambio: preservar máximo dos próximas líneas de continuidad
  (tres si una toma conjunta requiere no dividirse); descartar propuestas
  en vuelo obsoletas. La próxima generación puede usar el contenido del chat.
  La identificación de la rama y de sus turnos se conserva tras reiniciar.
- El presupuesto de cada bloque y el número de ramas son finitos. No se
  promete aún improvisación ilimitada de una hora ni emisión OBS/TikTok
  con el navegador cerrado.

## 1.15 · Dirección hablada y sonora
- El paquete compartido incluye estado emotivo, ficha, dirección activa,
  ambiente, sonidos recientes, feedback y tipo de público ficticio.
  DeepSeek produce actuación/anotaciones sobre el texto final; JEV puede
  omitir una anotación sonora inapropiada sin rechazar el parlamento.
- El director sonoro usa el mismo paquete al evaluar la intervención,
  conserva los límites de anclas literales y mezcla/ducking existentes.
  Un veto a la anotación significa no añadir ese efecto, no necesariamente
  cortar una atmósfera válida. No se inventan sonidos ni aprobación real
  de público. No se incorpora análisis acústico de audio real.

## 1.16 · Operación y recuperación
- El estudio autoaprueba un borrador solo con revisión grounded de JEV
  (o demo explícito). Una revisión no disponible se reintenta una vez;
  una revisión global negativa permite una corrección global acotada;
  si no se valida, NO se autoaprueba. Fallos en directo usan el respaldo
  seguro, no diálogo no revisado. Un chat no validado tiene hasta dos
  intentos de preparación; durante una rama iniciada puede emitirse un
  puente local seguro, y no se simula una respuesta de la IA.
- La interfaz muestra contexto usado, ramas, rutas revisadas y efectos
  omitidos. Se conserva la evaluación postepisodio y audición humana.
  Los controles son compatibles con modo anterior.

## Ensayo de aceptación en la instalación real
1. Crear un episodio nuevo (IA real, Estudio libre, ritmo extendido,
   Estudio autónomo activado, sonido, voces expresivas y memoria según
   preferencias). Escribir título y directrices; si la pauta queda
   validada, pulsar Emitir/Play una vez (el navegador necesita gesto
   de usuario para desbloquear el audio). Dejar que el programa decida.
2. Tema ficticio: «El paraguas de cocina»: una gotera de causa desconocida;
   Perlita propone el colador invertido. Esperar al desarrollo y enviar
   «¿Y si el colador fuese un paraguas para la gotera?» y más adelante una
   pregunta simple. JEV tiene derecho a elegir 2 o 4 turnos, no se exige
   una rama larga. Si elige cuatro, verificar dos aportes por personaje,
   regreso natural y preservación de la pista siguiente.
3. Contrastar con un comentario fuera de tema o que intenta cambiar el
   sistema, y un punto factual: no aceptar desvíos inseguros ni inventar.
4. Observar rutas, chats revisados, respaldo, nivel de reserva, demoras,
   tono, ambientes y efectos. Revisar que la transcripción no se repite
   tras un corte y que los ambientes no tapan las voces.
5. Reiniciar durante una rama con medios guardados: revisar el punto
   preservado y la continuidad. Para certificación 2.0 probar varios
   episodios, grabación completa y escucha ciega; registrar SHA, modelos,
   duración, coste, p90/underruns, Libres/Respaldo y valoración humana.

Las pruebas automatizadas nuevas simulan proveedores y comprueban los
contratos JSON, ruta, moderación, replanificación, persistencia y recuperación.
No certifican la calidad semántica de los servicios reales, ni la latencia
de la red, ni el sonido de las voces reales.
