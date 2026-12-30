import { Skeleton } from "../components/Field.jsx";

export default function Audience() {
  return (
    <section id="view-audience" className="view" hidden>
      <div className="page-head">
        <h1>Audiencia</h1>
        <label className="inline-control" htmlFor="audience-memory-mode">
          Memoria
          <select id="audience-memory-mode" defaultValue="live">
            <option value="live">IA real</option>
            <option value="demo">Demostración</option>
          </select>
        </label>
      </div>
      <p className="lede">Cada presentador recuerda lo que respondió a las personas que regresan.</p>
      <div className="audience-layout">
        <section className="listeners">
          <div className="section-head">
            <h2>Espectadores</h2>
            <span id="viewer-count" className="count">
              0 espectadores
            </span>
          </div>
          <label htmlFor="viewer-search" className="sr-only">
            Buscar espectador por nombre
          </label>
          <input id="viewer-search" type="search" placeholder="Buscar por nombre" />
          <div id="viewers" className="viewer-list">
            <Skeleton rows={4} label="Cargando espectadores…" />
          </div>
          <p className="hint">En la simulación el identificador es el nombre normalizado. Los recuerdos de demo e IA real se mantienen separados.</p>
        </section>
        <section className="thread">
          <div className="section-head">
            <h2 id="viewer-title">Historial de conversaciones</h2>
            <button id="forget-viewer" type="button" className="button outline small-button" disabled>
              Olvidar a esta persona
            </button>
          </div>
          <div id="viewer-history">
            <p className="empty">Selecciona un espectador para ver quién le respondió y qué conversaron.</p>
          </div>
        </section>
      </div>
    </section>
  );
}
