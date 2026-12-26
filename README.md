# Gizmito y Perlita · Podcast Lab

Primer MVP del proyecto independiente de streaming de **Gizmito y Perlita**.
Un simulador de podcast en español que conversa a partir de un tema y un texto guía, acepta comentarios con nombre y produce eventos de diálogo y actuación para un futuro escenario 3D.

## Arranque rápido

### Docker Compose

1. Copia `.env.example` a `.env` (opcional para el modo demo).
2. Coloca tus claves de Novita y TypeSafe en `NOVITA_API_KEY` y `JEV_API_KEY`. No subas ese archivo a GitHub.
3. Ejecuta:

```bash
docker compose up --build
```

Abre [http://localhost:8000](http://localhost:8000). El puerto se publica únicamente en la interfaz local.

### Python 3.12

```bash
python -m venv .venv
```

Activa el entorno (`source .venv/bin/activate` en Linux/macOS o `.\.venv\Scripts\Activate.ps1` en PowerShell) y ejecuta:

```bash
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Para cargar el archivo local con las credenciales, crea primero `.env` y añade `--env-file .env` al comando de Uvicorn. El modo demo funciona sin ninguna clave.

## Cómo probar

- Define el título, el texto de guía (separa apartados con líneas en blanco) y el número de intervenciones por apartado.
- Selecciona **Demo local** para probar el flujo sin gastos. Es una simulación determinista, no una IA ni un moderador real.
- Selecciona **IA real** cuando el servidor tenga ambas claves configuradas. Genera diálogos con Novita y usa JEV para evaluar estilos y comentarios.
- Crea el episodio y avanza manualmente o activa el modo automático. La opción de ritmo rápido espera aproximadamente un segundo entre turnos; la opción simulada estima el tiempo según palabras y el ritmo de voz.
- Envía un comentario con nombre; por ejemplo, Carlos preguntando si Gizmito tiene licencia para manejar moto.
- Si el director admite el comentario, ambos presentadores participan y luego el sistema retoma exactamente el apartado que quedó pendiente.
- Selecciona una intervención para revisar su voz, emoción, intensidad, gestos, reacción del oyente, cámara, decisión y JSON.
- Exporta el episodio completo antes de crear uno nuevo.

## Arquitectura del MVP

```mermaid
flowchart TD
  A[Guía del episodio] --> D[Director de programa]
  B[Comentarios simulados] --> D
  D <--> J[JEV TypeSafe]
  D --> L[DeepSeek vía Novita]
  L --> V[Validación del contrato JSON]
  V --> D
  D --> U[Podcast Lab]
  V -. Próxima fase .-> T[ElevenLabs y Three.js]
```

- FastAPI y Pydantic para API y contratos.
- HTML, CSS y JavaScript sin dependencias de compilación para el panel.
- Novita `deepseek/deepseek-v4.1-flash-1214` para crear el diálogo.
- TypeSafe `jev-latest` para decisiones tipadas; configura `JEV_MODEL` para fijar una versión. Se registra la versión efectiva devuelta por el proveedor.
- Director con estado por episodio y alternancia de personajes, guía dividida en apartados, cola de chat y pausa para retomar el tema.

Los dos personajes comparten el contexto de la conversación, manteniendo sus propias personalidades iniciales. Las características atribuidas a Perlita son provisionales y deben ajustarse con su dueño.

Más detalles en [docs/diseno.md](docs/diseno.md).

## Contrato de eventos

Cada intervención contiene el identificador de turno, hablante, oyente, acción, apartado actual, referencia al comentario, texto, actuación, voz, reacción del oyente, cámara y metadatos de los proveedores.

- Esquema completo: `GET /api/schema`.
- API interactiva: [http://localhost:8000/docs](http://localhost:8000/docs).
- Ejemplo de evento: [docs/turn-example.json](docs/turn-example.json).

La capa visual futura interpretará las enumeraciones para elegir clips de animación y configurar la voz. No se sintetiza audio en esta fase.

## Pruebas

```bash
python -m unittest discover -s tests -v
node --check app/static/app.js
```

Prueba real opcional, con las claves en `.env` (consume tokens):

```bash
python scripts/smoke_live.py
```

## Límites de esta versión

- Laboratorio para un operador local. No exponer a internet hasta implementar autenticación, aislamiento de sesiones, moderación reforzada y límites de costo.
- Episodios y comentarios en memoria de un único proceso; se pierden al reiniciar. Exportación JSON manual. PostgreSQL, Redis o un bus de eventos se incorporarán cuando se requiera persistencia o múltiples servicios.
- La selección de comentarios con JEV es probabilística; aun con filtros y validaciones, debe evaluarse antes de una emisión pública. Los comentarios rechazados no se envían a DeepSeek.
- La guía se divide por párrafos y tamaño en fragmentos. El avance se controla por cantidad de turnos; la cobertura semántica requiere revisión editorial.
- No incluye modelos 3D, ElevenLabs, OBS ni conexiones a plataformas de streaming.
- Los contadores de tokens corresponden a turnos confirmados. No son una factura y no incluyen intentos fallidos de generación.

## Referencias para integración

- [Novita AI API](https://docs.novita.ai/es/guides/llm-api-keys)
- [TypeSafe HTTP API](https://api.typesafe.ai/docs)
