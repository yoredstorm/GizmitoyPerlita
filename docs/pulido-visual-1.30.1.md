# 1.30.1 — Pulido visual sin alterar el motor

Continúa la arquitectura Guion → En vivo → Publicar de 1.30.0. Conserva la identidad, personalidades, orquestación, almacenamiento, API y transporte de audio.

- **Vista inmersiva y captura limpia:** diseño independiente de la cuadrícula del operador; cuando el chat está cerrado no reserva una columna. El escenario aprovecha la ventana, y los retratos y nombres no se pisan. Captura vertical con personajes escalonados, y horizontal con ambos juntos. Se conserva la opción de desactivar subtítulos.
- **Chat de la emisión:** desde Escaleta, Producción o Chat, la vista inmersiva muestra los comentarios aprobados cuando se activa Chat y oculta las herramientas de moderación. Al salir restaura exactamente la pestaña y el filtro del operador. No cambia la clasificación ni el estado de la cola.
- **Móvil:** cabeceras y pasos en una fila compacta durante la emisión, con Nuevo episodio accesible, controles de 44 px y nombres de personajes dentro del escenario. No se recrea el reproductor.
- **Moderación:** el contador de comentarios en revisión aparece en la navegación de Estudio, la pestaña Chat y el filtro Por revisar. Se actualiza con la cola del servidor y se oculta en cero; no incluye rechazados ni comentarios clasificados como aptos. No aparece en la captura limpia.
- **Código:** `app/static/studio-navigation.js` concentra navegación, teclado, filtros, cajón y notificaciones de moderación; `technical-panel.js` encapsula los paneles de costos y calidad, lectura de diagnósticos y análisis acústico. Sus dependencias son explícitas; `app.js` conserva el estado de emisión. No se cambia la lógica ni la valoración de proveedores.

## Pruebas

- `python -m unittest discover -s tests` y `for f in tests/*.mjs; do node "$f"; done`.
- `cd web && npm ci && npm run build` genera la misma aplicación servida por FastAPI.
- `scripts/check_studio_1301_browser.py`: 320, 360, 390, 820, 844, 1440 y 1920 px; aprobación/rechazo reales del backend demo, contador al cambiar de sección, recuperación de filtros, ausencia de herramientas de moderación en captura, proporciones sin columna invisible, retratos y etiquetas, subtítulos, navegador sin proveedor facturable. Se ejecuta también en CI.
- `scripts/check_presentation_browser.py`: navegación y vista inmersiva en once tamaños; modo limpio, controles, títulos largos, mezcla y continuidad del elemento de audio.
- `scripts/check_costs_browser.py` y `scripts/check_quality_1290_browser.py`: paneles técnicos, proyección y latencia sintética tras la separación de módulos.

No se consumen créditos de DeepSeek, JEV ni ElevenLabs. La audición real prolongada y la integración de OBS/TikTok con avatares quedan pendientes de validación; no es una versión 2.0.
