# 1.11.0 · Complicidad y espontaneidad conversacional

Para **Estudio libre**, la agenda sigue siendo la autoridad editorial. No hay texto de chiste preescrito ni obligación de ser divertidos. El director propone, DeepSeek decide si aprovecha la ocasión y JEV revisa semánticamente en la misma petición que ya utilizaba el motor.

## Política

- Una oportunidad opcional por intercambio como máximo: picardía, comparación imaginaria, doble sentido, detalle curioso, reconsideración, contagio emocional, callback o entrada anticipada. Los rasgos actuales, el contenido, la tensión y la relación determinan su relevancia; no la paridad del índice ni el nombre del hermano.
- Tras una oportunidad, hay tres turnos de descanso. Un único eco emocional puede recoger inmediatamente una jugada graciosa; no se fuerza la risa. Se evita reiterar las dos últimas jugadas y saturar con humor. En caso de duda se continúa normalmente.
- No se sugieren jugadas durante una pregunta pendiente, un retorno del público, una amenaza, tensión alta, tristeza, material factual o sensible, ni en apertura/cierre. En terror solo puede haber una oportunidad tras un alivio explícito y compatible con la escena.
- El escritor conserva su ventana de seis intervenciones. Para recordar una broma/detalle antiguo, el director busca hasta 80 intervenciones del programa publicado, excluye chat, referencias ya ofrecidas y la ventana reciente, elige un extracto literal de hasta 320 caracteres con términos pertinentes. Con seguimiento de audio, exige confirmación de final de emisión. Las proyecciones de la reserva nunca son fuente de callbacks. La coincidencia lexical es una pista, no una garantía semántica: el escritor puede descartarla. No cambia la memoria interepisodio aprobada.
- El revisor distingue hipótesis y comparaciones explícitas de afirmaciones factuales; no rechaza por omitir una jugada. Un criterio opcional en la **misma petición JEV** observa su uso. Se distingue uso declarado y uso reconocido por JEV: ninguno mide objetivamente la comicidad ni la escucha real.
- El solapamiento utiliza las pistas, anclas literales y límites acústicos ya probados de 1.10; la continuación recoge el contenido de la réplica. No se generan risas decorativas ni peticiones de voz por el mero hecho de haber una oportunidad.

## Equilibrio del turno

La pauta alterna voces y conserva sus puntos obligatorios. Con Turnos naturales, solo dos `exchange` adyacentes, sin memoria externa y de voces opuestas, permiten conservar y devolver la palabra. Ejemplo: A, B, A, B se puede convertir en A, A, B, B. Se preserva la posición editorial; el contador de holds distingue las devoluciones.

La primera transferencia debe pasar JEV. Si falla, suena la línea originalmente aprobada de B. Si se acepta, en la segunda posición B recibe el turno aunque falle DeepSeek, JEV o se agote la reserva: en esa contingencia se usa el texto aprobado e inédito de B de la primera posición de intercambio. El enlace del respaldo se conserva en `fallback_line_index`; los dos exchange no contienen hechos nuevos obligatorios. No se mueve un punto obligatorio ni se cambia una voz por otra leyendo su parlamento de respaldo. Un comentario del chat espera a completar el par. La obligación se deriva del cursor y de la referencia persistida, por lo que sobrevive reinicios y proyecciones. Los holds de reservas guardadas en versiones anteriores conservan la compatibilidad sin inventar una devolución retroactiva.

## Validación

Ejecutar desde la raíz:

```sh
python -m unittest discover -s tests -q
for f in tests/*.mjs; do node "$f" || exit; done
```

`test_complicity_1110.py` verifica política, extremos de personalidad, pertinencia del recuerdo, audio confirmado, exclusión de previsiones y chat, cooldown, respuesta emocional, uso opcional, revisión, fallo y reserva baja en la devolución, reinicio y proyección de la cola. Un episodio completo pasa por el director, decodificador, payload de revisión y publicación mediante respuestas controladas de los proveedores; comprueba número de llamadas, que no se pierdan puntos, la aceptación del callback y cero respaldos en ese caso. Las pruebas de audio existentes ejecutan FFmpeg y comprueban mezcla, muestras superpuestas y exportación sin pérdida de muestras. No son una audición de las voces de ElevenLabs.

### Validación acústica en vivo (requiere las claves configuradas en el entorno de ejecución)

1. Usar la misma guía y fichas que en 1.10.1; seleccionar **Estudio libre**, ritmo dinámico/extendido, Turnos naturales, Audio conversacional y voz expresiva. Una historia de paseo o convivencia con detalles que vuelven más tarde resulta útil. Para probar el equilibrio, aprobar un bloque con dos exchange consecutivos entre puntos.
2. Escuchar dos episodios (misma configuración e historia) sin exigir que se produzca un chiste, una interrupción o un callback en cada bloque. Observar si las réplicas se relacionan con lo que el otro dijo y si la referencia aporta algo nuevo. Repetir con terror y con un tema factual: no deben forzarse bromas.
3. En seguimiento y diagnóstico, revisar **Complicidad** (oportunidades/uso y JEV), recuerdos retomados, palabra conservada/devuelta, entradas anticipadas, respaldos, pausas y reserva. Una oportunidad descartada es válida. Si el respaldo aumenta o los intercambios pierden sentido, revisar el texto antes de subir el humor.
4. Comparar a oído las tomas de ElevenLabs y la latencia real de la reserva. Esta versión no añade llamadas de generación de texto/sonido por las jugadas; el criterio JEV añade algunos tokens, y los pares con la misma voz pueden usar síntesis individual en lugar de una toma conjunta. Solo la prueba real en la instalación puede medir esas diferencias.

No se incluyen claves ni se consumen créditos en la suite de pruebas.
