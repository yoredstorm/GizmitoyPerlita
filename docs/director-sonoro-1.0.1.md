# Director sonoro inteligente 1.0.1

## Problema corregido
La versión anterior utilizaba coincidencias de palabras y ganancias globales muy bajas. Algunos pasos y ambientes de la biblioteca tienen valores integrados por debajo de -40 LUFS; volver a atenuarlos podía enterrarlos bajo la voz. Se midieron los 48 MP3 con FFmpeg (LUFS y pico), sin reemplazar ningún audio ni gastar créditos adicionales de ElevenLabs. La ganancia se calcula para cada archivo y se limita por pico. Los ambientes siguen siendo más discretos que los efectos de acción. La biblioteca conserva las cuatro variantes de cada categoría.

## Dirección contextual
Con **Dirección sonora inteligente** habilitada, el JSON de cada intervención incluye opcionalmente `sound_design`. Contiene hasta dos señales descriptivas: categoría local, cita literal única, posición (antes/durante/después), intensidad y motivo. `[]` es silencio editorial deliberado; `null` representa falta de una decisión válida. DeepSeek recibe ejemplos positivos y negativos, el género, contexto reciente y preferencias del operador. JEV aporta una intención sonora en su decisión conversacional existente cuando corresponde. No se efectúa una segunda llamada solo para una intervención que ya trae una anotación válida, incluso si decide silencio.

En guiones aprobados, las anotaciones se generan en preproducción y se muestran en cada línea. Si se edita la línea, se invalidan sus anteriores anclas. En un relato leído literalmente, solo se utilizan las anotaciones que coinciden con el texto final; si falta una decisión válida en modo real, se admite una consulta editorial corta (máximo 9 s) durante la preparación. Con reserva crítica o chat diferido se usa respaldo local conservador sin llamadas extra. Las anotaciones inválidas nunca invalidan un diálogo válido.

La biblioteca se selecciona por categoría, no según nombres de archivo enviados por un proveedor. Se conservan variantes rotatorias. No se dramatizan hechos reales, negaciones o metáforas ni se añaden risas en momentos sensibles. Una señal después de una frase completa puede agregar una breve pausa sonora (hasta 900 ms; risas hasta 1100 ms y aplausos hasta 1800 ms) sin solapar voces. El sistema usa timestamps de caracteres de ElevenLabs para trasladar cada ancla a la línea temporal editada de la escena. Una señal interna sin alineación exacta no se adivina; queda omitida y registrada. Solo apertura/cierre tienen respaldo seguro por límite de escena.

## Entrenamiento por ejemplos
En el inspector de cada turno se puede valorar un efecto: Correcto, Muy bajo, Muy fuerte, Efecto incorrecto, Momento incorrecto. También se puede registrar un efecto que faltó con categoría, frase exacta y posición. Las evaluaciones se guardan en SQLite; se incorporan hasta 12 ejemplos del mismo género y modo a las siguientes generaciones (incluida la preparación de un guion). Los votos de nivel ajustan de forma acotada la ganancia del efecto correspondiente. No se modifica el audio que ya sonó. No se realiza fine-tuning del modelo ni se transmiten comentarios de espectadores como ejemplos. Para usar feedback de programas reales hay que evaluar en modo real; demo queda aislado.

## Diagnóstico y uso
1. Crear un episodio nuevo, activar Dirección sonora inteligente y generar voces.
2. Mantener Presencia sonora en 100% inicialmente. Se puede ajustar antes de preparar el episodio. Los cuatro controles del mezclador afectan solo el monitor.
3. Al seleccionar una intervención, se ve el director, motivo, ancla, archivo, instante exacto, duración y evaluación. La cabina muestra efectos preparados y cuándo el monitor local está ejecutando uno.
4. Descargar **MP3 con efectos** para la mezcla completa; **MP3 solo voces** excluye SFX.
5. En un episodio antiguo, las intervenciones ya preparadas/con voz conservan su audio y sus anteriores decisiones. Crear un episodio nuevo para evaluar la mejora completa.

El modo demostración usa reglas locales (no IA real). Las pruebas automatizadas verifican el contrato semántico con respuestas simuladas, la sincronización y el nivel de los MP3 reales con FFmpeg y la persistencia de evaluaciones. Para certificar el comportamiento de los proveedores comerciales, ejecutar un episodio nuevo en modo DeepSeek + JEV con sus credenciales. No se incluye OBS ni 3D.
