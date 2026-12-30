export function Select({ id, label, labelId, options, value, disabled, children }) {
  return (
    <div className="field">
      <label htmlFor={id} id={labelId}>
        {label}
      </label>
      <select id={id} defaultValue={value} disabled={disabled}>
        {options.map(([key, text]) => (
          <option key={key} value={key}>
            {text}
          </option>
        ))}
      </select>
      {children}
    </div>
  );
}

/* app.js hides some of these through closest("label"), so the label is the root. */
export function Switch({ id, title, detail, checked = false }) {
  return (
    <label className="switch-line" htmlFor={id}>
      <input type="checkbox" id={id} defaultChecked={checked} />
      <span>
        {title}
        {detail && <small>{detail}</small>}
      </span>
    </label>
  );
}

export function Skeleton({ rows = 3, tall = false, label }) {
  return (
    <div className={`skeleton${tall ? " tall" : ""}`} role="status">
      <span className="sr-only">{label}</span>
      {Array.from({ length: rows }, (_, i) => (
        <i key={i} aria-hidden="true" />
      ))}
    </div>
  );
}
