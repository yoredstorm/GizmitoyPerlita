import Disclosure from "../components/Disclosure.jsx";

const TECH_METRICS = [
  ["metric-recall", "Recuerdos usados"],
  ["metric-audio", "Audios"],
  ["metric-airing", "Reproducidos"],
  ["metric-novita", "Tokens Novita"],
  ["metric-jev", "Tokens JEV"],
];

function ProductionCosts() {
  return (
    <section className="cost-panel" aria-labelledby="cost-heading">
      <div className="section-head">
        <div>
          <h2 id="cost-heading">Costos de producción</h2>
        </div>
        <button type="button" id="cost-refresh" className="button outline small-button">
          Actualizar
        </button>
      </div>
      <div className="cost-hero">
        <div>
          <span>Consumo valorado · USD</span>
          <strong id="cost-total">—</strong>
          <small id="cost-coverage">Prepara o abre un episodio.</small>
        </div>
        <div>
          <span>Audio publicado</span>
          <strong id="cost-duration">—</strong>
          <small id="cost-aired">Duración de las escenas guardadas</small>
        </div>
        <div>
          <span>Proyección · USD</span>
          <strong id="cost-projected">—</strong>
          <label className="cost-minutes">
            Para{" "}
            <input id="cost-minutes" type="number" min="1" max="1440" step="1" defaultValue="60" aria-label="Minutos para proyectar costo" /> min
          </label>
        </div>
      </div>
      <p id="cost-status" className="hint" role="status">
        El cálculo no requiere llamadas a los proveedores.
      </p>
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
        <div>
          <h2 id="quality-heading">Calidad operativa</h2>
        </div>
        <button type="button" id="quality-refresh" className="button outline small-button">
          Actualizar
        </button>
      </div>
      <p id="quality-status" className="hint" role="status">
        Prepara o abre un episodio.
      </p>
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

export default function Engine() {
  return (
    <section id="view-engine" className="view" hidden>
      <div className="page-head">
        <h1>Datos técnicos</h1>
      </div>
      <p className="lede">Costos, calidad, inspector y diagnóstico del episodio abierto.</p>

      <section className="stat-strip" aria-label="Métricas de sesión">
        {TECH_METRICS.map(([id, label]) => (
          <div key={id}>
            <strong id={id}>0</strong>
            <span>{label}</span>
          </div>
        ))}
      </section>

      <ProductionCosts />
      <OperationalQuality />

      <section className="inspector">
        <div className="section-head">
          <h2>Inspector</h2>
          <button id="export" type="button" className="button outline small-button" disabled>
            Exportar JSON
          </button>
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
            <span id="json-label">Contrato JSON</span>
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

      <Disclosure title="Calidad acústica del audio guardado">
        <button type="button" id="audio-quality-run" className="button outline">
          Analizar siguientes 12 turnos
        </button>
        <pre id="audio-quality-report">Sin análisis todavía.</pre>
      </Disclosure>
      <div id="post-evaluation" className="program-evaluation" aria-live="polite" />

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
    </section>
  );
}
