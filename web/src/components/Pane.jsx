/* Panels are hidden, never unmounted: the audio monitor must survive navigation. */
export default function Pane({ id, hidden = true, children }) {
  return (
    <div id={`workspace-${id}`} className="workspace-pane" role="tabpanel" aria-labelledby={`tab-${id}`} data-studio-panel={id} hidden={hidden}>
      {children}
    </div>
  );
}
