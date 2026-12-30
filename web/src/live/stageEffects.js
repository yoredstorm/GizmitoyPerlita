import { createMeterReader, follow } from "./voiceLevel.js";

const HOSTS = ["gizmito", "perlita"];
const CALM = /Asustado|Triste|Preocupado|Tierno|Susurro|Suave|Tenso/;
const LIVELY = /Feliz|Divertido|Sorpresa|Molesto|Emocionado|Juguetón/;
const DUO = /^(Interrupción|Réplica|Reacción(?! no verbal)|Escucha activa)/;
/* Ring character per mood: how long each wave lasts and how far it travels. */
const MOODS = {
  calm: { duration: 1700, reach: 1.45, opacity: 0.4, gap: 420 },
  even: { duration: 1100, reach: 1.75, opacity: 0.6, gap: 260 },
  lively: { duration: 720, reach: 2.05, opacity: 0.8, gap: 170 },
};

export function moodFrom(...labels) {
  const text = labels.join(" ");
  // A whisper stays quiet even when the emotion is a cheerful one.
  if (/Susurro/.test(text)) return "calm";
  return LIVELY.test(text) ? "lively" : CALM.test(text) ? "calm" : "even";
}

/** Who lights the cover, from the classes app.js sets on each host. */
export function stageState({ audible, speaking, scene }) {
  const live = audible.length > 0;
  const lead = live ? audible.at(-1) : speaking[0] || "none";
  return { speaker: lead, live, duo: live && (audible.length > 1 || DUO.test(scene)) };
}

export function activeCue(text) {
  const match = /^SEÑAL MEDIDA · (.+)$/.exec(text);
  return match ? match[1] : "";
}

function setData(node, values) {
  for (const [key, value] of Object.entries(values)) if (node.dataset[key] !== String(value)) node.dataset[key] = value;
}

export function startStageEffects() {
  const $ = (id) => document.getElementById(id);
  const cover = $("cover");
  const player = $("player");
  const cue = $("cover-cue");
  const hosts = Object.fromEntries(HOSTS.map((h) => [h, $(`host-${h}`)]));
  const rings = Object.fromEntries(HOSTS.map((h) => [h, [...hosts[h].querySelectorAll(".rings i")]]));
  const bars = [...player.querySelectorAll(".bars i")];
  const readMeters = createMeterReader();
  const still = window.matchMedia("(prefers-reduced-motion: reduce)");
  const level = { gizmito: 0, perlita: 0 };
  const average = { gizmito: 0, perlita: 0 };
  const lastRing = { gizmito: 0, perlita: 0 };
  const nextRing = { gizmito: 0, perlita: 0 };
  const history = new Array(bars.length).fill(0);
  let state = { speaker: "none", live: false, duo: false };
  let mood = "even";
  let frame = 0;
  let lastBar = 0;

  function toneOfTurn() {
    const card = [...$("signal-cards").querySelectorAll(".signal")].find((s) => s.firstChild?.textContent === "Tono");
    return card?.lastChild.textContent || "";
  }
  function refresh() {
    const having = (name) => HOSTS.filter((h) => hosts[h].classList.contains(name));
    const audible = having("audio-playing");
    // During a cut-in the listener is the newcomer: let it lead.
    if (audible.length > 1 && /Perlita/.test(document.querySelector('[data-monitor="listener"]').textContent)) audible.sort((a) => (a === "perlita" ? 1 : -1));
    else if (audible.length > 1) audible.sort((a) => (a === "gizmito" ? 1 : -1));
    state = stageState({ audible, speaking: having("speaking"), scene: $("scene-now").textContent });
    if (state.speaker !== "none") mood = moodFrom($(`emotion-${state.speaker}`).textContent, toneOfTurn());
    setData(cover, { ...state, mood });
    setData(player, { speaker: state.speaker, live: state.live });
    const sounding = state.live ? activeCue($("sound-live").textContent) : "";
    if (cue.dataset.text !== sounding) {
      cue.dataset.text = sounding;
      if (sounding) cue.textContent = sounding;
      cue.hidden = !sounding;
    }
    if (state.live && !frame) frame = requestAnimationFrame(tick);
  }
  function emitRing(host, now) {
    const m = MOODS[mood];
    const pool = rings[host];
    const ring = pool[nextRing[host]++ % pool.length];
    lastRing[host] = now;
    ring.animate(
      [
        { transform: "scale(.6)", opacity: m.opacity * (0.45 + level[host] * 0.55) },
        { transform: `scale(${m.reach})`, opacity: 0 },
      ],
      { duration: m.duration, easing: "cubic-bezier(.2,.7,.3,1)" },
    );
  }
  function tick(now) {
    const target = state.live ? readMeters() : { gizmito: 0, perlita: 0 };
    for (const h of HOSTS) {
      level[h] = follow(level[h], target[h]);
      if (level[h] < 0.004) level[h] = 0;
      average[h] += (level[h] - average[h]) * 0.04;
      cover.style.setProperty(`--level-${h}`, level[h].toFixed(3));
      // A wave leaves on each syllable that rises above the recent average.
      if (!still.matches && level[h] > 0.16 && level[h] > average[h] + 0.05 && now - lastRing[h] > MOODS[mood].gap) emitRing(h, now);
    }
    if (now - lastBar > 55) {
      lastBar = now;
      history.shift();
      history.push(Math.max(level.gizmito, level.perlita));
      bars.forEach((bar, i) => (bar.style.transform = `scaleY(${(0.12 + history[i] * 0.88).toFixed(3)})`));
    }
    const settled = !state.live && !level.gizmito && !level.perlita && history.every((v) => v < 0.01);
    frame = settled ? 0 : requestAnimationFrame(tick);
  }

  const observer = new MutationObserver(refresh);
  for (const h of HOSTS) {
    observer.observe(hosts[h], { attributes: true, attributeFilter: ["class"] });
    observer.observe($(`emotion-${h}`), { childList: true });
  }
  observer.observe($("scene-now"), { childList: true });
  observer.observe($("sound-live"), { childList: true });
  refresh();
}
