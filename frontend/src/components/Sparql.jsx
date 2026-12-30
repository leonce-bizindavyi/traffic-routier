import { useState } from 'react';
import { Database, Play } from 'lucide-react';
import { request, useApi } from '../lib/api';
import { useStore } from '../lib/store';
import { clock } from '../lib/format';
import { Loaded, Panel } from './ui';

const short = (v) => {
  if (v === true) return 'oui';
  if (v === false) return 'non';
  if (typeof v === 'number') return v.toLocaleString('fr-FR');
  return v == null ? '—' : String(v).replace('https://example.org/traffic/id/', 'd:').replace('https://example.org/traffic#', 'tr:');
};

export default function Sparql() {
  const { time } = useStore();
  const catalog = useApi('/sparql/');
  const [active, setActive] = useState('q5');
  const [draft, setDraft] = useState(null);
  const [out, setOut] = useState({ data: null, error: null, loading: false });

  const text = draft ?? catalog.data?.find((q) => q.id === active)?.query ?? '';
  const run = async () => {
    setOut((o) => ({ ...o, loading: true }));
    try {
      const data = await request('/sparql/', { body: { query: text, t: time } });
      setOut({ data: { ...data, at: time }, error: null, loading: false });
    } catch (err) {
      setOut({ data: null, error: err.message, loading: false });
    }
  };
  const d = out.data;
  return (
    <div className="split sparql">
      <Panel title="Questions au graphe" icon={Database}>
        <Loaded state={catalog}>
          {(queries) => (
            <div className="query-side">
              <div className="cards">
                {queries.map((q) => (
                  <button key={q.id} type="button" className="card" aria-pressed={active === q.id}
                    onClick={() => { setActive(q.id); setDraft(null); setOut({ data: null, error: null, loading: false }); }}>
                    <strong>{q.id.toUpperCase()} — {q.title}</strong><span>{q.question}</span>
                  </button>
                ))}
              </div>
              <textarea value={text} onChange={(e) => setDraft(e.target.value)} spellCheck="false" aria-label="Requête SPARQL" />
              <button type="button" className="primary" onClick={run} disabled={out.loading}><Play size={15} />{out.loading ? 'Exécution…' : `Exécuter à ${clock(time)}`}</button>
            </div>
          )}
        </Loaded>
      </Panel>
      <Panel title="Résultats" tools={d && <span className="hint">{d.count} ligne{d.count > 1 ? 's' : ''}{d.truncated ? ' (limité)' : ''}, état du réseau à {clock(d.at)}</span>}>
        {out.error && <p className="notice error" role="alert">{out.error}</p>}
        {!d && !out.error && <p className="notice">Choisissez une question ou modifiez la requête, puis exécutez-la.</p>}
        {d && !d.results.length && <p className="notice">Aucun résultat à cet instant. Essayez une heure de pointe, par exemple 07:45 ou 17:00.</p>}
        {d?.results.length > 0 && (
          <table>
            <thead><tr>{d.columns.map((c) => <th key={c}>{c}</th>)}</tr></thead>
            <tbody>{d.results.map((r, i) => <tr key={i}>{d.columns.map((c) => <td key={c}>{short(r[c])}</td>)}</tr>)}</tbody>
          </table>
        )}
      </Panel>
    </div>
  );
}
