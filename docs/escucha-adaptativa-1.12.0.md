# 1.12.0 · Escucha adaptativa y madurez conversacional

## Qué cambia

La versión 1.11.0 introdujo complicidad, callbacks y devolución de palabra. 1.12.0 trabaja sobre esa base, sin sustituir el director, el buffer ni la pauta aprobada. Solo se aplica al Estudio libre:

- **Escucha con referente:** cada oportunidad en el cuerpo del programa tiene un ancla literal, hablante, turno y procedencia. El director distingue responder una pregunta, considerar una postura, acompañar una emoción, desarrollar un pensamiento propio, conectar con un detalle o regresar del chat. El escritor no tiene que repetir el ancla: tiene que mostrar que importa a la respuesta. Las preguntas pendientes y hechos vigentes tienen prioridad.
- **Dinámica emocional:** una memoria breve y acotada de calidez, curiosidad, miedo e impaciencia decae hacia la base derivada de cada perfil. Las emociones e intenciones del otro influyen en la reacción según empatía, apertura, paciencia y sensibilidad; no se copia la misma emoción por defecto. Los valores son dirección artística, no diagnóstico. El cálculo de prebuffer es una previsión; el panel utiliza únicamente escenas publicadas/confirmadas según configuración. Un audio de réplica solo es evidencia cuando hay confirmación y pista en el timeline; no se afirma que el público lo oyera físicamente.
- **Desvío espontáneo acotado:** un exchange elegible puede recoger una observación o desacuerdo lateral en la propia intervención y conectar con el tema. No se habilita en hechos obligatorios, terror, material sensible o preguntas pendientes. No añade slots ni revela próximos puntos. Los callbacks de 1.11 conservan su fuente y cooldown.
- **Actuación:** la dirección adapta con moderación los valores por defecto (energía y ritmo) a la reacción y permite una pausa justificada al reconsiderar, respetando los controles de voz. El modelo conserva su elección de interpretación, respiración/risas pertinentes y el motor mantiene sus límites existentes. No se generan efectos ni voces extra por cuota.
- **Revisión y medición:** JEV devuelve una señal opcional de conexión en la misma petición. No se confunde con su veredicto de fidelidad, ni se contabiliza la propuesta si se usó el respaldo. El informe distingue audio guardado y emisión confirmada, réplicas con pista y recibo, p90 y número de muestras de espera medida. No es una certificación acústica. Una respuesta sin el campo nuevo sigue siendo compatible.

Los perfiles no se modifican, no se cambia la cadencia de prefetch ni se agrega llamada de generación/revisión; los payloads tienen información adicional. El modo sin audio no se presenta como voz oída. Los turnos y archivos anteriores cargan con los campos nuevos opcionales.

## Prueba de aceptación A/B (audio real)

Conserva las voces, guía, fichas, modelos, modo Estudio libre, ritmo y ajuste de actuación. Compara 1.11.0 y 1.12.0 en un entorno de prueba que disponga de las claves de los proveedores; no cambies todo a la vez. Reutiliza el audio guardado cuando sea posible.

Guía ficticia: «El paraguas de cocina». Una gotera, un colador invertido, Perlita propone una interpretación inesperada. Gizmito responde a su objeción y luego vuelve al relato. Después de varios intercambios se retoma el detalle si aporta algo. Contrasta además una pregunta sin respuesta (no inventar causa) y un tema factual donde no deba desviarse.

Escucha dos fragmentos equivalentes sin mirar la pantalla, sin identificar la versión al oyente. Registra 1–5 por dimensión; no es un puntaje generado automáticamente:

1. Entiendo la historia sin ver la pantalla.
2. Distingo quién tiene qué postura y personalidad.
3. La intervención inesperada cambia lo que dice el otro, de forma concreta.
4. Las pausas, respiraciones, humor y cambios emocionales parecen oportunos, no repetidos.
5. La conversación retoma el tema sin sonar a lectura.

El panel de evaluación incluye cinco criterios de audición humana con notas de 1–5 y comparación contra otra audición guardada en el mismo navegador. No se rellenan automáticamente ni se envían al servidor. Para comparar instalaciones o versiones separadas, conserva manualmente los datos. Anota fecha, SHA, proveedores/modelos, duración escuchada, qué línea funcionó o falló, Libres/Respaldo, conexión revisada por JEV (sin veredicto no equivale a débil), p90/muestras de espera y si se reprodujo completo. Si solo se oyó texto de respaldo, no atribuir su estilo al escritor espontáneo. Si la voz sigue rígida pero el texto es bueno, comparar la voz y dirección actoral; si los gaps aparecen solo en directo, revisar la reserva. Una muestra no demuestra naturalidad de todos los episodios. No ejecutar síntesis pagada desde las pruebas automatizadas.

## Suite

```sh
python -m unittest discover -s tests -q
for f in tests/*.mjs; do node "$f" || exit; done
```

Las pruebas locales verifican el contrato, perfiles opuestos, respuestas estructurales, compatibilidad de respaldos y la medición de recibos. Se usa FFmpeg real en las pruebas de mezcla existentes, pero las respuestas de DeepSeek/JEV y ElevenLabs son fixtures cuando se ejecuta la suite sin claves.
