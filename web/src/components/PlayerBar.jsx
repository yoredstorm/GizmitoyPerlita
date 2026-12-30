import { ChevronIcon, NextIcon } from "./Icons.jsx";

export default function PlayerBar() {
  return (
    <section className="player" id="player" aria-label="Reproductor" data-expanded="false" data-live="false" data-speaker="none">
      <span className="player-tint tint-gizmito" aria-hidden="true" />
      <span className="player-tint tint-perlita" aria-hidden="true" />
      <span className="player-line" aria-hidden="true" />

      <div className="player-now">
        <span className="player-faces" aria-hidden="true">
          <img className="face-gizmito" src="/assets/Gizmito.png" alt="" width="52" height="52" />
          <img className="face-perlita" src="/assets/Perlita.png" alt="" width="52" height="52" />
        </span>
        <div className="player-text">
          <strong data-mirror="episode-title">Gizmito &amp; Perlita</strong>
          <span id="audio-label">Sin audio seleccionado</span>
        </div>
        <span className="bars" aria-hidden="true">
          {Array.from({ length: 14 }, (_, i) => (
            <i key={i} />
          ))}
        </span>
      </div>

      <div className="player-controls" role="group" aria-label="Controles de emisión">
        <button id="play" type="button" className="button play-main" disabled>
          Emitir
        </button>
        <button id="step" type="button" className="button transport-button" disabled title="Siguiente turno" aria-label="Siguiente turno">
          <NextIcon />
          <span>Siguiente turno</span>
        </button>
        <button id="player-expand" type="button" className="player-expand" aria-expanded="false" aria-controls="player-options" aria-label="Más controles">
          <ChevronIcon />
        </button>
      </div>

      <div className="player-track">
        <div id="scene-controls" className="scene-controls" hidden>
          <button type="button" className="scene-play" id="scene-play">
            ▶ Escena
          </button>
          <progress id="scene-position" max="1" value="0" aria-label="Progreso de la escena" />
          <span id="scene-clock">00:00</span>
        </div>
        <audio id="audio-player" controls preload="none" aria-label="Reproductor del podcast" />
      </div>

      <div className="player-options" id="player-options">
        <label htmlFor="speed" className="transport-select">
          Ritmo
          <select id="speed" defaultValue="normal">
            <option value="normal">Natural</option>
            <option value="fast">Rápido</option>
          </select>
        </label>
        <label className="switch-line compact" htmlFor="audio-toggle">
          <input id="audio-toggle" type="checkbox" disabled />
          <span>Voces</span>
        </label>
        <label className="switch-line compact" htmlFor="prefetch-toggle">
          <input id="prefetch-toggle" type="checkbox" defaultChecked disabled />
          <span>Anticipar</span>
        </label>
      </div>
    </section>
  );
}
