export const MAX_TOASTS = 3;
export const TOAST_MS = 4600;

const FAILURE = /^No se pud/;
const NEUTRAL = /^(Pausa|Pulsa|Continuarás|No se prepararán|Pauta por revisar|Pauta conservada)/;
export const kindOf = (text) => (FAILURE.test(text) ? "error" : NEUTRAL.test(text) ? "info" : "success");

/** Adds or refreshes a notice. Errors are the last to give up their place. */
export function addToast(list, toast) {
  const repeated = list.find((t) => t.text === toast.text && t.kind === toast.kind);
  if (repeated) return list.map((t) => (t === repeated ? { ...t, turn: t.turn + 1 } : t));
  const next = [...list, { turn: 0, ...toast }];
  while (next.length > MAX_TOASTS) {
    const old = next.findIndex((t) => t.kind !== "error");
    next.splice(old === -1 || old === next.length - 1 ? 0 : old, 1);
  }
  return next;
}

let list = [];
let nextId = 1;
const listeners = new Set();
const publish = (value) => {
  list = value;
  listeners.forEach((fn) => fn());
};

export const toastStore = {
  subscribe: (fn) => (listeners.add(fn), () => listeners.delete(fn)),
  get: () => list,
};
export function pushToast(text, kind = kindOf(text), onClose) {
  if (text?.trim()) publish(addToast(list, { id: nextId++, text, kind, onClose }));
}
export const removeToast = (id) => publish(list.filter((t) => t.id !== id));
export const removeWhere = (test) => list.some(test) && publish(list.filter((t) => !test(t)));
