export function Panel({ title, icon: Icon, tools, children, className = '' }) {
  return (
    <section className={`panel ${className}`}>
      <header className="panel-header">
        <h2 className="panel-title">
          {Icon && <Icon size={16} aria-hidden="true" />}
          {title}
        </h2>
        {tools && <div className="panel-tools">{tools}</div>}
      </header>
      <div className="panel-body">{children}</div>
    </section>
  );
}

/** Affiche erreur, chargement ou contenu. */
export function Loaded({ state, children }) {
  if (state.error) return <p className="notice error" role="alert">{state.error}</p>;
  if (!state.data) return <p className="notice">Chargement…</p>;
  return children(state.data);
}

export function Segmented({ label, value, options, onChange }) {
  return (
    <div className="segmented" role="group" aria-label={label}>
      {options.map(([v, text]) => (
        <button key={v} type="button" aria-pressed={v === value} onClick={() => onChange(v)}>
          {text}
        </button>
      ))}
    </div>
  );
}
