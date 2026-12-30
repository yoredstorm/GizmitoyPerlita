import Prepare from "./Prepare.jsx";
import Live from "./Live.jsx";
import Mix from "./Mix.jsx";
import Review from "./Review.jsx";

const AREAS = [
  ["prepare", "Preparar"],
  ["live", "Cabina"],
  ["audio", "Mezcla"],
  ["review", "Registro"],
];

export default function Studio() {
  return (
    <section id="view-studio" className="view">
      <div className="page-head">
        <h1>Estudio</h1>
        <div className="head-actions">
          <span id="status" className="status-indicator">
            <span className="online-dot" />
            Sin episodio
          </span>
          <button id="new" type="button" className="button outline" disabled>
            Nuevo episodio
          </button>
        </div>
      </div>
      <div className="tabs" role="tablist" aria-label="Áreas del estudio" data-marker="[data-studio-tab]">
        <span className="marker" aria-hidden="true" />
        {AREAS.map(([id, label], i) => (
          <button
            key={id}
            id={`tab-${id}`}
            type="button"
            role="tab"
            aria-selected={i === 0}
            aria-controls={`workspace-${id}`}
            tabIndex={i ? -1 : undefined}
            data-studio-tab={id}
            className={`tab${i ? "" : " active"}`}
          >
            {label}
          </button>
        ))}
      </div>
      <Prepare />
      <Live />
      <Mix />
      <Review />
    </section>
  );
}
