# Monitor multipista 1.0.4

En la cabina local, debajo del mezclador, aparecen cinco pistas: Gizmito,
Perlita, intervención/reacción hablada, efectos puntuales y ambiente. Cada
onda se obtiene de muestras del archivo decodificado por Web Audio (misma escala
para todas, ganancia aplicada, antes de los fundidos y el limitador). La línea
vertical sigue el reloj de la escena. El RMS instantáneo se mide realmente en
cada bus después del control de volumen; el pico máximo y RMS máximo observados
se conservan durante el turno. La reacción se mide en el bus del personaje
que reacciona, no se cuenta como voz principal. Una medición de pico superior
a -65 dBFS indica presencia de señal, no garantiza la percepción por el oyente.

## Diagnóstico
- Propuestos: instrucciones de sonido evaluadas; elegidos: variantes aceptadas;
  ubicados: efectos que sobreviven validación de ancla y duración; cargados:
  archivos que el navegador recibió y decodificó; con señal: efectos cuya señal
  midió el analizador en su ventana. En episodios antiguos algunos contadores
  no existían y se muestran como no disponibles.
- Estados: cargado, programado, señal medida, sin señal medida, silenciado,
  archivo no disponible o error. Un efecto no confirmado puede deberse a
  volumen bajo, silencio del clip o suspensión de la pestaña.
- El historial local muestra totales de la sesión y los seis turnos recientes.
  No es un registro persistente ni una medición del altavoz físico.
- El mezclador local permite efectos hasta 200 % y ambiente hasta 150 %.
  El nivel de creación del episodio continúa siendo la ganancia que se
  guarda y utiliza al exportar. Los cambios del mezclador de escucha no
  modifican las exportaciones. La reproducción del servidor llega como
  MP3 ya mezclado, por lo que no se inventan métricas independientes allí.

## Normalización
Se midieron los 120 clips existentes por ventanas de 100 a 6500 ms y se
detectó su inicio útil. La ganancia se calcula después de decidir la duración
y comprobar si coincide con una voz; los sonidos puntuales tienen un
objetivo RMS de -25 dBFS con voz y -22 dBFS en pausa (antes de intensidad y
ajustes), con techo de pico de -8/-5 dBFS. El ambiente tiene objetivos más
bajos. El pico manda si no se puede alcanzar el objetivo sin saturar.
Los fundidos puntuales son más cortos para conservar la identidad del efecto.
El navegador y FFmpeg respetan el mismo offset de origen y ventana del efecto.
No se regenera ningún asset y no se añaden solicitudes a ElevenLabs.

Las escenas nuevas usan esta calibración; los turnos ya guardados conservan
sus ganancias y offsets históricos para no modificar un episodio emitido.
Crear un episodio nuevo permite comprobar la nueva calibración. La exportación
en vivo incluye los efectos / la limpia los excluye como antes.

## Novita
NOVITA_EDITORIAL_TIMEOUT_SECONDS=240 (60–600 s), opcional en .env. Se aplica
a cada respuesta de preproducción de idea, historia y guion. El timeout de
conexión es de 15 s. La pantalla de preparación muestra la espera y el límite
de lectura del proveedor, no un plazo global: varios lotes pueden tardar más.
Los errores de lectura son explícitos y no disparan una doble solicitud por
timeout; los reintentos de formato y HTTP transitorio existentes se mantienen.
Los límites cortos del diálogo y dirección sonora en emisión se mantienen.

## Validación local
```bash
python -m unittest discover -s tests -q
node tests/test_audio_monitor_104.mjs
node tests/test_operation_progress.mjs
```
El test del monitor usa un AudioContext simulado y muestras conocidas; las
pruebas Python verifican la calibración real del catálogo y renderizan PCM con
FFmpeg. El smoke de Chromium sigue siendo opcional.
