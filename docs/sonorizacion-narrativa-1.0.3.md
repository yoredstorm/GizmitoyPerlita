# Sonorización narrativa 1.0.3

La biblioteca pasa de 12 a 30 familias, con cuatro variantes originales en cada una (120 MP3 locales, 72 nuevos). Los nuevos efectos se generaron una sola vez con ElevenLabs Text to Sound v2 y se descargaron, adaptaron a mono y calibraron por sonoridad y pico. Su procedencia, prompt y SHA-256 constan en `app/assets/sfx/manifest.json`. No se generan nuevos efectos cuando se emite el episodio.

Nuevos recursos: puertas al abrir y cerrar, arañazos, ladridos, gemidos caninos, juguete chillón, placas de collar, plato/croquetas, reloj, objeto cayendo, interruptor, agua, bosque/aves, noche/insectos, tráfico, moto, teléfono vibrando y tensión ambiental no musical.

## Cómo decide el motor
1. DeepSeek recibe la paleta y ejemplos de uso durante el desarrollo, no solo apertura/cierre. El guion contiene categorías y citas literales, momento e intensidad.
2. Al preparar el guion, el director comprueba anclas, negaciones, hipótesis, categoría y densidad. Si el modelo dejó un bloque sin sonido pero una línea contiene una acción audible concreta, puede añadir un refuerzo local; no existe cuota de efectos y los temas factuales no se dramatizan. La edición posterior conserva el silencio explícito.
3. En podcast autónomo, la intención sonora aprobada viaja con el punto editorial. Una nueva frase necesita su propia ancla; solo se reutiliza una cita que sobreviva literalmente. En el diálogo libre se puede rescatar una acción explícita usando las mismas reglas sin otra llamada.
4. La ventana de cuatro parlamentos de desarrollo admite hasta tres efectos en relato, dos en casual/comedia y uno en factual/debate, sin forzar el máximo. Se evita repetir ambientes y efectos de cabina. Dos cues en una línea requieren anclas suficientemente separadas.
5. La reproducción usa timestamps de ElevenLabs. Si la normalización no coincide carácter a carácter, busca palabras contiguas únicas con tiempos reales. Sin coincidencia segura se omite el efecto interior. Nunca se estima por proporción de caracteres.
6. Una capa sonora a la vez; un único descanso acústico deliberado por turno, más largo en narración de ficción. Los efectos que coinciden con voz se atenúan, y los ambientes tienen su propia calibración baja. La mezcla en vivo y las exportaciones conservan la misma planificación; la exportación limpia sigue sin efectos.

El estudio muestra la cantidad de efectos previstos y cuántos pertenecen al desarrollo. El operador mantiene el control de presencia sonora y la biblioteca de escucha previa. El seguimiento editorial de 1.0.2 también muestra el procesamiento local de sonido. No hay música nueva, OBS ni cambios a las voces.

Para comprobar la mejora, prepara o regenera un episodio de ficción con acciones diversas y revisa la dirección sonora antes de aprobar; los efectos de episodios ya emitidos se conservan.
