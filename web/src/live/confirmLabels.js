/** Names the accept button after what it will do. */
export function actionFor(message) {
  if (/^¿Olvidar/.test(message)) return { label: "Olvidar", danger: true };
  if (/^¿Descartar/.test(message)) return { label: "Descartar", danger: true };
  if (/aprobar/i.test(message)) return { label: "Aprobar", danger: false };
  return { label: "Continuar", danger: false };
}
