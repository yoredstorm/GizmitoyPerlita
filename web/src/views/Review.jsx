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

function ProductionCosts() {
  return (
    <section className="cost-panel" aria-labelledby="cost-heading">
      <div className="section-head">
        <div><span className="studio-eyebrow">Economía del estudio</span><h2 id="cost-heading">Costos de producción</h2></div>
        <button type="button" id="cost-refresh" className="button outline small-button">Actualizar</button>
      </div>
      <div className="cost-hero">
        <div><span>Consumo valorado · USD</span><strong id="cost-total">—</strong><small id="cost-coverage">Prepara o abre un episodio.</small></div>
        <div><span>Audio publicado</span><strong id="cost-duration">—</strong><small id="cost-aired">Duración de las escenas guardadas</small></div>
        <div><span>Proyección · USD</span><strong id="cost-projected">—</strong>
          <label className="cost-minutes">Para <input id="cost-minutes" type="number" min="1" max="1440" step="1" defaultValue="60" aria-label="Minutos para proyectar costo" /> min</label>
        </div>
      </div>
      <p id="cost-status" className="hint" role="status">El cálculo no requiere llamadas a los proveedores.</p>
      <div id="cost-provider-totals" className="cost-provider-totals" />
      <div id="cost-providers" className="cost-providers" />
      <Disclosure title="Tarifas de referencia" detail="Modelos activos y fuentes oficiales">
        <div id="cost-rates" className="cost-rates" />
        <p className="hint">Tarifas en USD sin impuestos. Las puedes ajustar para tu contrato en .env; el valor estimado de ElevenLabs no es el cargo adicional de tu plan Creator.</p>
      </Disclosure>
      <p id="cost-plan" className="hint" />
      <p id="cost-note" className="hint" />
    </section>
  );
}

function OperationalQuality() {
  return (
    <section className="cost-panel quality-panel" aria-labelledby="quality-heading">
      <div className="section-head">
        <div><span className="studio-eyebrow">Salud de la emisión</span><h2 id="quality-heading">Calidad operativa</h2></div>
        <button type="button" id="quality-refresh" className="button outline small-button">Actualizar</button>
      </div>
      <p id="quality-status" className="hint" role="status">Prepara o abre un episodio.</p>
      <div id="quality-audience" className="cost-provider-totals" />
      <div id="quality-transport" className="cost-providers" />
      <Disclosure title="Latencia por proveedor" detail="p50 · p90 · p95 · errores">
        <div id="quality-providers" className="cost-providers" />
      </Disclosure>
      <Disclosure title="Etapas de producción" detail="Medición de llamadas y preparación">
        <div id="quality-phases" className="cost-provider-totals" />
      </Disclosure>
      <p id="quality-note" className="hint" />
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

      <ProductionCosts />
      <OperationalQuality />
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
