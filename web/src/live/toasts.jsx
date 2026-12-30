import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { AlertIcon, CheckIcon, CloseIcon, InfoIcon } from "../components/Icons.jsx";
import { TOAST_MS, removeToast, toastStore } from "./toastStore.js";

const ICONS = { success: CheckIcon, info: InfoIcon, error: AlertIcon };

function Toast({ id, text, kind, turn, onClose }) {
  const [paused, setPaused] = useState(false);
  const [leaving, setLeaving] = useState(false);
  const left = useRef(TOAST_MS);
  const Icon = ICONS[kind];

  useEffect(() => {
    left.current = TOAST_MS;
  }, [turn]);
  useEffect(() => {
    if (kind === "error" || paused || leaving) return undefined;
    const started = performance.now();
    const timer = setTimeout(() => setLeaving(true), left.current);
    return () => {
      clearTimeout(timer);
      left.current = Math.max(900, left.current - (performance.now() - started));
    };
  }, [kind, paused, leaving, turn]);
  useEffect(() => {
    if (!leaving) return undefined;
    const timer = setTimeout(() => {
      removeToast(id);
      onClose?.();
    }, 170);
    return () => clearTimeout(timer);
  }, [leaving, id, onClose]);

  return (
    <li
      className={`toast toast-${kind}${leaving ? " leaving" : ""}`}
      role={kind === "error" ? "alert" : "status"}
      onPointerEnter={() => setPaused(true)}
      onPointerLeave={() => setPaused(false)}
      onFocus={() => setPaused(true)}
      onBlur={() => setPaused(false)}
    >
      <span className="toast-icon">
        <Icon />
      </span>
      <p>{text}</p>
      <button type="button" aria-label="Cerrar aviso" onClick={() => setLeaving(true)}>
        <CloseIcon />
      </button>
    </li>
  );
}

export function ToastStack() {
  const list = useSyncExternalStore(toastStore.subscribe, toastStore.get);
  return (
    <ol className="toasts" aria-label="Avisos">
      {list.map((toast) => (
        <Toast key={toast.id} {...toast} />
      ))}
    </ol>
  );
}
