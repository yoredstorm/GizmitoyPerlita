import { createRoot } from "react-dom/client";
import { version } from "../package.json";
import App from "./App.jsx";
import { startLive } from "./live/index.jsx";
import "./styles/index.css";

function bootStudio() {
  if (window.__gpStudioBooted) return;
  window.__gpStudioBooted = true;
  // Observers must exist before app.js writes its first state.
  startLive();
  const script = document.createElement("script");
  script.type = "module";
  script.src = `/app.js?v=${version}`;
  document.body.appendChild(script);
}

createRoot(document.getElementById("root")).render(<App onReady={bootStudio} />);
