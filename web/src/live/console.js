// Existing monitor values are measured RMS, not a synthetic "VU" animation.
export function meterReading(text) {
  const match = /^(-?\d+(?:\.\d+)?)\s*dBFS$/.exec(text.trim());
  if (!match) return { signal: false, fraction: 0, text: "—" };
  const db = Number(match[1]);
  return { signal: true, db, fraction: Math.max(0, Math.min(1, (db + 60) / 60)), text: match[0] };
}
export function startConsole(root = document) {
  const status = root.getElementById("mixer-status");
  const lanes = [...root.querySelectorAll("[data-console-meter]")].map(meter => {
    const lane = meter.dataset.consoleMeter;
    return {
      meter, source: root.querySelector(`[data-meter="${lane}"]`),
      reading: root.querySelector(`[data-console-reading="${lane}"]`),
      state: root.querySelector(`[data-console-state="${lane}"]`),
    };
  });
  const listener = root.querySelector('[data-meter="listener"]');
  const listenerName = root.querySelector('[data-monitor="listener"]');
  const mode = root.querySelector('[data-monitor="mode"]');
  const sync = () => {
    let measured = false;
    for (const lane of lanes) {
      let info = meterReading(lane.source.textContent);
      const voice = /Gizmito/.test(listenerName.textContent) ? "gizmito" : /Perlita/.test(listenerName.textContent) ? "perlita" : "";
      if (lane.meter.dataset.consoleMeter === voice) {
        const extra = meterReading(listener.textContent);
        if (extra.signal && (!info.signal || extra.db > info.db)) info = extra;
      }
      measured ||= info.signal;
      lane.meter.style.setProperty("--meter-level", info.fraction.toFixed(3));
      if (lane.reading.textContent !== info.text) lane.reading.textContent = info.text;
      lane.state.textContent = info.signal ? "Señal medida" : "Sin señal";
      lane.meter.dataset.signal = String(info.signal);
    }
    status.textContent = mode.textContent.startsWith("Emisión del servidor") ? "Servidor · mezcla única" : measured ? "Señal local medida" : "Sin señal local";
  };
  const observer = new MutationObserver(sync);
  for (const lane of lanes) observer.observe(lane.source,{childList:true,subtree:true,characterData:true});
  observer.observe(listener,{childList:true,subtree:true,characterData:true});
  observer.observe(listenerName,{childList:true,subtree:true,characterData:true});
  observer.observe(mode,{childList:true,subtree:true,characterData:true});
  sync();
}
