import { ChatIcon, DuoIcon, EngineIcon, LibraryIcon, MicIcon, MoreIcon } from "./Icons.jsx";

const PRIMARY = [
  ["archive", "Episodios", LibraryIcon],
  ["studio", "Estudio", MicIcon],
  ["characters", "Presentadores", DuoIcon],
];
const MORE = [
  ["audience", "Audiencia", ChatIcon],
  ["engine", "Datos técnicos", EngineIcon],
];

function NavButton({ view, label, Icon, active = false }) {
  return (
    <button type="button" data-view={view} title={label} className={`nav-btn${active ? " active" : ""}`} aria-current={active ? "page" : undefined}>
      <Icon />
      <span>{label}</span>
      {view === "studio" && <b id="nav-review-count" className="moderation-indicator" aria-hidden="true" hidden />}
    </button>
  );
}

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
      <nav className="nav" aria-label="Secciones" data-marker=".nav-btn, .nav-more">
        <span className="marker" aria-hidden="true" />
        {PRIMARY.map(([view, label, Icon]) => (
          <NavButton key={view} view={view} label={label} Icon={Icon} active={view === "archive"} />
        ))}
        <button type="button" id="nav-more" className="nav-btn nav-more" title="Más" aria-expanded="false" aria-controls="nav-more-sheet" aria-haspopup="true">
          <MoreIcon />
          <span>Más</span>
        </button>
        <div id="nav-more-sheet" className="nav-more-sheet">
          {MORE.map(([view, label, Icon]) => (
            <NavButton key={view} view={view} label={label} Icon={Icon} />
          ))}
        </div>
      </nav>
      <span id="moderation-alert-status" className="sr-only" role="status" aria-live="polite" />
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
