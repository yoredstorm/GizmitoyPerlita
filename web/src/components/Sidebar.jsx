import { ChatIcon, DuoIcon, LibraryIcon, MicIcon } from "./Icons.jsx";

const SECTIONS = [
  ["studio", "Estudio", MicIcon],
  ["characters", "Personajes", DuoIcon],
  ["audience", "Audiencia", ChatIcon],
  ["archive", "Episodios", LibraryIcon],
];

export default function Sidebar() {
  return (
    <header className="sidebar">
      <a href="#studio" className="brand" aria-label="Gizmito y Perlita, ir al estudio">
        <span className="brand-faces" aria-hidden="true">
          <img src="/assets/Gizmito.png" alt="" width="40" height="40" />
          <img src="/assets/Perlita.png" alt="" width="40" height="40" />
        </span>
        <strong className="brand-name">Gizmito &amp; Perlita</strong>
      </a>
      <nav className="nav" aria-label="Secciones" data-marker=".nav-btn">
        <span className="marker" aria-hidden="true" />
        {SECTIONS.map(([view, label, Icon], i) => (
          <button key={view} type="button" data-view={view} title={label} className={`nav-btn${i ? "" : " active"}`} aria-current={i ? undefined : "page"}>
            <Icon />
            <span>{label}</span>
          </button>
        ))}
      </nav>
      <div className="signal-state">
        <span id="on-air-lamp" className="on-air-lamp">
          EN ESPERA
        </span>
        <span className="connection">
          <span className="online-dot" id="api-dot" />
          <span id="api-status">Conectando…</span>
        </span>
      </div>
    </header>
  );
}
