import { useEffect, useRef, useState } from "react";
import { actionFor } from "./confirmLabels.js";

let present;

/** Promise version of window.confirm with the same message and the same answer. */
export function confirmDialog(message) {
  return present ? present(message) : Promise.resolve(window.confirm(message));
}

export function ConfirmHost() {
  const dialog = useRef(null);
  const answer = useRef(null);
  const [message, setMessage] = useState("");
  const { label, danger } = actionFor(message);

  useEffect(() => {
    present = (text) =>
      new Promise((resolve) => {
        answer.current?.(false);
        answer.current = resolve;
        setMessage(text);
        dialog.current.returnValue = "";
        if (!dialog.current.open) dialog.current.showModal();
      });
    return () => {
      present = undefined;
    };
  }, []);

  const settle = () => {
    const resolve = answer.current;
    answer.current = null;
    resolve?.(dialog.current.returnValue === "yes");
  };

  return (
    <dialog ref={dialog} className="confirm" aria-labelledby="confirm-text" onClose={settle} onClick={(e) => e.target === dialog.current && dialog.current.close()}>
      <form method="dialog">
        <p id="confirm-text">{message}</p>
        <div className="actions">
          {/* First in order, so an accidental Enter never deletes or spends. */}
          <button type="submit" value="no" className="button outline">
            Cancelar
          </button>
          <button type="submit" value="yes" className={`button ${danger ? "danger" : "primary"}`}>
            {label}
          </button>
        </div>
      </form>
    </dialog>
  );
}
