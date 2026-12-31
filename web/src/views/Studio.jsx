import Prepare from "./Prepare.jsx";
import Live from "./Live.jsx";
import Mix from "./Mix.jsx";
import Review from "./Review.jsx";

const STEPS = [
  ["prepare", "1. Guion"],
  ["live", "2. En vivo"],
  ["review", "3. Publicar"],
];

export default function Studio() {
  return (
    <section id="view-studio" className="view" hidden>
      <div className="page-head studio-head">
        <h1 data-mirror="episode-title">Gizmito &amp; Perlita</h1>
        <div className="head-actions">
          <span id="status" className="status-indicator">
            <span className="online-dot" />
            Sin episodio
          </span>
          <button id="new" type="button" className="button outline" aria-label="Nuevo episodio" title="Nuevo episodio" disabled>
            <span className="new-label">Nuevo episodio</span><span className="new-compact" aria-hidden="true">+ Nuevo</span>
          </button>
        </div>
      </div>
      <div className="studio-steps-row">
        <div className="tabs studio-steps" role="tablist" aria-label="Pasos del estudio" data-marker="[data-studio-tab]">
          <span className="marker" aria-hidden="true" />
          {STEPS.map(([id, label], i) => (
            <button
              key={id}
              id={`tab-${id}`}
              type="button"
              role="tab"
              aria-selected={i === 0}
              aria-controls={`workspace-${id}`}
              tabIndex={i ? -1 : undefined}
              data-studio-tab={id}
              data-step-state={i ? "pending" : "active"}
              className={`tab${i ? "" : " active"}`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>
      <Prepare />
      <Live />
      <Mix />
      <Review />
    </section>
  );
}
