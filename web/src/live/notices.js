import { commentKeys, commentText, currentEpisode } from "./newItems.js";
import { pushToast, removeWhere } from "./toastStore.js";

const $ = (id) => document.getElementById(id);
const watch = (node, fn, options = { childList: true }) => new MutationObserver(fn).observe(node, options);

/** Broadcast change worth announcing, or null. Opening another episode is not one. */
export function lampNotice(before, after) {
  if (!before || before.episode !== after.episode || before.text === after.text) return null;
  if (after.text === "ON AIR") return ["Al aire", "success"];
  if (after.text === "FINALIZADO") return ["Episodio terminado", "success"];
  if (before.text === "ON AIR" && after.text === "EN PAUSA") return ["Emisión en pausa", "info"];
  if (before.text === "ON AIR" && after.text.startsWith("RECUPERANDO")) return ["Recuperando la reserva de emisión", "info"];
  return null;
}

/** Compares two {key: {name, status}} maps of the same episode. */
export function commentNotices(before, after) {
  const notices = [];
  for (const [key, now] of Object.entries(after)) {
    const old = before[key];
    if (!old) notices.push([`Comentario de ${now.name} recibido`, "info"]);
    else if (old.status !== now.status && now.status === "Atendido") notices.push([`Respondieron a ${now.name}`, "success"]);
    else if (old.status !== now.status && now.status === "Rechazado") notices.push([`El comentario de ${now.name} no pasó la moderación`, "info"]);
  }
  return notices;
}

function bridgeAppMessages() {
  const toast = $("toast");
  const error = $("error");
  const isAppError = (t) => t.kind === "error" && t.onClose;
  watch(toast, () => pushToast(toast.textContent));
  watch($("error-text"), () => pushToast($("error-text").textContent, "error", () => $("dismiss-error").click()));
  // app.js hides #error when it starts something new: the old failure is stale.
  watch(error, () => error.hidden && removeWhere(isAppError), { attributes: true, attributeFilter: ["hidden"] });
}

function announceBroadcast() {
  const lamp = $("on-air-lamp");
  let before = null;
  let finished = null;
  watch(lamp, () => {
    const after = { text: lamp.textContent.trim(), episode: currentEpisode() };
    const notice = lampNotice(before, after);
    before = after;
    if (!notice || (after.text === "FINALIZADO" && finished === after.episode)) return;
    if (after.text === "FINALIZADO") finished = after.episode;
    pushToast(...notice);
  });
}

function announceComments() {
  const root = $("comments");
  let episode = null;
  let before = {};
  watch(root, () => {
    const rows = [...root.querySelectorAll(".comment")];
    const keys = commentKeys(rows.map(commentText));
    const after = Object.fromEntries(rows.map((row, i) => [keys[i], { name: row.querySelector("strong").textContent, status: row.querySelector(".badge").textContent }]));
    if (episode === currentEpisode()) commentNotices(before, after).forEach((n) => pushToast(...n));
    episode = currentEpisode();
    before = after;
  });
}

/** Two misses in a row mean the studio is unreachable; one can be a slow answer. */
function watchConnection(period = 10000) {
  let misses = 0;
  const lost = "Se perdió la conexión con el estudio";
  const check = async () => {
    if (document.hidden) return;
    let ok = false;
    try {
      ok = (await fetch("/api/config", { cache: "no-store", signal: AbortSignal.timeout(8000) })).ok;
    } catch {
      // Unreachable or too slow: counted below.
    }
    const wasLost = misses >= 2;
    misses = ok ? 0 : misses + 1;
    if (misses === 2) {
      document.body.dataset.connection = "lost";
      pushToast(lost, "error");
    } else if (ok && wasLost) {
      delete document.body.dataset.connection;
      removeWhere((t) => t.text === lost);
      pushToast("Conexión recuperada", "success");
    }
  };
  setInterval(check, period);
  window.addEventListener("offline", check);
  window.addEventListener("online", check);
}

export function startNotices() {
  bridgeAppMessages();
  announceBroadcast();
  announceComments();
  watchConnection();
}
