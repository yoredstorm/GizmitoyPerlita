# Cabina de podcast · UX/UI 1.23.1

El cambio es de presentación y organización; no cambia el motor 1.23.0 ni
los contratos de la API. En el primer acceso, Podcast dialogado / Estudio libre
es el formato inicial; los episodios existentes restauran su configuración.

## Áreas de trabajo

- Preparar: título, material, formato básico. Taller de ideas, formato y ritmo,
  voces/ambiente, dirección avanzada y pausas comerciales plegables.
  Tras preparar una pauta validada se abre automáticamente Cabina; si falta
  aprobación, se muestra la pauta en Preparar. Las promociones siguen siendo
  los mismos campos API (hasta dos).
- Cabina: dos personajes destacados, parlamento activo, reproducción, reserva,
  chat y agenda. Ir al chat en móvil. El estado del servidor distingue
  programado, calentando, al aire y recuperación.
- Mezcla: monitor multipista de audio, biblioteca de efectos, controles de
  ganancia y emisión del servidor. Los reproductores no se desmontan al
  navegar, por lo que cambiar área no detiene una emisión.
- Registro: transcripción, inspector, contrato JSON plegable, métricas,
  diagnóstico de autonomía, exportación y calidad acústica.
  Actividad de preparación permite recuperar el seguimiento completado.
- Personajes: selector individual o comparación, identidad, rasgos, voz y
  laboratorio en secciones plegables; todas las opciones conservan su sentido.
- Audiencia y Episodios: vistas separadas. Se corrige el ID duplicado
  audience-mode (producción de público vs memoria de espectadores).

En pantalla pequeña hay navegación global inferior, barra de áreas accesible
por teclado y controles de toque; las columnas se apilan sin desplazamiento
horizontal. El botón de preparación permanece accesible al desplazarse.

## Validar

Usa un volumen/copias de prueba, no una emisión real. En modo demo, crea
un episodio con una pausa comercial, avanza un turno, abre Mezcla y Registro,
envía un comentario, visita Personajes y Audiencia, vuelve a Cabina e inicia
reproducción automática durante un cambio de área. El episodio y sus turnos
deben conservarse. Prueba 360, 390, 820 y 1440 px, además de 844×390 y 1024×768 en horizontal.

Prueba automatizada de navegador opcional:
- Ejecuta FastAPI con PODCAST_DATA_DIR apuntando a un directorio temporal
  y sin claves de IA/voz: uvicorn app.main:app --host 127.0.0.1 --port 8765.
- En un entorno de test con Python Playwright/Chromium, ejecuta
  python scripts/check_workspace_browser.py.
- CHROMIUM_EXECUTABLE puede indicar un Chromium existente. PODCAST_TEST_URL
  puede apuntar al servidor de demo. Las capturas se guardan en
  PODCAST_TEST_SCREENSHOTS (por defecto /tmp/gp-workspace-screenshots).

No utiliza credenciales, no genera voz y no conecta una cuenta de streaming.
