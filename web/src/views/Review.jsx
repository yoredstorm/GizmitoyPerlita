import Disclosure from "../components/Disclosure.jsx";
import Pane from "../components/Pane.jsx";

const METRICS = [
  ["metric-turns", "Intervenciones"],
  ["metric-answered", "Chat atendido"],
  ["metric-recall", "Recuerdos usados"],
  ["metric-audio", "Audios"],
  ["metric-airing", "Reproducidos"],
  ["metric-novita", "Tokens Novita"],
  ["metric-jev", "Tokens JEV"],
];

function Delivery() {
  return (
    <section id="episode-delivery" className="episode-delivery" hidden aria-label="Episodio terminado">
      <h2>Episodio terminado</h2>
      <p className="hint" id="delivery-status" />
      <div className="actions">
        <button id="download-live-mix" type="button" className="button primary" disabled>
          MP3 con efectos
        </button>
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
      <p id="delivery-hint" className="hint" />
      <Disclosure title="Transcripción completa">
        <textarea id="final-transcript" rows={12} readOnly aria-label="Transcripción completa" />
      </Disclosure>
      <Disclosure title="Calidad acústica del audio guardado">
        <button type="button" id="audio-quality-run" className="button outline">
          Analizar siguientes 12 turnos
        </button>
        <pre id="audio-quality-report">Sin análisis todavía.</pre>
      </Disclosure>
      <div id="post-evaluation" className="program-evaluation" aria-live="polite" />
    </section>
  );
}

export default function Review() {
  return (
    <Pane id="review">
      <Delivery />
      <section className="stat-strip" aria-label="Métricas de sesión">
        {METRICS.map(([id, label]) => (
          <div key={id}>
            <strong id={id}>0</strong>
            <span>{label}</span>
          </div>
        ))}
      </section>

      <div className="journal-layout">
        <section className="transcript-panel">
          <div className="section-head">
            <h2>Conversación</h2>
            <button id="export" type="button" className="button outline small-button" disabled>
              Exportar JSON
            </button>
          </div>
          <div id="transcript" className="transcript" role="log" aria-live="polite">
            <p className="empty">Aún no hay intervenciones.</p>
          </div>
        </section>

        <section className="inspector">
          <div className="section-head">
            <h2>Inspector</h2>
          </div>
          <label htmlFor="turn-select">Intervención</label>
          <select id="turn-select" disabled>
            <option>Sin intervenciones</option>
          </select>
          <div className="actions">
            <button id="play-turn" type="button" className="button outline" disabled>
              ▶ Audio del turno
            </button>
            <button id="alignment" type="button" className="button outline" disabled>
              Ver tiempos
            </button>
          </div>
          <div id="timeline" className="timeline-panel" hidden />
          <div id="signal-cards" className="signals">
            <p className="empty">Selecciona un turno para ver sus señales.</p>
          </div>
          <div id="editorial-turn-feedback" className="editorial-turn-feedback" hidden />
          <div id="story-source" className="story-source" hidden />
          <Disclosure title="Contrato técnico JSON" detail="Datos completos del turno seleccionado">
            <div className="json-head">
              <span id="json-label">CONTRATO JSON</span>
              <span id="turn-label">—</span>
              <button id="copy" type="button" className="button outline small-button" disabled>
                Copiar JSON
              </button>
            </div>
            <pre id="json" tabIndex={0}>
              Selecciona una intervención.
            </pre>
          </Disclosure>
        </section>
      </div>

      <section id="narrative-progress" className="relationship-panel" hidden aria-label="Continuidad narrativa" />
      <section id="relationship-state" className="relationship-panel" hidden aria-label="Dinámica entre hermanos" />
      <Disclosure title="Dirección narrativa y autonomía" detail="Avance de la pauta y respaldo usado">
        <div id="agenda-metrics" className="story-progress" />
      </Disclosure>
      <Disclosure title="Diagnóstico del motor" detail="Llamadas, errores y decisiones recientes">
        <button type="button" id="refresh-diagnostics" className="button outline">
          Actualizar métricas
        </button>
        <pre id="engine-diagnostics">Prepara un episodio.</pre>
      </Disclosure>
      <div className="stage-shortcuts">
        <button type="button" className="button outline small-button" data-workspace-jump="live">
          Volver a cabina
        </button>
        <button id="reopen-activity" type="button" className="button outline small-button" disabled>
          Actividad de preparación
        </button>
      </div>
    </Pane>
  );
}
