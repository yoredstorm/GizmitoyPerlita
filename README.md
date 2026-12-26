# Gizmito & Perlita · Estudio

Proyecto independiente de podcast autónomo en español. Configura una guía, deja que los hermanos conversen, simula comentarios de espectadores, escucha sus voces de ElevenLabs y revisa los datos que podrán controlar el futuro escenario 3D.

**Versión 0.2:** estudio de producción rediseñado, fichas de personajes editables, memoria de espectadores por presentador, archivo persistente de episodios y síntesis de voz con sincronización.

## Actualizar y arrancar

En el repositorio ya clonado:

```bash
git pull origin main
```

Copia `.env.example` a `.env` si aún no existe. Si ya tienes un `.env`, añade solo las nuevas variables, conservando tus claves existentes.

```dotenv
NOVITA_API_KEY=
NOVITA_MODEL=deepseek/deepseek-v4.1-flash-1214
JEV_API_KEY=
JEV_MODEL=jev-latest
ELEVENLABS_API_KEY=
ELEVENLABS_MODEL=eleven_multilingual_v2
PODCAST_DATA_DIR=data
```

Las claves se configuran únicamente en el servidor. **No compartas ni subas el archivo `.env`.**

### Docker Compose

```bash
docker compose up --build -d
```

Abre [http://localhost:8000](http://localhost:8000). El puerto se publica únicamente en localhost.

El volumen Docker `podcast_data` conserva SQLite y los audios entre reconstrucciones y reinicios. `docker compose down` conserva esos datos. **No uses `docker compose down -v` si deseas conservar el historial y las fichas.** Haz copias de seguridad del volumen antes de migrar la instalación.

### Python 3.12

```bash
python -m venv .venv
```

Activa el entorno (`source .venv/bin/activate` en Linux/macOS o `.\.venv\Scripts\Activate.ps1` en PowerShell).

```bash
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --env-file .env
```

Omite `--env-file .env` si deseas usar la demo sin claves. La base local se crea en `data/podcast.sqlite3` (o en `PODCAST_DATA_DIR`).

## Las cuatro secciones

| Sección | Funcionalidad |
|---|---|
| **Estudio** | Pauta, cabina, manual/automático, chat, escaleta, reproducción de audio, inspector de actuación y exportación JSON. |
| **Personajes** | Edita las fichas de identidad, personalidad, estilo, relación y límites. Ajusta voz, velocidad, estabilidad, similitud y expresividad. Prueba una muestra antes de guardar. |
| **Audiencia** | Lista de espectadores conocidos, número de comentarios atendidos y respuestas por personaje. Consulta el historial o elimina el recuerdo del espectador. |
| **Episodios** | Consulta programas anteriores y retoma los que quedaron pendientes. |

Los cambios guardados de personalidad se aplican a **la siguiente intervención**. La versión de la ficha y los ajustes concretos de voz quedan registrados en cada evento. Los audios ya generados se conservan con la configuración original.

## Voz

| Personaje | Voice ID |
|---|---|
| Gizmito | `cQIBhnciTWugZAxX52uW` |
| Perlita | `2CGcaXd1E04jesxY7nfq` |

La voz usa ElevenLabs `eleven_multilingual_v2` de forma predeterminada; es configurable mediante `ELEVENLABS_MODEL`. Los IDs se pueden editar en las fichas. La síntesis usa el contrato [Create speech with timing](https://elevenlabs.io/docs/api-reference/text-to-speech/convert-with-timestamps), obteniendo MP3 y marcas de tiempo por carácter.

Activa **Voces** al preparar un episodio o durante el programa. La reproducción automática espera el fin del audio y la pausa indicada antes de iniciar el siguiente turno. Si ElevenLabs falla, el texto queda guardado: puedes reintentar la voz o desactivar las voces para seguir conversando. El audio se almacena localmente por episodio y turno; reproducirlo de nuevo no vuelve a consumir créditos. Probar una muestra de voz o generar un audio que aún no existe sí consume créditos.

Las voces de biblioteca necesitan los permisos correspondientes en la cuenta de ElevenLabs. Las dos voces elegidas fueron verificadas mediante síntesis real con la suscripción Creator.

## Cómo probar la memoria

1. Crea un episodio en **Demo local**, sin voces, o selecciona IA real si ya configuraste Novita y JEV.
2. Inicia la conversación y envía un comentario con nombre, por ejemplo Carlos. Espera las dos respuestas.
3. Selecciona «Nuevo episodio», prepara otro y vuelve a comentar como Carlos. También funciona con variaciones de mayúsculas y espacios.
4. En el inspector revisa `audience_recall`. Cuando el presentador ya le respondió antes, `known_by_speaker` es verdadero; cuando solo su compañero lo conoce, se distingue el recuerdo compartido.
5. Abre Audiencia y consulta los mensajes, las respuestas de cada personaje y el episodio donde se produjeron.
6. Reinicia el servidor para comprobar que el historial, las fichas y los episodios siguen disponibles.

En este simulador el espectador se identifica mediante su nombre normalizado. La futura integración de chat utilizará el ID estable de cada plataforma. Los recuerdos de demo e IA real se guardan por separado, y los comentarios rechazados u omitidos no se registran en memoria.

## Arquitectura

```mermaid
flowchart TD
  A[Guía y comentarios] --> D[Director del programa]
  D <--> S[(SQLite)]
  D <--> J[JEV]
  D --> L[DeepSeek vía Novita]
  L --> V[Validación JSON]
  V --> S
  V --> T[ElevenLabs]
  T --> S
  S --> U[Estudio y reproductor]
  T -. "Siguiente fase" .-> R[Animación 3D]
```

- FastAPI, Pydantic y frontend web sin dependencias de compilación.
- Novita para diálogo, JEV para elegir estilo y evaluar comentarios.
- SQLite para perfiles versionados, episodios, memoria de espectadores y caché de MP3.
- ElevenLabs para síntesis por turno con tiempos de caracteres.
- Un único proceso local. Los errores de proveedor no avanzan el estado del director ni eliminan el diálogo ya confirmado.

Más detalles en [docs/diseno.md](docs/diseno.md).

## Contrato de eventos 1.1

Cada intervención contiene hablante, oyente, acción, apartado, referencia al comentario, actuación, voz, cámara, decisión, versión de personalidad, plan efectivo de voz, memoria y metadatos de audio cuando se ha generado.

- Esquema: `GET /api/schema`.
- API interactiva: [http://localhost:8000/docs](http://localhost:8000/docs).
- Ejemplo: [docs/turn-example.json](docs/turn-example.json).
- Audio: `GET /api/episodes/{id}/turns/{index}/audio`.
- Tiempos: `GET /api/episodes/{id}/turns/{index}/audio/alignment`.

## Pruebas

Pruebas locales sin créditos:

```bash
python -m unittest discover -s tests -v
node --check app/static/app.js
```

Prueba opcional de los proveedores reales (consume créditos, necesita claves en `.env`):

```bash
python scripts/smoke_live.py
python scripts/smoke_voice.py
```

## Límites actuales

- Estudio local para un operador. Antes de exponerlo a internet se requiere autenticación, aislamiento de sesiones, moderación reforzada, límites de almacenamiento y control de gasto.
- La memoria conserva exclusivamente respuestas a comentarios aceptados; olvidar un espectador borra sus recuerdos reutilizables, pero mantiene las transcripciones de episodios por separado.
- La moderación de JEV es probabilística. La demo utiliza reglas deterministas para probar el flujo, sin moderación real.
- El avance de la guía se controla por apartados y cantidad de turnos. La cobertura semántica requiere evaluación editorial.
- La síntesis entrega audio por intervención completa. No es todavía un flujo incremental de audio ni una transmisión pública. Se registra la latencia real de las llamadas.
- No incluye visemas, personajes 3D, OBS ni conectores de chat real. Los tiempos por carácter son el insumo para la próxima fase de sincronización labial.
- La velocidad, estabilidad y expresividad son ajustes efectivos de ElevenLabs. La emoción, el tono y la altura descriptiva también viajan en el JSON para la futura actuación. La API no garantiza una emoción o altura exacta solo con estos metadatos.
- Los tokens y duraciones corresponden a intervenciones confirmadas. No son una factura ni incluyen intentos fallidos.
