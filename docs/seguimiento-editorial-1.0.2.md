# Seguimiento editorial 1.0.2

El estudio muestra un monitor mientras prepara una idea, historia, episodio o guion, y al guardar, afinar, regenerar o aprobar un borrador.

- Cronómetro desde que se envía la acción; respuesta y errores en el mismo panel.
- Etapa reportada por el servidor, esperas individuales de Novita/JEV y reintentos de transporte o de formato.
- En guiones divididos por lotes: bloques incorporados / bloques solicitados, incluyendo bienvenida y cierre. No se estima un porcentaje de tokens o tiempo restante: el modelo no informa progreso interno durante una petición no streaming.
- Actividad desplegable con tiempos de cada transición. JEV puede terminar con advertencias; la nota editorial existente conserva el veredicto y la necesidad de revisión.
- Si falla la lectura del seguimiento, se informa que no se puede confirmar el estado. La consulta de seguimiento jamás reenvía el POST/PUT ni llama a un proveedor de IA.
- Las acciones, contratos y costes de generación se mantienen. No cambia el motor de emisión, audio o dirección sonora.

## Implementación
El navegador envía un UUID v4 aleatorio en `X-Operation-Id`. `GET /api/operations/{id}` consulta exclusivamente indicadores y tiempos, no contenido editorial, credenciales ni respuestas de proveedor. La consulta no se cachea. Las llamadas antiguas sin identificador siguen funcionando.

Registro transitorio en memoria del proceso Uvicorn (el Docker actual usa un worker), hasta 256 operaciones y 15 minutos de retención para operaciones terminadas; las activas nunca se expulsan. No es una cola persistente ni permite reanudar después de recargar la página o reiniciar el servidor. En instalaciones multiworker habría que compartir el registro. Los episodios siguen guardándose en SQLite como antes.
