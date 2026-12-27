# Memoria narrativa y dirección conversacional 1.3.0

## Qué se recuerda

Los intercambios del programa, su procedencia (ID, título, turno inicial/final), texto, interlocutor, señales emocionales e intención. Se excluyen apertura/cierre, respuestas a comentarios, puentes directos y el primer turno de retorno de chat. Los comentarios siguen en la memoria de audiencia, no forman parte del índice del programa. Las emisiones con seguimiento de audio requieren que la reproducción esté confirmada antes de indexar; si no hay seguimiento se utilizan los turnos publicados. El histórico finalizado se indexa de forma diferida sin llamar a la IA. Los ensayos e IA real no se mezclan. Eliminar un episodio elimina sus fragmentos derivados y evaluación del índice; los guiones históricos que ya contenían esos recuerdos no se reescriben.

## Recuperación y generación

- SQLite FTS5 busca términos normalizados, con equivalencias temáticas españolas pequeñas (paseo/caminata/excursión, moto/motocicleta, etc.) y ponderación del título y contenido. Si FTS5 no está disponible se usa una búsqueda lexical parametrizada. No se utilizan embeddings ni modelos externos de memoria.
- Al preparar el guion con **Memoria entre episodios y aprendizaje editorial**, se recuperan hasta cuatro fragmentos relevantes, máximo dos de cada episodio, y se incluyen en el contexto de DeepSeek y la revisión JEV. El operador ve los fragmentos y la fuente. Los IDs opcionales de callback solo se conservan si pertenecen a un fragmento disponible y hay un máximo de dos referencias distintas en el guion.
- El modelo recibe instrucciones para referirse explícitamente al programa anterior, distinguir ficción y opiniones de experiencias reales, no atribuir frases a otro personaje y no añadir sucesos al relato actual. El modo factual no incorpora fragmentos históricos como evidencia. Los resultados siguen siendo probabilísticos.
- En guion fijo no hay una nueva inferencia. En podcast autónomo la réplica solo dispone del recuerdo indicado en su punto aprobado; el texto de respaldo conserva el guion. En pauta libre, la recuperación toma título y apartado actual, con una recomendación limitada de callbacks.
- En Episodios → Memoria del podcast se puede buscar y volver al capítulo original. El selector separa IA real y ensayo. Los episodios anteriores se conservan.

## Personalidades y subdirector

Las personalidades stock se diferencian más (prudencia, cariño y observación de Gizmito; iniciativa, picardía y convicciones de Perlita). Solo se migran personalidades que aún coinciden exactamente con el valor stock anterior; no se sobrescriben fichas personalizadas, voces ni parámetros. Se preservan el cursor y la alternancia aprobada.

El subdirector local sugiere a JEV los momentos de contraste, respuesta, humor, silencio o suspenso en los modos autónomo y fluido, según el personaje, emoción y últimos turnos. No realiza una llamada adicional, no obliga a discrepar ni desplaza un punto del guion. Las intervenciones habladas siguen sujetas a las restricciones de anclas, género y frecuencia.

## Evaluación y evolución

Tras terminar y confirmar reproducción cuando corresponda, calcula y guarda métricas de participación por palabras/turnos, repeticiones aproximadas, pausas planificadas, intervalos observados (incluyen posibles pausas manuales), reacciones habladas, intenciones y señales de actuación. El panel de entrega muestra el informe. La evolución agrega las ocho evaluaciones recientes del mismo modo y género y recomienda ajustes de iniciativa y variedad a los futuros guiones con memoria habilitada. No altera los rasgos editados ni realiza entrenamiento/fine-tuning.

No hay consumo adicional de un proveedor de embeddings, ni llamadas dedicadas a resumir o evaluar; el contexto recuperado aumenta la entrada de las llamadas existentes. No se garantiza recuperación semántica completa para sinónimos desconocidos ni generación perfecta. El operador puede desactivar la recuperación en un nuevo episodio.
