// Presentation changes only what is visible. No audio node, episode or timer is replaced.
const $ = id => document.getElementById(id);
export function startPresentation() {
  const body = document.body, studio = $("view-studio"), panel = $("workspace-live");
  const enter = $("presentation-enter"), exit = $("presentation-exit"), tools = $("presentation-tools");
  const fullscreen = $("presentation-fullscreen"), clean = $("presentation-clean"), reveal = $("presentation-reveal");
  const subtitles = $("presentation-subtitles"), chat = $("presentation-chat");
  let active = false, ownFullscreen = false;
  let chatVisibility = null;
  const showApprovedChat = () => {
    const show = active && body.dataset.presentationChat === "true";
    const panel = $("live-chat"), comments = $("comments");
    if (show && !chatVisibility) {
      chatVisibility = [panel.hidden, comments.hidden];
      panel.hidden = false; comments.hidden = false;
    } else if (!show && chatVisibility) {
      [panel.hidden, comments.hidden] = chatVisibility;
      chatVisibility = null;
    }
  };
  const sync = () => {
    showApprovedChat();
    const hidden = body.dataset.presentationClean === "true";
    tools.hidden = !active || hidden;
    reveal.hidden = !active || !hidden;
    enter.hidden = active;
    enter.setAttribute("aria-pressed", String(active));
    clean.setAttribute("aria-pressed", String(hidden));
    subtitles.setAttribute("aria-pressed", String(body.dataset.presentationSubtitles !== "false"));
    chat.setAttribute("aria-pressed", String(body.dataset.presentationChat === "true"));
    fullscreen.textContent = document.fullscreenElement ? "Salir de pantalla completa" : "Pantalla completa";
  };
  const toggle = async (next, restoreFocus = true) => {
    active = next;
    if (next) {
      body.dataset.presentation = "true";
      body.dataset.presentationSubtitles = "true";
      body.dataset.presentationChat = "false";
      body.dataset.presentationClean = "false";
      window.scrollTo({top:0,behavior:"instant"});
    } else {
      for (const key of ["presentation","presentationSubtitles","presentationChat","presentationClean"]) delete body.dataset[key];
      if (ownFullscreen && document.fullscreenElement) {
        ownFullscreen = false;
        try { await document.exitFullscreen(); } catch {}
      }
    }
    sync();
    if (restoreFocus) (next ? exit : enter).focus({preventScroll:true});
  };
  enter.addEventListener("click", () => toggle(true));
  exit.addEventListener("click", () => toggle(false));
  clean.addEventListener("click", () => {
    body.dataset.presentationClean = "true"; sync(); reveal.focus({preventScroll:true});
  });
  reveal.addEventListener("click", () => {
    body.dataset.presentationClean = "false"; sync(); clean.focus({preventScroll:true});
  });
  subtitles.addEventListener("click", () => {
    body.dataset.presentationSubtitles = String(body.dataset.presentationSubtitles === "false"); sync();
  });
  chat.addEventListener("click", () => {
    body.dataset.presentationChat = String(body.dataset.presentationChat !== "true"); sync();
  });
  fullscreen.hidden = !document.fullscreenEnabled || !document.documentElement.requestFullscreen;
  fullscreen.addEventListener("click", async () => {
    try {
      if (document.fullscreenElement) { ownFullscreen = false; await document.exitFullscreen(); }
      else { await document.documentElement.requestFullscreen(); ownFullscreen = true; }
    } catch { fullscreen.textContent = "Pantalla completa no disponible"; return; }
    sync();
  });
  document.addEventListener("fullscreenchange", () => { if (!document.fullscreenElement) ownFullscreen = false; sync(); });
  document.addEventListener("keydown", e => {
    if (!active || e.key !== "Escape" || document.querySelector("dialog[open]") || e.defaultPrevented) return;
    if (e.target.closest?.("#player") && $("player").dataset.expanded === "true") return;
    e.preventDefault(); toggle(false);
  });
  // Automatic navigation on a new episode must never leave the app in presentation CSS.
  const guard = () => { if (active && (studio.hidden || panel.hidden)) toggle(false, false); };
  const observer = new MutationObserver(guard);
  observer.observe(studio, {attributes:true,attributeFilter:["hidden"]});
  observer.observe(panel, {attributes:true,attributeFilter:["hidden"]});
  const title = $("episode-title");
  const fullTitle = () => {title.title = title.textContent.trim();};
  new MutationObserver(fullTitle).observe(title,{childList:true,subtree:true,characterData:true});
  fullTitle(); sync();
}
