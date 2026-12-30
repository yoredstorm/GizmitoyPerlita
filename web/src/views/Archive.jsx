import { Skeleton } from "../components/Field.jsx";

export default function Archive() {
  return (
    <section id="view-archive" className="view" hidden>
      <div className="page-head">
        <h1>Episodios</h1>
        <button id="archive-new" type="button" className="button primary">
          Nuevo episodio
        </button>
      </div>
      <p className="lede">Retoma una pauta en pausa o vuelve a un programa anterior.</p>
      <div id="archive-list" className="archive-list">
        <Skeleton rows={5} label="Cargando episodios…" />
      </div>
      <section>
        <div className="section-head">
          <h2>Memoria del podcast</h2>
          <span id="program-memory-count" className="count" />
        </div>
        <p className="hint">Intercambios emitidos, con episodio y turno de origen.</p>
        <form id="program-memory-form" className="program-memory-form">
          <label>
            Buscar recuerdos
            <input id="program-memory-query" type="search" maxLength={500} placeholder="Ej. paseo, juguetes, miedo" />
          </label>
          <label>
            Modo
            <select id="program-memory-mode" defaultValue="live">
              <option value="live">IA real</option>
              <option value="demo">Demostración</option>
            </select>
          </label>
          <button type="submit" className="button outline">
            Buscar
          </button>
        </form>
        <div id="program-memory-results" className="memory-results">
          <Skeleton rows={2} label="Buscando memoria guardada…" />
        </div>
      </section>
    </section>
  );
}
