import { useEffect } from "react";
import { version } from "../package.json";
import Sidebar from "./components/Sidebar.jsx";
import PlayerBar from "./components/PlayerBar.jsx";
import OperationProgress from "./components/OperationProgress.jsx";
import Studio from "./views/Studio.jsx";
import Characters from "./views/Characters.jsx";
import Audience from "./views/Audience.jsx";
import Archive from "./views/Archive.jsx";
import Engine from "./views/Engine.jsx";

/* app.js owns every value on this page. These components hold no state, so React
   never re-renders over it, and no panel is unmounted while audio is playing. */
export default function App({ onReady }) {
  useEffect(() => {
    onReady?.();
  }, [onReady]);

  return (
    <div className="shell">
      <Sidebar />
      <main className="content">
        {/* Sources for the notice stack; live/notices.js shows them. */}
        <div id="error" className="notice-source" hidden>
          <span id="error-text" />
          <button id="dismiss-error" type="button">
            Cerrar aviso
          </button>
        </div>
        <div id="toast" className="notice-source" hidden />
        <Studio />
        <Characters />
        <Audience />
        <Archive />
        <Engine />
        <footer className="colophon">Gizmito &amp; Perlita · {`Versión ${version}`}</footer>
      </main>
      <OperationProgress />
      <PlayerBar />
    </div>
  );
}
