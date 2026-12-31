# Productor autónomo · 1.28.0
Después de preparar el primer episodio y antes de iniciar emisión, abrir **Cabina → Programación del productor → Productor autónomo · programación por lote**. Agrega varios títulos y sus pautas o historias, prioridades y, en formato podcast, una pauta comercial opcional por borrador. Se pueden preparar los siguientes temas mientras el actual se emite. Hasta ocho temas en total por emisión.

El lote prepara individualmente cada tema y lo revisa; se incorpora en una sola operación si todos son válidos. Una pauta no aprobada no entra al diálogo. Un fallo puede consumir uso de modelos ya efectuado; consultar Costos. El productor puede quitar y reordenar los temas preparados sin alterar el que está al aire, ni borrar comentarios. Los comerciales de un episodio archivado no se reemiten automáticamente: cada pauta requiere autorización expresa y revisión.

**Directrices iniciales:**
- Orden consecutivo o selección por interés del público + prioridad editorial. La segunda estrategia usa similitud léxico-conceptual de comentarios aprobados, no envía al modelo insultos o mensajes en revisión, y conserva el orden de llegada en los empates. No inventa temas ni amplía fuentes.
- Una ventana mínima (definida al preparar el episodio), cantidad de comentarios por ronda, máximo temporal opcional y descanso programado entre temas. Al llegar al límite espera el final de un intercambio y el recibo de reproducción, luego cambia en una frontera. Una rama preparada puede terminar antes de cambiar. Los comentarios aptos restantes siguen en cola; las revisiones y rechazos no salen al aire.
- Descanso neutro: se conserva la estación y no se inventa voz. Tras el descanso se activa el tema preparado. Los comerciales son segmentos de pauta con frase exacta y beneficios autorizados; no se improvisa una afirmación comercial.
- Cierre automático **opcional** después de agotar la programación y permitir la ventana final. Si se configuró máximo, al agotarlo puede cerrar el ingreso de nuevos comentarios, pero drena los aprobados pendientes. Si no se activa, la cabina sigue abierta. El botón de cierre manual sigue disponible y cancela el descanso, no borra la cola.

Se guarda en SQLite el programa, las directrices, los tiempos de descanso y hasta 50 decisiones; se restauran con el mismo ID de sesión, turno y memoria. La cola está acotada. El reloj es de pared después del recibo de cierre de tema; no calcula duración contractual. No hay invitados ni integración externa. Los temas nuevos se planifican con el material autorizado; la selección de tema es política local auditable, no una supuesta decisión semántica de JEV.

API: POST /api/episodes/{id}/show/program (topics + policy); PATCH para orden/política; DELETE /api/episodes/{id}/show/topics/{topic_id} retira solo temas en cola. Los endpoints previos conservan el contrato.

Validación demo sin créditos: lote inválido no altera política/cola, lote válido guarda comerciales exactos, recuperación de descanso con comentarios pendientes, límite de ronda, orden por audiencia sin odio, cierre opcional y reordenación; flujo Chromium móvil con tres temas.
