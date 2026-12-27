# Director de escena · 1.0.5

La sonorización distingue un ambiente continuo de un efecto puntual. DeepSeek propone categorías, anclas literales, intensidad, alcance (`auto`, `moment`, `scene`, `stop`); el director valida y decide la variante local. El resultado se fija al publicar el turno, no al precargarlo, porque un comentario puede cambiar la secuencia prevista.

- Un ambiente narrativo en bucle y un efecto puntual como máximo. No se solapan dos efectos puntuales. El siguiente efecto se permite al menos 8 s después del inicio anterior; la misma variante no se repite hasta 30 s. Los descartes aparecen en el diagnóstico. No se insertan pausas por efectos rechazados.
- En el mismo bloque narrativo (o fragmento consecutivo de un relato), un ambiente puede continuar hasta 30 s, incluida la pausa editorial. Se conserva su fase y se evita reiniciar la misma atmósfera. Cambios de escena, comentarios, negaciones de ambiente y órdenes de silencio impiden continuar. Los fundidos de entrada/salida son suaves; entre turnos hay fundidos cortos de 180/240 ms para evitar cortes abruptos. Los turnos siguen siendo unidades de audio separadas: una demora de red puede producir un hueco audible.
- Se conservan los 120 MP3 existentes; se añaden dos montajes locales de 12 s para cada familia lluvia, viento, ambiente de sala, bosque, noche y tráfico. Se construyen con las variantes de ElevenLabs previamente almacenadas, no con nuevas peticiones. El catálogo registra la procedencia. `scripts/build_scene_beds.py` permite regenerarlos; `scripts/measure_sfx_clips.py` mide y calibra el catálogo. Son montajes, no grabaciones nuevas ni garantías de ausencia de costuras perceptibles.
- Web Audio mantiene un solo reloj de reproducción, con fuentes de bucle y fundidos exactos. FFmpeg usa la misma fase, ganancia, duración, fundidos y pausa cubierta. El MP3 limpio excluye las capas. No se añade Howler.js: su funcionalidad de reproducción/fundidos ya está cubierta y no se debe crear un segundo reloj de mezcla.
- Monitor: distingue ambiente y efectos, muestra formas de onda repetidas con fase real, continuidad, efectos rechazados y señal observada. La reproducción es independiente del monitor.

## Guion editable

Puedes utilizar marcas dentro del texto hablado al editar el guion previo y guardarlo. Ejemplos (categorías e IDs tal como figuran en la biblioteca):

    [amb:rain] Llovía sin parar. Nadie se atrevía a salir. [sfx:knock_02]
    Entramos a la habitación y dejó de llover. [amb:silencio]

El sistema elimina las marcas antes de enviar texto a la voz, convierte la posición en un ancla literal y valida el catálogo. Máximo un ambiente y un efecto por intervención. Las marcas manuales también respetan las reglas para no saturar. En la guía de origen sin editar no se interpretan como controles; usa el editor de guion. En guion automático, la IA usa el JSON estructurado sin etiquetas visibles. Las anclas se alinean a palabras con timestamps cuando están disponibles; si no, se aproxima su posición por duración.

## Verificación

    python -m unittest discover -s tests -q
    node tests/test_audio_monitor_104.mjs
    node tests/test_operation_progress.mjs

Las pruebas del director incluyen mezcla real FFmpeg con ambiente en bucle y exclusión de mezcla limpia, continuidad de fase, enfriamiento, cambios de orden de precarga, catálogo y marcas manuales. Las pruebas JS usan un reloj de audio simulado para validar la programación de fuentes y presentación del monitor; el oído del operador y las políticas de reproducción del navegador siguen requiriendo comprobación en el estudio real.
