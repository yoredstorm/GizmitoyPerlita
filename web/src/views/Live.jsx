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
