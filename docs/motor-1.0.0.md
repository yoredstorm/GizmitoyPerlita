# Motor de podcast 1.0.0 (audio)
 
## Alcance
Esta versión cierra la primera etapa de audio y texto. No integra OBS ni render de imágenes/3D. Novita y JEV siguen siendo el generador y director; ElevenLabs conserva las dos voces del editor. No se cambia la arquitectura a servicios externos adicionales.

### Estudio
- **Conversación fluida**: estado emocional continuo de cada personaje, opciones de toma/cesión de turno (en pauta libre), control de repetición y parámetros de personalidad del editor. El guion aprobado sigue siendo la autoridad editorial; en modo autónomo permite improvisar sobre el punto aprobado. Las reacciones sonoras respetan límites de frase y una sola voz a la vez.
- **Dirección sonora local**: 48 MP3 de ElevenLabs, cuatro variantes de 12 categorías. La carpeta `app/assets/sfx/` contiene el manifiesto, duración, hash, procedencia y los MP3 originales procesados (limitador y fades). La selección usa el texto que se hablará, el género y la historia reciente, evita reiterar una misma categoría consecutivamente y rota las variantes, incluso entre episodios emitidos. No genera sonidos online. Se pueden probar en la biblioteca. Un efecto como máximo por turno; efectos y ambientes acompañan la voz, no son intervenciones habladas.
- **Actuación vocal**: indicaciones expresivas por frase cuando el modelo y el texto devuelven límites válidos, en una petición de TTS. Atenuación de voces fuertes mediante análisis FFmpeg local (objetivo -19 LUFS, techo de pico estimado -1 dB), sin amplificar susurros. Mezcla de monitor con cuatro controles y paneo de voces; los MP3 exportados y la salida de servidor son mono para mantener compatibilidad. Los controles del monitor no alteran la mezcla exportada.
- **Memoria**: por identidad estable y plataforma; un comentario entrante no cuenta como respondido hasta la confirmación de reproducción (episodios nuevos con voz). Memoria ficticia entre episodios optativa y separada de recuerdos de audiencia. Los episodios anteriores sin confirmación conservan su historial.

### Reserva y estación de audio
Reserva adaptativa de 40–90 s objetivo, con métricas de latencia, déficit y estado. Los episodios cortos pueden iniciar con todo el audio restante listo aunque sea menor al objetivo. Texto y audio se preparan anticipadamente; los comentarios se atienden en límites editoriales mientras el audio en curso continúa. Cada escena preparada dispone de un identificador de contenido, no de una posición de cola mutable. Se contrasta ese ID al precargar y confirmar reproducción.

Abre **Emisión de audio desde el servidor** en la cabina. Con Voces y Anticipar habilitados, elige iniciar ahora o una fecha/hora local; al empezar el servidor espera la reserva, genera al ritmo de consumo y transmite MP3 en tiempo real mediante HTTP. El botón Escuchar abre el stream; cerrar la página no detiene la estación. La estación bloquea el transporte local para evitar dobles publicaciones. La programación y los turnos se guardan en SQLite; tras reinicio se restaura una estación activa. Pausar/reiniciar a mitad de turno puede repetir ese último turno sin regenerar su voz; no se inventan recibos de reproducción. El servidor confirma emisión, no recepción de cada cliente.

Endpoints:
- POST `/api/episodes/{id}/broadcast/start` con `{}` o fecha ISO con zona: `{"scheduled_at":"2026-12-27T20:00:00-05:00"}`.
- GET `/api/episodes/{id}/broadcast` (estado, reserva y oyentes).
- GET `/api/episodes/{id}/broadcast/stream` (MP3).
- POST `/api/episodes/{id}/broadcast/pause`.
- GET `/api/sounds` (catálogo local).
- POST `/api/episodes/{id}/chat-ingress`, autenticado con `Authorization: Bearer <PODCAST_CHAT_TOKEN>`. Ejemplo de cuerpo: `{"platform":"youtube","viewer_id":"channel-123","external_id":"msg-456","name":"Ana","text":"¿Qué pasó con el juguete?"}`. Repetir ID de mensaje por plataforma devuelve el mismo comentario.

Los conectores autenticados a YouTube/Twitch/TikTok se dejan para una fase posterior: la entrada genérica ya puede recibirlos. La aplicación está diseñada para el operador local, conserva el bind de Docker a 127.0.0.1; no exponer el estudio directamente a Internet. Un despliegue público necesita autenticación del operador, cuotas, moderación y empaquetado del stream en su infraestructura.

### Validación
`python -m unittest discover -s tests -v` incluye una simulación acelerada equivalente a más de 30 minutos de diálogo con latencia TTS variable, comentarios y confirmaciones; los proveedores se simulan. Incluye test de MP3 real y biblioteca, identidad de audio, memoria y ciclo de emisión. El smoke de interfaz `CHROMIUM_PATH=/usr/bin/chromium python scripts/smoke_engine_100.py` utiliza un MP3 real con voz simulada, FFmpeg y Chromium. No se incurre en llamadas pagadas durante las pruebas. Una emisión real continua de 30–60 min con servicios comerciales debe certificarse en el entorno del operador antes de una emisión pública.
