import Cover from "../components/Cover.jsx";
import Disclosure from "../components/Disclosure.jsx";
import Pane from "../components/Pane.jsx";

function Metric({ id, label, value }) {
  return (
    <div className="buffer-metric">
      <span>{label}</span>
      <strong id={id}>{value}</strong>
    </div>
  );
}

export default function Live() {
  return (
    <Pane id="live">
      <div className="live-layout">
        <section className="stage" aria-label="Cabina">
          <div className="presentation-tools" id="presentation-tools" hidden>
            <button type="button" id="presentation-subtitles" className="button outline small-button" aria-pressed="true">Subtítulos</button>
            <button type="button" id="presentation-chat" className="button outline small-button" aria-pressed="false">Chat</button>
            <button type="button" id="presentation-fullscreen" className="button outline small-button">Pantalla completa</button>
            <button type="button" id="presentation-clean" className="button outline small-button" aria-pressed="false">Captura limpia</button>
            <button type="button" id="presentation-exit" className="button outline small-button">Salir</button>
          </div>
          <button type="button" id="presentation-reveal" className="button outline small-button presentation-reveal" hidden aria-label="Mostrar controles de la vista inmersiva">Controles</button>
          <Cover />
          {/* app.js redraws this line every 80 ms; live/lyric.js mirrors it only when it changes. */}
          <div className="sr-only" id="current-line">
            <span>La cabina está lista.</span>
            <p>Prepara el episodio para escuchar o leer la conversación.</p>
          </div>
          <div className="lyric" id="lyric" aria-hidden="true" />
          <div className="buffer-monitor" aria-live="polite">
            <span id="buffer-dot" className="buffer-dot" />
            <div>
              <span id="buffer-heading">PRÓXIMA INTERVENCIÓN</span>
              <strong id="buffer-state">En espera</strong>
              <span id="buffer-work" hidden />
              <span id="buffer-chat" hidden />
            </div>
          </div>
          <Disclosure title="Detalles de la emisión" detail="Escena, reserva, pausas y dirección sonora">
            <div className="scene-status">
              <span id="scene-mode">Conversación clásica</span>
              <strong id="scene-now">Sin escena</strong>
              <span>
                <b id="metric-scenes">0</b> interacciones
              </span>
            </div>
            <div className="scene-status">
              <span id="sound-live">Dirección sonora en espera</span>
              <span>
                <b id="metric-sounds">0</b> efectos preparados
              </span>
            </div>
            <div className="buffer-metrics">
              <Metric id="metric-prefetch" label="Turnos anticipados" value="0" />
              <Metric id="metric-reserve-target" label="Objetivo de reserva" value="40 s" />
              <Metric id="metric-gap" label="Última pausa real" value="—" />
              <Metric id="metric-gap-avg" label="Pausa media" value="—" />
            </div>
          </Disclosure>
          <div className="stage-shortcuts">
            <button type="button" className="button outline small-button" id="jump-live-chat">
              Ir al chat
            </button>
            <button type="button" className="button outline small-button" data-workspace-jump="audio">
              Abrir mezcla
            </button>
          </div>
        </section>

        <aside className="live-chat" id="live-chat">
          <div className="section-head">
            <h2>Chat del público</h2>
            <span className="count" id="chat-count">
              0 pendientes
            </span>
          </div>
          <form id="comment-form">
            <label htmlFor="comment-name">Espectador</label>
            <input id="comment-name" maxLength={50} placeholder="Carlos" required autoComplete="off" />
            <label htmlFor="comment-text">Mensaje</label>
            <textarea id="comment-text" rows={2} maxLength={500} placeholder="¿Gizmito tiene licencia?" required />
            <button type="submit" className="button outline" id="send-comment" disabled>
              Enviar comentario
            </button>
          </form>
          <div className="producer-controls" id="show-controls" hidden>
            <div className="show-state"><span className="studio-eyebrow">EMISIÓN CONTINUA</span><strong id="show-phase">Tema en curso</strong><p className="hint" id="show-summary" /></div>
            <Disclosure title="Programación del productor" detail="Preparar otro tema sin cortar la emisión">
              <p className="hint">Añade una historia preparada o toma el material de otro episodio. JEV revisa la pauta antes de incorporarla.</p>
              <label htmlFor="next-topic-archive">Material de otro episodio (opcional)</label>
              <select id="next-topic-archive"><option value="">Escribir o pegar material</option></select>
              <button type="button" id="load-topic-archive" className="button outline small-button">Cargar episodios</button>
              <label htmlFor="next-topic-title">Siguiente título</label>
              <input id="next-topic-title" maxLength={140} placeholder="La siguiente aventura" />
              <label htmlFor="next-topic-kind">Tipo de material</label>
              <select id="next-topic-kind"><option value="topic">Tema general</option><option value="story">Historia</option><option value="factual">Tema factual</option></select>
              <label htmlFor="next-topic-guide">Pauta o historia preparada</label>
              <textarea id="next-topic-guide" rows={4} maxLength={12000} />
              <button type="button" id="queue-next-topic" className="button primary">Preparar y poner en cola</button>
              <p className="hint" id="queue-topic-status" role="status" />
              <div id="next-topics" className="next-topics" />
              <Disclosure title="Productor autónomo · programación por lote" detail="Configura varias historias y deja preparado todo el programa">
                <div className="producer-policy">
                  <label>Orden de temas<select id="producer-order"><option value="ordered">Orden de la programación</option><option value="audience">Interés del público y prioridad</option></select></label>
                  <label>Comentarios por ronda<input id="producer-round-limit" type="number" min="1" max="20" defaultValue="6" /></label>
                  <label>Máximo de ronda (s, opcional)<input id="producer-round-max" type="number" min="10" max="600" placeholder="Sin máximo adicional" /></label>
                  <label>Descanso entre temas (s)<input id="producer-break" type="number" min="0" max="120" defaultValue="0" /></label>
                  <label className="switch-line"><input id="producer-auto-close" type="checkbox" defaultChecked /> Cerrar automáticamente cuando no queden temas</label>
                  <label>Tiempo sin comentarios antes de despedirse (s)<input id="producer-close-grace" type="number" min="5" max="600" defaultValue="15" /></label>
                </div>
                <p className="hint">Por defecto, se despiden tras 15 segundos sin comentarios aptos (o la ventana mínima configurada, si es mayor). Cada respuesta reinicia la espera. Desactívalo solo para mantener la cabina abierta manualmente.</p>
                <button type="button" id="producer-policy-save" className="button outline">Guardar directrices</button>
                <div id="program-drafts" className="program-drafts" />
                <div className="actions">
                  <button type="button" id="producer-add-topic" className="button outline">Añadir tema</button>
                  <button type="button" id="producer-prepare-program" className="button primary">Validar y programar lote</button>
                </div>
                <p className="hint" id="producer-program-status" role="status" />
                <div id="producer-decisions" className="producer-decisions" />
              </Disclosure>
              <button type="button" id="finish-show" className="button outline">Cerrar al terminar la ronda</button>
            </Disclosure>
          </div>
          <div className="producer-controls" id="moderation-controls" hidden>
            <Disclosure title="Moderación · clasificación" detail="Solo los comentarios aprobados pasan a emisión">
              <p id="moderation-counts" className="hint" />
              <h3>Por revisar</h3><div id="review-comments" className="mod-comments" />
              <h3>En clasificación</h3><div id="classifying-comments" className="mod-comments" />
              <h3>Rechazados</h3><div id="rejected-comments" className="mod-comments" />
            </Disclosure>
          </div>
          <div id="comments" className="comments">
            <p className="empty">Los mensajes llegarán aquí.</p>
          </div>
        </aside>

        <aside className="chapters">
          <div className="section-head">
            <h2 id="rundown-title">Escaleta</h2>
            <span className="count" id="progress-label">
              0 / 0
            </span>
          </div>
          <div className="progress-track">
            <div id="progress-fill" />
          </div>
          <div id="story-progress" className="story-progress" hidden />
          <div id="beats" className="beats">
            <p className="empty">Los apartados aparecerán al preparar un episodio.</p>
          </div>
        </aside>
      </div>
    </Pane>
  );
}
