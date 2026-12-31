import { Skeleton } from "../components/Field.jsx";

export default function Archive() {
  return (
    <section id="view-archive" className="view">
      <div className="page-head">
        <h1>Episodios</h1>
        <button id="archive-new" type="button" className="button primary">
          Nuevo episodio
        </button>
      </div>
      <div className="archive-tabs" role="tablist" aria-label="Episodios">
        <button type="button" id="archive-tab-library" className="archive-tab active" role="tab" aria-selected="true" aria-controls="archive-library" data-archive-tab="library">
          Biblioteca
        </button>
        <button type="button" id="archive-tab-memory" className="archive-tab" role="tab" aria-selected="false" aria-controls="archive-memory" data-archive-tab="memory">
          Memoria
        </button>
      </div>
      <div id="archive-library" role="tabpanel" aria-labelledby="archive-tab-library">
        <p className="lede">Retoma una pauta en pausa o vuelve a un programa anterior.</p>
        <div id="archive-list" className="archive-list">
          <Skeleton rows={5} label="Cargando episodios…" />
        </div>
      </div>
      <div id="archive-memory" role="tabpanel" aria-labelledby="archive-tab-memory" hidden>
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
      </div>
    </section>
  );
}
