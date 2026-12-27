# Producción de cabina · 1.1.0

Desde el formulario de un episodio nuevo, activa **Dirección sonora inteligente**, **Generar voces con ElevenLabs** y elige **Producción de cabina**. El valor por defecto del formulario es Automática.

- **Automática**: público simulado en casual/comedia/preguntas; bienvenida y despedida en cuentacuentos y relatos; sin producción de público adicional en terror, debate y factual.
- **Podcast con público · en vivo**: cortinas, ambiente de estudio muy discreto y reacciones justificadas. En terror, debate, factual y lectura/adaptación literal se limita a las cortinas, aunque se elija este modo.
- **Público solo en apertura y cierre**: las dos cortinas, sin reacciones de público durante el programa.
- **Sin producción adicional de público**: conserva la dirección narrativa anterior. Las anotaciones originales y sonidos de cabina previos siguen disponibles. Los episodios guardados y clientes de API que no envían `audience_mode` conservan este modo para compatibilidad.

El público es una ambientación ficticia generada, no un grupo de espectadores ni una indicación de aprobación real. No se disparan reacciones en respuestas a comentarios; los temas tristes, sensibles y factuales priorizan la voz.

## Audio

- **Apertura**: el director garantiza un aplauso de bienvenida aunque el LLM no anote efectos. Se reserva 1.1 s antes de la voz, con fade-in de 180 ms. El aplauso puede ocupar hasta 4.2 s en total. Entre los 0.75 y 1.1 s su ganancia baja al 28 % (aprox. −11 dB); luego se desvanece, dejando el saludo en primer plano. Funciona con cualquiera de los dos presentadores.
- **Desarrollo**: el ambiente del estudio se mantiene bajo (objetivo RMS aproximado −36 dBFS), en bucle y con continuidad de fase; las atmósferas narrativas específicas tienen prioridad. Se aplica el máximo de 30 s del director de escena. Las risas, sorpresa y celebraciones requieren una anotación semántica válida o señales fuertes en la actuación; respetan 18 s entre las reacciones de público y las reglas globales de 8 s/30 s. No son un relleno obligatorio ni una pista de risas continua.
- **Cierre**: aplauso especial que entra suavemente 250 ms antes de terminar la despedida y permanece hasta 3.8 s después de la voz, con fade-out. Como cortina editorial garantiza la clausura y no depende del cooldown de las reacciones del desarrollo.
- No se añade música ni una tercera capa; se mantiene un ambiente y un efecto simultáneos, además de las locuciones que ceden el turno. Los fundidos, las posiciones y los niveles se guardan con el turno (incluidos los precargados) y se utilizan en Web Audio y FFmpeg. El MP3 **en vivo** incluye las cortinas; el MP3 **limpio** conserva solo las voces. El monitor representa la envolvente de las cortinas y mide la señal del bus.

## Biblioteca

Los 132 archivos previos se conservan. Se incorporan 28 nuevas variantes generadas con `eleven_text_to_sound_v2`, cuatro por categoría:

| Categoría | Uso | Duración aproximada |
|---|---|---:|
| audience_open | Apertura | 7 s |
| audience_close | Cierre | 7 s |
| audience_applause | Aplausos puntuales | 2–3 s |
| audience_laugh | Remate cómico | 3.5 s |
| audience_gasp | Sorpresa | 2.5 s |
| audience_cheer | Logro o celebración | 3.5 s |
| audience_room | Ambiente continuo de estudio | 12 s |

Las grabaciones nuevas se masterizaron localmente con compresión moderada (excepto ambiente), normalización RMS y control de picos; la ganancia se vuelve a calcular según el fragmento reproducido. El manifest registra el ID de generación, el hash de origen, el procesamiento, el hash de cada MP3 final y los niveles medidos. La rotación conserva las distintas variantes. No hay peticiones de generación de efectos ni consumo de créditos SFX en emisión; las voces y los LLM conservan su consumo habitual.

## Verificación

```bash
python -m unittest discover -s tests -q
node tests/test_audio_monitor_104.mjs
node tests/test_operation_progress.mjs
CHROMIUM_PATH=/ruta/a/chromium python scripts/smoke_studio_audience_110.py
```

Las pruebas incluyen FFmpeg real, cortes de escena, protección de formatos serios, elección contextual y cooldown, mezcla limpia, reloj Web Audio simulado y waveform de la envolvente. El smoke opcional de navegador necesita un binario Chromium instalado y usa voces sintéticas de prueba para no consumir créditos. La validación perceptual con las voces reales sigue siendo responsabilidad de una escucha en el estudio.
