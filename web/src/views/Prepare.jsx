import Disclosure from "../components/Disclosure.jsx";
import { Select, Switch } from "../components/Field.jsx";
import { ChevronIcon } from "../components/Icons.jsx";
import Pane from "../components/Pane.jsx";

const GUIDE = `Gizmito disfruta viajar en moto con su papá. Hoy imaginaremos una aventura entre hermanos, hablando de lo que les gusta sentir durante un paseo y de viajar de forma segura.

Perlita quiere saber cómo se prepara Gizmito antes de salir y qué le resulta divertido o un poco aterrador.

Los hermanos reflexionan sobre conocer lugares nuevos, descansar juntos al llegar a casa y agradecer a los espectadores por acompañarlos.`;

function Script() {
  return (
    <div className="setup-script">
      <h2>Idea y material</h2>
      <div className="sheet-head">
        <div className="sheet-cover" id="prep-hero" aria-hidden="true">
          <img src="/assets/Gizmito.png" alt="" width="160" height="160" />
          <img src="/assets/Perlita.png" alt="" width="160" height="160" />
        </div>
        <div className="sheet-title">
          <label htmlFor="title">Título del episodio</label>
          <input id="title" maxLength={140} defaultValue="Aventuras sobre ruedas" required autoComplete="off" />
        </div>
      </div>
      <Disclosure title="Taller de ideas con IA" detail="Crea una idea o genera un relato" className="idea-workshop">
        <p className="hint">Propón una idea, genera la historia o pauta y luego prepara el guion. En IA real cada paso consume tokens. Las voces se generan después de aprobar.</p>
        <label htmlFor="idea-premise">Idea del episodio</label>
        <textarea id="idea-premise" rows={3} maxLength={1600} placeholder="Ejemplo: Gizmito encuentra un mapa dibujado a mano y Perlita cree que es un tesoro." />
        <div className="actions">
          <button type="button" id="propose-idea" className="button outline">
            Proponer idea
          </button>
          <button type="button" id="generate-story" className="button outline">
            Generar historia
          </button>
        </div>
        <p id="idea-status" className="hint" role="status" />
      </Disclosure>
      <label htmlFor="guide" id="guide-label">
        Texto guía
      </label>
      <textarea id="guide" rows={12} minLength={10} maxLength={12000} required defaultValue={GUIDE} />
      <p className="hint" id="guide-hint">
        Separa los apartados con líneas en blanco. Si tienes un cuento completo, elige Lectura íntegra o Podcast dialogado.
      </p>
      <div id="source-advice" className="source-advice" hidden>
        ¿Ya tienes una historia completa? Selecciona Lectura íntegra para conservar todos sus párrafos y el final, o Podcast dialogado para que ambos la comenten.
      </div>
    </div>
  );
}

function Settings() {
  return (
    <div className="setup-options">
      <h2>Formato</h2>
      <p className="hint">Elige lo esencial. El motor se ocupa del resto.</p>
      <Select
        id="source-mode"
        label="Tipo de episodio"
        value="podcast"
        options={[
          ["guide", "Pauta libre · conversar sobre un tema"],
          ["story_read", "Lectura íntegra · respetar cada palabra"],
          ["story_adapt", "Relato adaptado · narrador fijo"],
          ["podcast", "Podcast dialogado · guion previo"],
        ]}
      />
      <div id="source-kind-option" hidden>
        <Select
          id="source-kind"
          label="Tipo de material"
          value="topic"
          options={[
            ["topic", "Tema general / opinión"],
            ["story", "Historia o relato de ficción"],
            ["factual", "Actualidad / tema factual"],
          ]}
        />
      </div>
      <Select
        id="genre"
        label="Género"
        value="casual"
        options={[
          ["casual", "Podcast casual"],
          ["horror", "Historias de terror"],
          ["comedy", "Comedia"],
          ["debate", "Debate"],
          ["storytelling", "Cuentacuentos"],
          ["audience", "Preguntas del público"],
        ]}
      />
      <Switch id="audio-create" title="Generar voces" detail="Consume créditos de audio." />

      <div className="engine-status">
        <label htmlFor="mode">Motor</label>
        <select id="mode" defaultValue="live" disabled>
          <option value="live">IA real</option>
          <option value="demo">Ensayo técnico · sin IA</option>
        </select>
        <p id="mode-note" className="mode-note" role="status">
          Comprobando conexión…
        </p>
      </div>

      <Disclosure id="setup-advanced" title="Ajustes avanzados" detail="Ritmo, voces, autonomía, audiencia y pausas">
        <section className="setup-advanced-group" aria-labelledby="advanced-rhythm">
          <h3 id="advanced-rhythm">Ritmo y formato</h3>
          <div id="narrator-option" hidden>
            <Select
              id="narrator"
              label="Narrador principal"
              labelId="narrator-label"
              value="gizmito"
              options={[
                ["gizmito", "Gizmito · Perlita reacciona"],
                ["perlita", "Perlita · Gizmito reacciona"],
              ]}
            />
          </div>
          <div id="podcast-execution-option" hidden>
            <Select
              id="podcast-execution"
              label="Libertad de la conversación"
              value="organic"
              options={[
                ["organic", "Estudio libre · conversación sobre una agenda"],
                ["autonomous", "Podcast autónomo · adaptación de guion"],
                ["scripted", "Guion fijo · reproducir lo aprobado"],
              ]}
            >
              <p className="hint" id="execution-hint" />
            </Select>
          </div>
          <div id="podcast-rhythm-option" hidden>
            <Select
              id="podcast-rhythm"
              label="Ritmo del guion"
              value="dynamic"
              options={[
                ["classic", "Clásico · 2 intervenciones por bloque"],
                ["dynamic", "Ágil · 4 réplicas por bloque"],
                ["extended", "Extendido · 6 réplicas por bloque"],
              ]}
            >
              <p className="hint" id="rhythm-hint">
                Apertura y cierre: 2 intervenciones. Los bloques extensos se preparan por lotes.
              </p>
            </Select>
          </div>
          <div id="turns-option">
            <Select
              id="turns-per-beat"
              label="Turnos por apartado"
              value="3"
              options={[
                ["2", "2 · ágil"],
                ["3", "3 · equilibrado"],
                ["4", "4 · detallado"],
                ["5", "5 · extenso"],
                ["6", "6 · muy extenso"],
              ]}
            />
          </div>
          <p className="hint" id="source-mode-hint">
            El género define la actuación, no si se lee el texto completo.
          </p>
          <div id="agenda-options" hidden>
            <label htmlFor="target-minutes">Duración objetivo aproximada (minutos, opcional)</label>
            <input type="number" inputMode="numeric" id="target-minutes" min="2" max="60" placeholder="Sin objetivo" />
            <label htmlFor="extra-exchanges">Exploraciones adicionales</label>
            <input type="number" inputMode="numeric" id="extra-exchanges" min="0" max="4" defaultValue="0" />
            <p className="hint">El objetivo ayuda a planificar hasta cuatro intercambios extra, no garantiza la duración.</p>
          </div>
        </section>

        <section className="setup-advanced-group" aria-labelledby="advanced-sound">
          <h3 id="advanced-sound">Sonido y voces</h3>
          <Select
            id="voice-direction"
            label="Actuación vocal"
            value="expressive"
            options={[
              ["expressive", "Expresiva · modelo configurado"],
              ["classic", "Clásica · voz habitual"],
            ]}
          />
          <Switch id="sound-create" checked title="Dirección sonora inteligente" detail="160 sonidos locales. Efectos y murmullo de público simulado bajo las voces, continuidad y mezcla automática." />
          <div id="audience-production-option">
            <Select
              id="audience-mode"
              label="Producción de cabina"
              value="auto"
              options={[
                ["auto", "Automática · adaptada al género"],
                ["live", "Podcast con público · en vivo"],
                ["bookends", "Público solo en apertura y cierre"],
                ["off", "Sin producción adicional de público"],
              ]}
            >
              <p className="hint" id="audience-production-hint">
                Murmullo, aplausos y reacciones simuladas; no representan a espectadores reales.
              </p>
            </Select>
          </div>
          <label htmlFor="sound-level" className="slider-label">
            <span>Presencia sonora</span>
            <span id="sound-level-value">100%</span>
          </label>
          <input type="range" id="sound-level" min="0" max="100" defaultValue="100" aria-label="Presencia sonora en emisión y exportación" />
          <Switch id="conversational-audio" checked title="Audio conversacional · toma conjunta" detail="En Estudio libre con voces expresivas y reserva: mezcla reacciones breves y sintetiza dos intervenciones compatibles juntas. Si no es posible, conserva la voz individual." />
        </section>

        <section className="setup-advanced-group" aria-labelledby="advanced-autonomy">
          <h3 id="advanced-autonomy">Autonomía y memoria</h3>
          <Switch id="autonomous-studio" checked title="Estudio autónomo · piloto" detail="Memoria compartida, rutas de intercambio y ramas moderadas del público. Aprueba automáticamente únicamente una pauta validada; si la revisión no la valida, requiere revisión." />
          <Switch id="continuous-show" checked title="Emisión continua" detail="Responde al público, continúa con los temas preparados y se despide automáticamente al terminar la última ronda." />
          <Switch id="dynamic-create" checked title="Conversación dinámica" detail="Interrupciones, reacciones y pausas. Las reacciones habladas usan créditos adicionales." />
          <Switch id="natural-turntaking" checked title="Turnos naturales · palabra flexible" detail="En Estudio libre: réplicas con contenido, entradas anticipadas con audio conversacional y posibilidad de conservar la palabra en intercambios sin hechos nuevos." />
          <Switch id="fluid-create" checked title="Dirección conversacional fluida" detail="Intenciones, estado emocional y cesión de palabra." />
          <Switch id="memory-create" checked title="Memoria entre episodios y aprendizaje editorial" detail="Recupera conversaciones relacionadas y adapta el ritmo. No usa comentarios privados como recuerdos del programa." />
        </section>

        <section className="setup-advanced-group" aria-labelledby="advanced-audience">
          <h3 id="advanced-audience">Audiencia y moderación</h3>
          <label htmlFor="audience-break-seconds">Ventana mínima de audiencia entre temas (segundos)</label>
          <input id="audience-break-seconds" type="number" min="0" max="120" defaultValue="15" />
          <Switch id="automatic-moderation" checked title="Moderación automática" detail="Clasifica al llegar: aptos, revisión humana y rechazados. Solo los aptos pueden llegar a las voces." />
          <Switch id="audience-intelligence" checked title="Inteligencia de audiencia" detail="Prioridad por pertinencia, preguntas y equidad entre espectadores; cola limitada y moderación antes de responder." />
        </section>

        <section className="setup-advanced-group" aria-labelledby="advanced-promotions">
          <h3 id="advanced-promotions">Pausas comerciales</h3>
          <Disclosure id="promotion-panel" title="Pausas comerciales" detail="Hasta dos anuncios durante el episodio">
            <div id="promotion-fields" />
            <button type="button" id="add-promotion" className="button outline">
              Añadir pausa comercial
            </button>
            <p className="hint">Texto, beneficios y llamada a la acción autorizados por el operador. Se indica que es publicidad y se vuelve al tema.</p>
          </Disclosure>
        </section>
      </Disclosure>
    </div>
  );
}

function Plan() {
  return (
    <details id="plan-panel" className="plan-panel" hidden open>
      <summary>
        <div>
          <h2 id="plan-heading">Guion editorial</h2>
          <p id="plan-status" className="hint" />
        </div>
        <span className="chevron">
          <ChevronIcon />
        </span>
      </summary>
      <div id="plan-content" />
      <div className="plan-refine">
        <label htmlFor="plan-refine">Indicación para afinar</label>
        <textarea id="plan-refine" rows={2} maxLength={400} placeholder="Ejemplo: más corto, Perlita más traviesa, menos miedo" />
      </div>
      <div className="actions plan-actions">
        <button id="plan-approve" type="button" className="button primary">
          Aprobar guion
        </button>
        <button id="plan-use-ai" type="button" className="button outline" hidden>
          Rehacer esta pauta con IA
        </button>
        <button id="plan-save" type="button" className="button outline" disabled>
          Guardar y revisar
        </button>
        <button id="plan-refine-btn" type="button" className="button outline">
          Afinar guion
        </button>
        <button id="plan-review-btn" type="button" className="button outline" hidden>
          Revisar guion
        </button>
        <button id="plan-regenerate" type="button" className="button outline">
          Regenerar guion
        </button>
      </div>
    </details>
  );
}

export default function Prepare() {
  return (
    <Pane id="prepare" hidden={false}>
      <Plan />
      <details id="setup-panel" className="setup-panel" open>
        <summary>
          <span>
            <strong>Material y ajustes del episodio</strong>
            <small id="setup-caption">Define qué se conversará hoy</small>
          </span>
          <span className="chevron">
            <ChevronIcon />
          </span>
        </summary>
        <form id="setup" className="setup-grid">
          <Script />
          <Settings />
          <div className="setup-actions">
            <div className="setup-action-copy"><strong>Todo listo para preparar</strong><span>Podrás revisar el guion antes de emitir, si el flujo lo requiere.</span></div>
            <button type="submit" id="create" className="button primary" disabled>
              Preparar episodio
            </button>
          </div>
        </form>
      </details>
    </Pane>
  );
}
