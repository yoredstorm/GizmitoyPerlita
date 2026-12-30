/* Real loudness, read from the meters audio-monitor.js already measures (RMS dBFS). */
const FLOOR = -48;
const CEILING = -14;

/** "-23.4 dBFS" -> 0..1. A dash means no signal is being measured. */
export function levelFromText(text) {
  const db = Number.parseFloat(text);
  if (!Number.isFinite(db)) return 0;
  return Math.max(0, Math.min(1, (db - FLOOR) / (CEILING - FLOOR)));
}

/** The listener lane is shared; its label says whose voice it carries. */
export function levelsFromMeters({ gizmito, perlita, listener, listenerName }) {
  const levels = { gizmito: levelFromText(gizmito), perlita: levelFromText(perlita) };
  const who = /Perlita/.test(listenerName) ? "perlita" : /Gizmito/.test(listenerName) ? "gizmito" : null;
  if (who) levels[who] = Math.max(levels[who], levelFromText(listener));
  return levels;
}

/** Fast attack, slow release: follows syllables without flicker. */
export const follow = (current, target) => current + (target - current) * (target > current ? 0.45 : 0.12);

export function createMeterReader(root = document) {
  const meter = (lane) => root.querySelector(`[data-meter="${lane}"]`);
  const lanes = { gizmito: meter("gizmito"), perlita: meter("perlita"), listener: meter("listener") };
  const label = root.querySelector('[data-monitor="listener"]');
  return () =>
    levelsFromMeters({
      gizmito: lanes.gizmito.textContent,
      perlita: lanes.perlita.textContent,
      listener: lanes.listener.textContent,
      listenerName: label.textContent,
    });
}
