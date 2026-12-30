# Entregas incrementales 1.17–1.23

Cada versión se publica como un commit independiente de main, después de la
suite de pruebas. Es posible hacer checkout del commit de cualquier versión
para comparar. No se migran ni borran episodios existentes. Para una prueba
de regresión reproducible, usar copia del volumen Docker o un entorno aparte.

- 1.17: diagnóstico de llamadas observadas, errores, tiempos, descartes, y
  decisiones. No guarda prompts ni credenciales. Los cargos reales requieren
  datos del proveedor.
- 1.18: transición de estado determinista, diario de commit/playback
  idempotente y validación de borradores. SQLite sigue siendo la autoridad.
- 1.19: Estudio libre admite hasta cuatro parejas de exploración, dentro de
  presupuesto finito. La duración objetivo es una aproximación editorial,
  no duración garantizada. Se pueden configurar hasta dos pausas comerciales
  con producto, frase exacta, beneficios y CTA autorizados; la cabina indica
  «Pausa comercial» y retorna después. El texto comercial no se improvisa
  ni valida externamente; no se usa como recuerdo del relato. Los bloques
  de la fuente mantienen su orden.
- 1.20: relevancia híbrida léxico-conceptual local, citas/posiciones con
  procedencia, callbacks revisados. Opcionalmente configurar
  PODCAST_MEMORY_MODEL_DIR a un encoder local ya instalado junto con
  sentence-transformers; no se descargan modelos. Sin encoder, no se
  afirma que haya embeddings neuronales.
- 1.21: conexiones HTTP reutilizadas cuando disponibles, límites de
  concurrencia, presupuesto opcional por episodio, caché de voz de identidad
  exacta y estimación con tarifas del operador. La reserva y el fallback
  siguen funcionando. Costes parciales no son factura.
- 1.22: medición bajo demanda de mezclas almacenadas con FFmpeg, reloj
  planificado, discrepancias, picos de muestras y silencio. No mide naturalidad
  ni true peak. Audio existente, cero nuevas síntesis.
- 1.23: inteligencia de audiencia, prioridad por relevancia, preguntas,
  equidad y agrupación, cola acotada, recibos de ingreso durables. La
  moderación de JEV sigue siendo obligatoria en IA real. No existe acceso
  directo a las cuentas de TikTok, Twitch o YouTube; se recibe chat normalizado
  desde un adaptador externo autorizado.

## Entrada autenticada por lotes

Configurar PODCAST_CHAT_TOKEN en el servidor (no exponerlo en frontend).
Un adaptador autorizado puede hacer POST a
/api/episodes/{id}/chat-ingress/batch con Authorization: Bearer TOKEN.
Formato JSON:

    {"messages":[{"platform":"tiktok","viewer_id":"usuario-123",
      "external_id":"mensaje-456","name":"Ana","text":"¿Y si fuera el viento?"}]}

Cada recibo indica accepted, grouped, viewer_limit, capacity o duplicate.
Un recibo dropped nunca se convierte en texto hablado. Los IDs persistentes
son indispensables. El endpoint individual anterior permanece compatible.
Límites: 50 por lote, 40 pendientes, 500 comentarios por episodio y 20.000
recibos externos; priorizar y filtrar en el adaptador para emisiones extensas.

## Prueba de operador
Crear episodio nuevo con IA real y Estudio libre, activar inteligencia de audiencia
y estudio autónomo, configurar voces, sonido y memoria. Probar una promoción
con frase exacta, después introducir una teoría pertinente y preguntas repetidas.
Probar reinicio, reserva, diagnóstico y análisis de mezcla. Comparar comportamiento
y coste por versión con los mismos ajustes. Los tests automatizados usan respuestas
simuladas de proveedores; la prueba real de 60 minutos, integración de cuentas
de streaming y certificación 2.0 siguen pendientes. No se añadieron invitados.
