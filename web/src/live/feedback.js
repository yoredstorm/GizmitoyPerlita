const $ = (id) => document.getElementById(id);
const watch = (node, fn, options = { childList: true }) => {
  const observer = new MutationObserver(fn);
  observer.observe(node, options);
  return observer;
};
const working = (node) => node.textContent.trim().endsWith("…");

/** A button that app.js disables after a click is working until it is released. */
function startButtons() {
  document.addEventListener("click", (event) => {
    const button = event.target.closest?.("button.button");
    if (!button || button.id === "play" || button.closest("dialog")) return;
    setTimeout(() => {
      if (!button.isConnected || !button.disabled || button.dataset.busy) return;
      button.dataset.busy = "true";
      const started = performance.now();
      const timer = setInterval(() => {
        const busy = button.isConnected && button.disabled && (working(button) || working($("status")) || (button.id === "send-comment" && performance.now() - started < 10000));
        if (busy) return;
        clearInterval(timer);
        delete button.dataset.busy;
        if (!$("error").hidden) return;
        button.dataset.done = "true";
        setTimeout(() => delete button.dataset.done, 1100);
      }, 120);
    }, 30);
  });
}

/** Slides one marker to the active entry of each navigation. */
function startMarkers() {
  for (const nav of document.querySelectorAll("[data-marker]")) {
    const marker = nav.querySelector(".marker");
    const items = [...nav.querySelectorAll(nav.dataset.marker)];
    const place = () => {
      const active = items.find((n) => n.classList.contains("active") && n.offsetWidth);
      if (!active?.offsetWidth) return;
      marker.style.width = `${active.offsetWidth}px`;
      marker.style.height = `${active.offsetHeight}px`;
      marker.style.transform = `translate(${active.offsetLeft}px,${active.offsetTop}px)`;
      requestAnimationFrame(() => nav.classList.add("ready"));
    };
    items.forEach((n) => watch(n, place, { attributes: true, attributeFilter: ["class"] }));
    new ResizeObserver(place).observe(nav);
    place();
  }
}

function startPlayer() {
  const player = $("player");
  const expand = $("player-expand");
  const position = $("scene-position");
  const playButton = $("scene-play");
  const toggle = (open) => {
    player.dataset.expanded = open;
    expand.setAttribute("aria-expanded", open);
  };
  expand.addEventListener("click", () => toggle(player.dataset.expanded !== "true"));
  player.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || player.dataset.expanded !== "true") return;
    toggle(false);
    expand.focus();
  });
  watch($("scene-clock"), () => {
    player.style.setProperty("--progress", Math.min(1, position.value / (position.max || 1)).toFixed(4));
    playButton.dataset.running = playButton.textContent.startsWith("Ⅱ");
  });
  for (const copy of document.querySelectorAll("[data-mirror]")) {
    const source = $(copy.dataset.mirror);
    const sync = () => copy.textContent !== source.textContent && (copy.textContent = source.textContent);
    watch(source, sync);
    sync();
  }
}

/** Turns "2 de 5 bloques" into a bar; without block counts it stays indeterminate. */
function startOperationBar() {
  const root = $("operation-progress");
  const blocks = root.querySelector('[data-op="blocks"]');
  const bar = root.querySelector(".op-bar");
  watch(blocks, () => {
    const match = /^(\d+) de (\d+)/.exec(blocks.textContent);
    bar.classList.toggle("known", !!match);
    bar.style.setProperty("--done", match ? Math.max(0.04, match[1] / match[2]) : 1);
  });
  // A finished job steps aside by itself; Registro can bring it back.
  let timer;
  const leave = () => {
    clearTimeout(timer);
    if (root.dataset.state !== "success" || root.hidden) return;
    timer = setTimeout(() => (root.matches(":hover, :focus-within") ? leave() : (root.hidden = true)), 6000);
  };
  watch(root, leave, { attributes: true, attributeFilter: ["data-state", "hidden"] });
}

/** A skeleton must not wait forever when its request failed. */
function startSkeletons() {
  watch(
    $("error"),
    () => {
      if ($("error").hidden) return;
      const view = document.querySelector(".view:not([hidden])");
      view.querySelectorAll(".skeleton").forEach((skeleton) => {
        const box = Object.assign(document.createElement("div"), { className: "empty" });
        const retry = Object.assign(document.createElement("button"), { type: "button", className: "button outline small-button", textContent: "Reintentar" });
        retry.addEventListener("click", () => document.querySelector(`.nav-btn[data-view="${view.id.replace("view-", "")}"]`).click());
        box.append("No se pudo cargar. ", retry);
        skeleton.replaceWith(box);
      });
    },
    { attributes: true, attributeFilter: ["hidden"] },
  );
}

export function startFeedback() {
  startButtons();
  startMarkers();
  startPlayer();
  startOperationBar();
  startSkeletons();
}
