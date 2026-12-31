import Disclosure from "../components/Disclosure.jsx";
import Pane from "../components/Pane.jsx";

function Delivery() {
  return (
    <section id="episode-delivery" className="episode-delivery" hidden aria-label="Episodio terminado">
      <h2>Episodio terminado</h2>
      <p className="hint" id="delivery-status" />
      <div className="actions">
        <button id="download-live-mix" type="button" className="button primary" disabled>
          Descargar MP3
        </button>
      </div>
      <Disclosure title="Más formatos" className="delivery-formats">
        <div className="actions">
          <button id="download-mp3" type="button" className="button outline" disabled>
            MP3 solo voces
          </button>
          <button id="complete-voices" type="button" className="button outline" hidden>
            Generar voces faltantes
          </button>
          <button id="download-txt" type="button" className="button outline">
            Descargar diálogo TXT
          </button>
          <button id="download-plain" type="button" className="button outline">
            Solo texto TXT
          </button>
          <button id="copy-transcript" type="button" className="button outline">
            Copiar diálogo
          </button>
        </div>
      </Disclosure>
      <p id="delivery-hint" className="hint" />
      <textarea id="final-transcript" className="sr-only" rows={12} readOnly aria-label="Transcripción completa" tabIndex={-1} />
    </section>
  );
}

export default function Review() {
  return (
    <Pane id="review">
      <section id="publish-pending" className="publish-pending" hidden>
        <h2>Todavía no se puede publicar</h2>
        <p id="publish-pending-copy" className="hint">
          Termina la emisión en En vivo para descargar el episodio.
        </p>
        <button type="button" className="button outline" data-workspace-jump="live">
          Volver a En vivo
        </button>
      </section>

      <Delivery />

      <section className="publish-summary" aria-label="Resumen del episodio">
        <div>
          <strong id="publish-duration">00:00</strong>
          <span>Duración</span>
        </div>
        <div>
          <strong id="metric-turns">0</strong>
          <span>Intervenciones</span>
        </div>
        <div>
          <strong id="metric-answered">0</strong>
          <span>Comentarios atendidos</span>
        </div>
        <button type="button" id="publish-engine" className="button outline small-button">
          Datos técnicos
        </button>
      </section>

      <section className="transcript-panel publish-transcript">
        <div className="section-head">
          <h2>Conversación</h2>
        </div>
        <div id="transcript" className="transcript" role="log" aria-live="polite">
          <p className="empty">Aún no hay intervenciones.</p>
        </div>
      </section>

      <div className="stage-shortcuts">
        <button type="button" className="button outline small-button" data-workspace-jump="live">
          Volver a En vivo
        </button>
        <button id="reopen-activity" type="button" className="button outline small-button" disabled>
          Actividad de preparación
        </button>
      </div>
    </Pane>
  );
}
