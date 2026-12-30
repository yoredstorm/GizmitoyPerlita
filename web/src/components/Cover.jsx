function Host({ id, name }) {
  return (
    <article className={`host host-${id}`} id={`host-${id}`}>
      <span className="rings" aria-hidden="true">
        <i />
        <i />
        <i />
        <i />
      </span>
      <span className="halo" aria-hidden="true" />
      <img className="portrait" src={`/assets/${name}.png`} alt={name} width="520" height="520" />
      <div className="host-label">
        <h3>{name}</h3>
        <span id={`emotion-${id}`}>En espera</span>
      </div>
    </article>
  );
}

/* Signature element: whoever speaks comes forward and lights the cover. */
export default function Cover() {
  return (
    <div className="cover" id="cover" data-speaker="none" data-live="false" data-duo="false" data-mood="even">
      <span className="light light-gizmito" aria-hidden="true" />
      <span className="light light-perlita" aria-hidden="true" />
      <div className="cover-top">
        <span id="mode-badge" className="stage-label">
          <span className="record-dot" />
          ENSAYO
        </span>
        <span id="episode-time" className="stage-label">
          00:00 de audio
        </span>
      </div>
      <h2 id="episode-title">Gizmito &amp; Perlita</h2>
      <div className="hosts">
        <Host id="gizmito" name="Gizmito" />
        <Host id="perlita" name="Perlita" />
      </div>
      <p className="cue" id="cover-cue" aria-hidden="true" hidden />
    </div>
  );
}
