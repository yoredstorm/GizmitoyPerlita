# Calidad operativa, límites y acceso · 1.29.0
## Medición
En **Estudio → Registro → Calidad operativa** se muestran p50/p90/p95 y número de muestras de cada proveedor y etapa, errores y cancelaciones, tiempo desde recepción del chat hasta clasificación, revisión humana, primer turno publicado, primera voz iniciada y última voz confirmada. El tiempo de llamada incluye cola local, transporte y reintentos. El dato medido en estado real se mantiene separado de una demo; una demo con voz externa sí puede consumir esa API. Si falta timestamp se muestra ausencia de muestra, nunca cero. Un recibo del servidor indica emisión, no prueba de que un oyente individual haya escuchado. Costos por hora proceden de la misma contabilidad estimada de 1.26.1.

Transporte: retraso máximo del reloj, esperas intencionales, recuperaciones, reintentos, oyentes lentos y faltantes de reserva. Se guardan los últimos resúmenes de sesiones. GET /api/episodes/{id}/quality no consume créditos ni revela texto de audiencia, claves o prompts.

Se limita el número de estaciones activas por proceso (2 por defecto) y de oyentes por estación (25); configurables. Al alcanzar cupo se devuelve error explícito y no se cancela una emisión ajena para abrir otra. El almacenamiento SQLite y el orquestador son **monoproceso**: no iniciar múltiples workers Uvicorn sobre el mismo volumen; no equivale a escalabilidad distribuida. Para alta concurrencia, usar proxy/CDN o estación externa adecuada tras la validación real. No se implementa 2.0.

## Seguridad de acceso
Compose sigue publicando solo en 127.0.0.1. En uso local habitual no se agrega contraseña. **Si se expone la cabina a Internet, no publicar el puerto del contenedor directamente**. Usar un proxy HTTPS con límites, firewall y autenticación de productor; activar explícitamente en el .env local:

    PODCAST_REQUIRE_AUTH=1
    PODCAST_ADMIN_USER=producer
    PODCAST_ADMIN_PASSWORD=  # establecer un valor aleatorio, >=16 caracteres
    PODCAST_ALLOWED_ORIGIN=https://tu-dominio.example
    PODCAST_PUBLIC_STREAM=0

No subir el .env. Cuando el modo privado está activo, falta o es inválida la credencial => 503 sin acceso. Basic Auth en navegador exige TLS; no se registra en URL ni traza. Se protegen interfaz, API, archivo y acciones; se comprueba origen de escrituras, se acotan cuerpos HTTP a 1 MiB, y se desactiva caché en respuestas privadas. La salud /healthz devuelve solo estado, sin contenido de episodios ni configuración. Los conectores externos de comentarios siguen utilizando su PODCAST_CHAT_TOKEN independiente, no la contraseña del productor. Solo si se quiere hacer deliberadamente público el audio, PODCAST_PUBLIC_STREAM=1 exime GET del stream; el resto sigue privado. No es un portal multitenant, ni reemplaza WAF, rate limits, TLS, gestión de usuarios/secretos ni auditoría de intrusión. Cambios de entorno requieren reconstruir/recrear sin eliminar volumen.

## CI
GitHub Actions ejecuta build React, pruebas Python y JavaScript y pruebas Chromium en una instancia aislada de demo; no utiliza secretos de producción ni solicita TTS real. El smoke de transporte corta dos conexiones y comprueba que vuelven a unirse. El ensayo local de 65 segundos se conserva para comprobaciones largas; CI usa 12 segundos.
La versión 2.0 se reserva para una emisión real de 60–90 minutos, evaluación de escucha, costo real comparado con el panel del proveedor, fallos deliberados en entorno TEST y observación de la red/OBS/TikTok. No se declara una certificación de seguridad o disponibilidad por pasar CI.
