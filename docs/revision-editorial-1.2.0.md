# Dirección editorial 1.2.0

## Qué cambió

- JEV recibe el título, tipo de fuente, material completo numerado, resumen privado, texto de ambos presentadores y reacciones ancladas. Se excluyen tono, gestos, cámara, efectos y demás metadatos de producción.
- Fidelidad y naturalidad se juzgan por separado. Se permiten paráfrasis, opiniones, hipótesis claras y reacciones breves; los spoilers se evalúan en el diálogo hablado, no en el resumen privado. El modo actualidad sigue sin verificar fuentes externas.
- Los dictámenes distinguen revisión completada, pulido opcional, hallazgo relevante y revisión técnica incompleta. Si falta un resultado válido, se solicita solo el criterio faltante una vez, sin descartar los resultados explícitos.
- Cuando JEV localiza todos los defectos en un mismo bloque, DeepSeek propone una corrección puntual una sola vez. Se valida la estructura, continuidad y repetición del guion completo y se pide otra revisión JEV. Solo se adopta si JEV completa la revisión sin hallazgos relevantes. Si no, se conserva el borrador original. No se reescriben bloques por un fallo técnico ni se corrigen automáticamente las ediciones manuales.
- La pantalla muestra el criterio, detalle y bloque si JEV lo identifica. «Revisar con JEV» vuelve a evaluar el mismo borrador guardado; no llama a DeepSeek ni a ElevenLabs.
- Los guiones antiguos siguen disponibles. Aprobar con un resultado incompleto o hallazgos importantes requiere confirmación manual. Un pulido opcional no bloquea.

## Configuración

`JEV_EDITORIAL_TIMEOUT_SECONDS=75`: tiempo de espera para la revisión previa, ajustable entre 30 y 180 segundos. No cambia los timeouts de moderación, decisiones en vivo ni ElevenLabs. Las peticiones ya tienen reintentos limitados ante HTTP 429 y 503. Una espera agotada no es rechazo de contenido ni justifica repetir automáticamente una solicitud potencialmente todavía en proceso.

## Dirección de conversación

La preproducción mantiene la escaleta, perfiles editables, turnos, anclas de sonido y la validación JSON. La nueva dirección propone un arco de descubrimiento y recompensa, réplicas que completan/discuten un detalle específico, alternancia de iniciativa, callbacks y modulación emocional dependiente del género. No requiere otro modelo ni genera voces nuevas. El modo autónomo mantiene las decisiones en emisión, con instrucciones de continuidad y respuestas a preguntas más específicas.

La revisión es probabilística. La corrección y recuperación pueden consumir tokens adicionales y aumentar la duración de la preproducción; los tokens de respuestas recibidas se contabilizan. No se promete que todos los fallos técnicos desaparezcan.
