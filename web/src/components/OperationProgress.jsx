import { CloseIcon } from "./Icons.jsx";

export default function OperationProgress() {
  return (
    <aside id="operation-progress" className="operation-progress" aria-label="Estado de preparación" hidden>
      <div className="op-heading">
        <span className="op-indicator" aria-hidden="true" />
        <strong data-op="title" />
        <span className="op-elapsed" data-op="elapsed" aria-label="Tiempo transcurrido" aria-live="off">
          0:00
        </span>
        <button className="op-close" data-op="close" type="button" aria-label="Cerrar seguimiento" hidden>
          <CloseIcon />
        </button>
      </div>
      <span className="op-bar" aria-hidden="true">
        <i />
      </span>
      <div role="status" aria-live="polite" aria-atomic="true">
        <p className="op-stage" data-op="stage" />
        <p className="op-detail" data-op="detail" hidden />
        <p className="op-blocks" data-op="blocks" hidden />
      </div>
      <p className="op-wait" data-op="wait" aria-live="off" hidden />
      <p className="op-connection" data-op="connection" />
      <details className="op-history" data-op="history" hidden>
        <summary>Ver actividad</summary>
        <ol data-op="history-list" />
      </details>
    </aside>
  );
}
