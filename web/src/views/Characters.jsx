import Disclosure from "../components/Disclosure.jsx";
import { Skeleton } from "../components/Field.jsx";

export default function Characters() {
  return (
    <section id="view-characters" className="view" hidden>
      <div className="page-head">
        <h1>Presentadores</h1>
        <div className="profile-picker" role="group" aria-label="Elegir personaje">
          <button type="button" data-profile-focus="gizmito" aria-pressed="true">
            <img src="/assets/Gizmito.png" alt="" width="32" height="32" />
            Gizmito
          </button>
          <button type="button" data-profile-focus="perlita" aria-pressed="false">
            <img src="/assets/Perlita.png" alt="" width="32" height="32" />
            Perlita
          </button>
          <button type="button" data-profile-focus="both" aria-pressed="false">
            Comparar
          </button>
        </div>
      </div>
      <p className="lede">Edita su identidad, personalidad y voz. Los cambios guardados se aplican a la próxima intervención generada por IA.</p>
      <div className="profile-grid" id="profiles">
        <Skeleton rows={2} tall label="Cargando fichas…" />
      </div>
      <Disclosure title="Comparar voces A/B" detail="Voces separadas frente a una toma conjunta">
        <div id="dialogue-audition">
          <p className="hint">Mismo diálogo de cuatro intervenciones, mismas voces guardadas y modelo expresivo. Cada botón consume créditos; compara de oído el ritmo y las reacciones.</p>
          <div className="actions">
            <button id="audition-single" type="button" className="button outline">
              A · Voces separadas
            </button>
            <button id="audition-joint" type="button" className="button outline">
              B · Diálogo conjunto
            </button>
          </div>
          <p id="audition-status" className="hint" aria-live="polite" />
          <audio id="audition-audio-single" aria-label="A · Voces separadas" className="profile-preview-audio" controls hidden />
          <audio id="audition-audio-joint" aria-label="B · Diálogo conjunto" className="profile-preview-audio" controls hidden />
        </div>
      </Disclosure>
    </section>
  );
}
