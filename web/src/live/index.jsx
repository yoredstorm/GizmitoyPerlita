import { flushSync } from "react-dom";
import { createRoot } from "react-dom/client";
import { ConfirmHost, confirmDialog } from "./confirmDialog.jsx";
import { startPresentation } from "./presentation.js";
import { startConsole } from "./console.js";
import { startFeedback } from "./feedback.js";
import { startNewItems } from "./newItems.js";
import { startNotices } from "./notices.js";
import { startStageEffects } from "./stageEffects.js";
import { ToastStack } from "./toasts.jsx";

/* Everything here only observes what app.js already writes. The single exception is
   the confirmation dialog, which app.js calls through window.gpConfirm. */
export function startLive() {
  const host = document.createElement("div");
  document.body.append(host);
  window.gpConfirm = confirmDialog;
  queueMicrotask(() =>
    flushSync(() =>
      createRoot(host).render(
        <>
          <ToastStack />
          <ConfirmHost />
        </>,
      ),
    ),
  );
  startNotices();
  startNewItems();
  startStageEffects();
  startFeedback();
  startPresentation();
  startConsole();
}
