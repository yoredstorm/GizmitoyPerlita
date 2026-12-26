# Diseño inicial

## Identidad

| Personaje | Personalidad inicial | Forma de conversar |
|---|---|---|
| Gizmito | Cariñoso, tranquilo, protector, miedoso en algunas situaciones; disfruta viajar en moto | Tierno, humor tímido y a veces sarcástico |
| Perlita | Curiosa, traviesa y cariñosa (propuesta artística) | Respuestas rápidas, cuestiona a su hermano sin humillarlo |

Las personalidades se encuentran en `app/providers.py`. Las historias imaginadas deben identificarse como ficción y los datos desconocidos se reconocen como tales.

## Director del programa

1. Bienvenida.
2. Narración o réplica, según la guía y el contexto de los últimos turnos.
3. Si hay comentario pendiente y terminó el periodo de espera, JEV evalúa si aporta al programa y si es apropiado.
4. Un comentario aceptado ocupa dos intervenciones, una por personaje.
5. Retorno a la misma posición de la guía.
6. Se exige al menos un turno de guía adicional (cuando queden apartados) antes de aceptar otro comentario.
7. Cierre al recorrer la totalidad de apartados.

La alternancia, el avance de los apartados y el cierre son reglas del backend. JEV no puede modificar esos estados. El contador no avanza durante las respuestas del chat. Se conserva el comentario aceptado durante ambas intervenciones.

## Eventos v1.0

- `speaker`, `listener_character`: identidad del presentador y del oyente.
- `dialogue.text`: texto hablado. Sin instrucciones ni acotaciones.
- `dialogue.voice`: tono, velocidad relativa, altura descriptiva, energía y pausa.
- `dialogue.performance`: emoción, intensidad, gesto, objetivo de mirada, orejas y cola.
- `dialogue.listener`: reacción silenciosa del otro personaje.
- `dialogue.camera`: plano recomendado.
- `decision`: acción elegida, veredicto del comentario, confianza y probabilidades cuando las reporta JEV, o razón de regla determinista.
- `dialogue_model`, `*_latency_ms`, `*_tokens`: observabilidad del turno confirmado.

Los valores de actuación son un contrato abstracto y estable. En las fases siguientes habrá adaptadores a ElevenLabs y a las capacidades reales del rig, incluyendo visemas. La altura y energía no presuponen que ElevenLabs tenga campos homónimos.

## Flujo de errores

Si un proveedor falla, se informa al operador y se detiene el modo automático. No se confirma el turno ni se mueve el cursor. Puede reintentar manualmente sin perder el comentario u apartado pendiente. El diálogo se valida con Pydantic y recibe un segundo intento si su JSON no cumple el esquema.

Los nombres y comentarios se tratan como datos del espectador. El frontend los muestra usando `textContent` y el texto generado se valida y limita. La moderación por IA puede equivocarse: para producción se requerirá una capa adicional y controles de parada de emergencia.

## Evolución

1. Validar conversaciones y personalidades con episodios de 10–30 minutos, incluyendo pausas, repeticiones y comentarios complejos.
2. Incorporar planificación de temas, memoria persistente, resumen de contexto y evaluación de cobertura de la guía.
3. Añadir audio con ElevenLabs junto con los marcadores temporales de voz.
4. Preparar modelos 3D de ForgeGUI/Blender, rig cuadrúpedo y render Three.js.
5. Integrar chat real, OBS, cámaras, moderación, métricas y presupuestos por sesión.
