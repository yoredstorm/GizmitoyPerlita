import { PlusIcon } from "./Icons.jsx";

export default function Disclosure({ id, title, detail, className = "", children }) {
  return (
    <details id={id} className={`control-disclosure ${className}`.trim()}>
      <summary>
        <span>
          <strong>{title}</strong>
          {detail && <small>{detail}</small>}
        </span>
        <span className="disclosure-plus" aria-hidden="true">
          <PlusIcon />
        </span>
      </summary>
      <div className="disclosure-body">{children}</div>
    </details>
  );
}
