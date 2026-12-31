import Pane from "../components/Pane.jsx";

const LANES = [
  ["gizmito", "Gizmito"],
  ["perlita", "Perlita"],
  ["listener", "Intervención"],
  ["effects", "Efectos"],
  ["ambience", "Ambiente"],
];
const FADERS = [
  ["gizmito", "Gizmito", 100],
  ["perlita", "Perlita", 100],
  ["effects", "Efectos", 200],
  ["ambience", "Ambiente", 150],
];

function Lane({ lane, label }) {
  return (
    <div className={`wave-row wave-${lane}`}>
      <span className="wave-name" data-monitor={lane === "listener" ? "listener" : undefined}>
        {label}
      </span>
      <div className="wave-track">
        <canvas data-wave={lane} aria-label={`Forma de onda de ${label}`} />
        <i data-cursor={lane} hidden />
      </div>
      <output data-meter={lane} aria-label={`Nivel RMS de ${label}`}>
        —
      </output>
    </div>
  );
}

export default function Mix() {
  return (
    <Pane id="audio">
      <section className="mixer" aria-labelledby="mixer-title">
        <div className="section-head">
          <div><span className="studio-eyebrow">G&amp;P · AUDIO</span><h2 id="mixer-title">Consola de mezcla</h2></div>
          <span className="mixer-status" id="mixer-status">Sin señal local</span>
        </div>
        <p className="hint">Ganancia por canal. Los medidores indican RMS real cuando se reproduce una escena local.</p>
        <div className="mixer-lanes">
          {FADERS.map(([name, label, max]) => (
            <div key={name} className={`channel-strip fader-${name}`}>
              <div className="channel-head"><span className="channel-dot" /><label htmlFor={`mix-${name}`}>{label}</label></div>
              <div className="channel-main">
                <div className="channel-gain">
                  <span className="channel-label">GANANCIA</span>
                  <input id={`mix-${name}`} type="range" min="0" max={max} defaultValue="100" aria-label={`Ganancia de ${label}`} />
                  <output id={`mix-value-${name}`} htmlFor={`mix-${name}`}>100%</output>
                </div>
                <div className="channel-level">
                  <span className="channel-label">RMS</span>
                  <div className="channel-meter-row">
                    <div className="channel-scale" aria-hidden="true"><span>0</span><span>−20</span><span>−40</span><span>−60</span></div>
                    <div className="channel-meter" data-console-meter={name} aria-hidden="true"><i /></div>
                  </div>
                  <output className="channel-reading" data-console-reading={name} aria-label={`Nivel RMS de ${label}`}>—</output>
                </div>
              </div>
              <span className="channel-state" data-console-state={name}>Sin señal</span>
            </div>
          ))}
        </div>
      </section>

      <section id="audio-monitor" aria-label="Monitor multipista de audio">
        <div className="section-head">
          <h2 data-monitor="title">Monitor multipista</h2>
          <span className="count" data-monitor="time">
            —
          </span>
        </div>
        <div className="wave-rows">
          {LANES.map(([lane, label]) => (
            <Lane key={lane} lane={lane} label={label} />
          ))}
        </div>
        <p className="audio-muted" data-monitor="mode">
          Las formas de onda aparecen cuando se carga un turno de audio local.
        </p>
        <div className="audio-counts" data-monitor="counts">
          Sin guion de sonido
        </div>
        <div className="audio-cues" data-monitor="cues" />
        <div className="audio-history" data-monitor="history" />
      </section>

      <div className="mix-tools">
        <section className="tool" aria-labelledby="sfx-title">
          <h2 id="sfx-title">Biblioteca de efectos</h2>
          <p className="hint" id="sfx-count" />
          <div className="tool-row">
            <select id="sfx-category" aria-label="Categoría de efecto" />
            <select id="sfx-variant" aria-label="Variante de efecto" />
            <button id="sfx-preview" type="button" className="button outline">
              Escuchar
            </button>
          </div>
          <audio id="sfx-audio" preload="none" hidden />
        </section>
        <section className="tool" aria-labelledby="server-title">
          <h2 id="server-title">Emisión desde el servidor</h2>
          <p className="hint">Continúa aunque cierres el estudio. Primero prepara una reserva de voz.</p>
          <p className="server-state" id="server-state" role="status">
            Sin emisión
          </p>
          <div className="tool-row">
            <input type="datetime-local" id="server-schedule" aria-label="Programar fecha y hora" />
            <button className="button outline" id="server-start" type="button">
              Iniciar / programar
            </button>
            <button className="button outline" id="server-pause" type="button" disabled>
              Pausar emisión
            </button>
            <button className="button outline" id="server-listen" type="button" disabled>
              Escuchar en directo
            </button>
          </div>
          <audio id="server-player" controls preload="none" hidden />
          <p className="hint" id="server-listener-status" role="status">Sin escucha local.</p>
        </section>
      </div>
      <div className="stage-shortcuts">
        <button type="button" className="button outline small-button" data-workspace-jump="live">
          Volver a cabina
        </button>
      </div>
    </Pane>
  );
}
