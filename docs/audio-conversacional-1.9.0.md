# Audio conversacional · 1.9.0

## Probar

1. Guarda las fichas de Gizmito y Perlita. En Personajes → Comparar interpretación A/B, genera A y B por separado (ambos consumen créditos). A conserva la síntesis independiente y pausas de 350 ms; B usa una toma original de Text to Dialogue con las mismas cuatro frases, voces y modelo expresivo. Si A es rechazado por el proveedor para v4, el error queda visible; no sustituimos el modelo silenciosamente.
2. Crea un episodio nuevo: IA real, Estudio libre, voces, actuación expresiva, conversación dinámica, audio conversacional y Anticipar. El modelo expresivo debe ser eleven_v4 o eleven_v3. Si un perfil desactiva la adaptación emocional o la intensidad dramática, puede seguir usando su modelo habitual.
3. Escucha varios minutos, no solo la apertura. Revisa en el inspector «Síntesis · Toma conjunta», «Escucha · Reacción suave superpuesta», la fuente de las palabras y el contador Respaldo. Desactiva la opción al crear otro episodio para comparar con 1.8.
4. Exporta la mezcla limpia y la mezcla en vivo; ambas preservan señales de escucha realmente solapadas (la limpia omite efectos). Comprueba que las voces sean inteligibles.

## Qué cambia

- La reserva conserva dos turnos consecutivos de una misma pareja editorial, ya escritos y validados individualmente. No mezcla respuestas de chat con el programa, cortes dramáticos, interrupciones con contenido o voces de modelos incompatibles. Usa una solicitud Text to Dialogue con timestamps, hasta 2000 caracteres. Valida los índices de cada entrada, voz, texto, límites de segmentos y tiempo real del MP3. Divide la toma a partir de los límites de voz e incorpora la pausa entre ambos clips. No agrega otra pausa artificial. La reserva no publica una toma a medias; el cursor solo avanza al consumir cada turno y los recibos de reproducción siguen separados.
- Una señal de escucha inequívoca de hasta 850 ms se reproduce en paralelo con ganancia relativa 0.4 (aprox. -8 dB); el anfitrión no se corta ni se atenúa como en el solapamiento legado. Si no cabe sin tapar el final, se omite. Las intervenciones semánticas mantienen la cesión de piso. Una reacción reciente reduce la posibilidad de otra. El banco se llena a demanda: hasta 12 clips por voz y 24 en memoria en total, según texto y plan vocal exactos. No genera clips al arrancar ni promete que todos los tics se usarán.
- El escritor recibe ejemplos de habla incompleta, correcciones y escucha contextual; una risa, inhalación o suspiro requiere una emoción compatible y se limita si hubo otro evento vocal en los tres turnos anteriores. No se añade una muletilla por intervención.
- Si falla el proveedor, FFmpeg o la validación de la toma, la reserva desactiva la ruta conjunta de esa sesión y prepara voz individual usando el camino existente. Espera máxima de 12 segundos para encontrar la segunda línea si la reserva lo permite; en presión de emisión, prioriza la voz individual. El costo de una solicitud conjunta rechazada por validación local y el respaldo posterior podría cobrarse. No se cambian episodios archivados.

## Límites y observabilidad

La síntesis conjunta utiliza ambos voice_id y las instrucciones expresivas del texto. ElevenLabs expone ajustes globales de la toma, no un conjunto de speed/stability/similarity por voz de entrada; por eso no se envían ajustes individuales incompatibles. El texto y actuación siguen condicionados por las fichas. Los controles acústicos individuales se aplican al camino individual; la toma conjunta es experimental y reversible.

No se separan voces físicamente solapadas en una toma estéreo/mono del proveedor: si los límites temporales se cruzan, se emplea respaldo individual para no asignar el audio a un avatar equivocado. La muestra B sí permite escuchar el original completo. El navegador aún cambia de turno mediante una petición local, por lo que puede haber algo de demora de transporte. No se altera el orden editorial ni se genera el texto de cuatro turnos como bloque único. Esas son evoluciones posteriores a validar escuchando.

Documentación: https://elevenlabs.io/docs/api-reference/text-to-dialogue/convert-with-timestamps

Pruebas automatizadas usan respuestas simuladas y señales locales para comprobar tiempos, no voces ElevenLabs reales. La prueba auditiva con las dos fichas y la latencia de producción requiere la configuración y los créditos del operador.
