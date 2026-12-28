# 1.7.0 — Diseño sonoro para un podcast en directo

## Dirección semántica y mezcla

El texto final y su intención narrativa determinan si merece un sonido. DeepSeek anota `sound_design` dentro de la misma respuesta: categoría, cita literal única, momento, intensidad, alcance y `mix` (auto, overlap, beat). JEV sigue controlando la conversación y la revisión. La política local valida las citas y descarta hechos futuros, hipótesis, negaciones, mera mención, falta de pertinencia o dramatización de actualidad. El modo automático privilegia la voz; una señal de acento breve únicamente puede insertar hasta 450 ms en una revelación adecuada. Los saludos y cierres conservan sus cortinas intencionales.

- **Overlay:** se reproduce la acción real bajo las voces; un evento puede ocupar hasta 20 segundos si el archivo existe. No se alarga el turno para completar el archivo. Si todavía suena al terminar el turno, utiliza el silencio conversacional previsto y retoma la grabación por su posición real en el siguiente turno de la misma escena.
- **Cama:** lluvia, viento, noche, bosque y otros ambientes válidos continúan con fase de bucle. Una cama narrativa tiene un límite de 60 s por activación; el murmullo simulado de cabina, 120 s. No se reenciende cada frase. Los efectos puntuales finitos, como un latido largo, no se convierten artificialmente en bucles.
- **Ducking:** envolvente compartida por la reproducción Web Audio, monitor de forma de onda y mezcla FFmpeg de directo y exportación. Baja el nivel durante la voz principal y la del oyente, recupera suavemente en pausas, usa tiempos de alineación cuando son válidos y aplica fades en límites. Se calibra con medidas de nivel y pico del propio archivo; así una cola más fuerte no hereda una ganancia excesiva del comienzo.
- **Público simulado:** las reacciones solo se justifican por una actuación y contexto apropiados, con cooldown específico de 18 s. El murmullo de cabina es ambiente difuso, no una reacción a cada frase. Se retira ante contenido delicado, cambio de escena, comentarios del público y formatos que no permiten dramatización. No representa a espectadores reales de TikTok.
- **Densidad:** eventos distintos y breves de un relato pueden separarse por 3,5 s si no hay otro efecto puntual activo; los demás mantienen más espacio. No se repite una variante dentro de 30 s ni se dispara nuevamente un efecto cuando el otro presentador comenta el mismo hecho. Se permite como máximo una cama y un efecto puntual simultáneos; se pueden registrar varios fragmentos secuenciales si una cola termina antes del siguiente efecto.
- En la pauta, `[]` significa no iniciar un efecto editorial; un ambiente ya activo y la producción de cabina pueden continuar. Las anotaciones ausentes reciben respaldo local conservador. El operador puede elegir la mezcla por indicación sin modificar el texto.
- En las intervenciones nuevas, el contrato `scene_v2` guarda las colas, la envolvente y las señales de mezcla. Los turnos persistidos con `scene_v1` conservan sus tiempos.

## Latencia

La reserva de emisión no espera una segunda consulta a un director de sonido. La IA propone efectos junto con el diálogo y un analizador local maneja las anotaciones ausentes. Una generación manual sin reserva puede usar una pasada opcional de aproximadamente 2 s como máximo. La reconciliación al consumir un turno incluye el orden real de chat y programa, sin regenerar voz ni volver a cobrar síntesis.

El navegador precarga voces principales y reacciones en paralelo con los efectos (incluyendo posibles colas del turno anterior). La cache decodificada mantiene un máximo de 32 efectos. Si la voz está lista, la espera adicional por efectos opcionales es de hasta 150 ms; si un archivo no llega, se omite para esa escena y se registra en el monitor. Nunca se inicia tarde desincronizado. Esta es una política local, no una garantía de latencia total de Internet, DeepSeek, JEV, ElevenLabs, OBS o TikTok.

No se generan efectos con una API durante el directo; se reutilizan los 160 archivos medidos de la biblioteca actual, incluyendo grabaciones existentes de ElevenLabs y ambientes montados a partir de ellas.

## Prueba antes de OBS/TikTok

1. Crear un podcast nuevo en modo IA real, autónomo, dinámica y dirección sonora activadas. Seleccionar producción de cabina **Automática** o **Podcast con público** según el tema. La segunda opción se restringe en temas serios para evitar reacciones indebidas.
2. Probar un relato: lluvia, puerta, pasos y latidos. Escuchar si hay continuidad debajo de las réplicas, sin silenciar a los presentadores para reproducir un archivo completo. Comprobar en el inspector «Mezcla natural» y «Pausa dramática añadida».
3. Probar conversación casual/cómica: una risa breve debe desvanecerse bajo la próxima réplica; el murmullo no debe competir con las voces. Una pregunta hipotética o una noticia seria no debe disparar Foley ni aplausos.
4. Grabar en OBS 15–30 minutos, mirar reserva lista, pausas observadas, pistas y eventos omitidos por demora. Comparar con la exportación de mezcla en vivo.
5. Si un efecto está desfasado o fuera de contexto, calificarlo en el inspector. Ajustar los buses de efectos y ambiente; no compensar un efecto bajo subiendo el master entero.

Las pruebas automatizadas verifican contratos, niveles de los archivos locales, mezcla FFmpeg, temporización, conservación de las voces y degradación sin bloquear el directo. La escucha con las voces y servicios reales y la prueba de OBS siguen siendo necesarias.
