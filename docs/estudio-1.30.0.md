# 1.30.0 — Estudio en tres pasos

No cambia el orquestador, la API ni el comportamiento del audio. Reorganiza la arquitectura de información y la jerarquía visual de la interfaz React.

- **Menú:** Episodios, Estudio, Presentadores, Audiencia y Datos técnicos. En celular hay cuatro destinos y Audiencia / Datos técnicos viven en Más. Al abrir, entra en Estudio si hay un episodio en curso y en Episodios si no lo hay. Un episodio terminado restaurado abre Publicar.
- **Estudio:** tres pasos con los ids `prepare`, `live` y `review`: Guion, En vivo y Publicar. La cabecera muestra título, estado y Nuevo episodio. Mezcla deja de ser pestaña; `#tab-audio` abre la Consola de audio, que permanece montada.
- **Guion:** una columna de hasta 720 px. El taller de ideas va antes del material. Motor en una línea discreta. El resto queda en Ajustes avanzados. Preparar episodio es la acción principal.
- **En vivo:** escenario y panel con Chat, Escaleta y Producción. Emitir, Pausar y Siguiente turno viven solo en el reproductor. El productor por lote se abre en un diálogo ancho. La consola de mezcla, el monitor y la biblioteca de efectos están en el cajón Consola de audio.
- **Publicar:** entrega primero, transcripción legible y resumen corto. Costos, calidad, inspector, JSON y diagnóstico pasan a Datos técnicos, sin duplicar ids.
- **Episodios:** pestañas Biblioteca y Memoria.
- **Validación:** `python -m unittest discover -s tests`; cada `tests/*.mjs`; `cd web && npm ci && npm run build`; scripts de navegador de `.github/workflows/ci.yml` y `scripts/check_presentation_browser.py`. Ensayo sin claves de IA.
