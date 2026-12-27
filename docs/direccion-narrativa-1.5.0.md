# 1.5.0 · Director narrativo y trazabilidad de personalidad

## Contrato de los perfiles

Cada ficha editable se transmite a la preproducción de DeepSeek y a la revisión de JEV. El motor traduce los valores de los once controles de conducta a directrices concretas de actuación (bajo, medio y alto) sin eliminar el valor numérico original. El LLM sigue interpretando las tendencias en función del género y la fuente. No se exige manifestar todos los rasgos en cada intervención.

| Configuración | Impacto esperado |
|---|---|
| Identidad, personalidad, forma de hablar, relación, límites | Voz del personaje, punto de vista, trato y restricciones editoriales |
| Gustos y posturas | Elección de ejemplos/opiniones y razones propias, no recuerdos inventados |
| Firmeza | Cómo manifiesta y defiende sus ideas |
| Empatía | Reconocimiento de lo dicho o sentido por el otro |
| Espíritu juguetón | Humor y picardía cuando corresponda |
| Apertura | Considerar argumentos y conceder |
| Competitividad | Contraste, negociación, cooperación |
| Iniciativa | Introducir ideas dentro del punto vigente |
| Impulsividad | Agilidad de la réplica o deliberación |
| Curiosidad | Explorar detalles sin encadenar preguntas |
| Sensibilidad al miedo | Cómo reacciona a escenas de suspense, no a toda situación |
| Paciencia | Escuchar y conservar o ceder la palabra |
| Interrupciones | Tendencia a intervenir; en cero, la cabina no autoriza una reacción hablada intercalada |
| Velocidad, estabilidad, estilo, adaptación e intensidad dramática | Dirección vocal y síntesis, con límites del modelo activo |
| ID, similitud, refuerzo de voz | Síntesis acústica; no definen las palabras del guion |

El estilo y el refuerzo pueden no ser compatibles con la salida expresiva v3/v4 según la adaptación existente en el conector; no se envían parámetros no soportados. La estabilidad puede cuantizarse y la velocidad se limita al rango aceptado. La intensidad dramática no se aplica a un guion literal de la misma forma que a una actuación expresiva. No se altera el ID de voz configurado.

En **Guion editorial → Directrices de personalidad enviadas a DeepSeek**, consulta qué ficha y directrices recibió el modelo. Un cambio de personalidad no reescribe un guion ya aprobado: regenera la pauta para que cambie su texto; la actuación autónoma y la síntesis de los siguientes turnos usan la ficha vigente. La reserva ya invalida turnos preparados mediante versiones de ambos perfiles.

## Continuidad narrativa

- Preproducción: objetivo de cada bloque, función dramática, entrada, salida, intensidad y distribución de intenciones. Los bloques editados recomputan estas notas. La revisión de JEV considera continuidad y personalidad sin añadir una petición adicional.
- Emisión: función dinámica del parlamento (gancho, desarrollo, puente, regreso del chat, cierre local, payoff). Se transmiten solo el punto actual y referencias acotadas a palabras anteriores. El objetivo editorial privado, el título de un próximo bloque y el resumen no entran en la adaptación.
- Preguntas: una pregunta final del propio programa puede persistir durante una interrupción de chat breve y se deja de considerar pendiente al publicar otra intervención del programa. Esto detecta continuidad estructural, no verifica semánticamente que la pregunta se haya resuelto. El ancla aprobada y el orden de la historia siempre prevalecen. Si el siguiente parlamento ya estaba precargado, se conserva la reserva y el puente del chat: no se cancela el audio por regenerar a toda costa.
- Cierre: puede recuperar palabras realmente pronunciadas en la apertura, aunque ya estén fuera del contexto reciente. No obliga a inventar coincidencias ni repetir la introducción.
- Estudio: monitor por bloque con intervenciones previstas y entregadas; con confirmación de reproducción solo cuenta audio efectivamente confirmado. El progreso no es una certificación semántica.

## Validación sugerida con IA real

1. Prepara dos guiones con el mismo título y apoyo. Configura Perlita con firmeza, iniciativa y competitividad altas en el primero, y bajas en el segundo. Guarda la ficha antes de regenerar. Compara las directrices archivadas y si cambian las razones, las entradas y las respuestas.
2. Repite con sensibilidad al miedo en una ficción de terror y con interrupciones en cero o altas. Para oír reacciones, activa la dinámica conversacional.
3. Emite con conversación autónoma; introduce un comentario después de una pregunta. Comprueba que el programa vuelve al punto del guion y que el monitor avanza al terminar cada audio.
4. Usa una pauta larga y observa la continuidad entre bloques y la referencia al comienzo en el cierre.

Las pruebas automatizadas certifican la conexión y el contrato de los parámetros, las restricciones y el monitor. La obediencia estilística de un LLM es probabilística; el resultado acústico también depende de la voz y el modelo. La 1.5.0 no requiere OBS, ni servicios adicionales, ni nuevas llamadas al LLM por turno. Aumenta de forma acotada el contexto de las llamadas existentes. No modifica guiones ya aprobados ni elimina memoria histórica. La certificación real de larga duración sigue pendiente para 2.0.0.
