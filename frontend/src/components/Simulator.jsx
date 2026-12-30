import { useState } from 'react';
import { Zap } from 'lucide-react';
import { request } from '../lib/api';
import { useStore } from '../lib/store';
import { clock, mph, num } from '../lib/format';
import { Panel } from './ui';

export default function Simulator() {
  const { sensor, setSensor, network, time, horizon } = useStore();
  const [speed, setSpeed] = useState(10);
  const [state, setState] = useState({ data: null, error: null, loading: false });

  const run = async (e) => {
    e.preventDefault();
    setState((s) => ({ ...s, loading: true }));
    try {
      setState({ data: await request('/simulation/', { body: { sensor_id: sensor, speed, horizon, t: time } }), error: null, loading: false });
    } catch (err) {
      setState({ data: null, error: err.message, loading: false });
    }
  };
  const d = state.data;
  return (
    <div className="split">
      <Panel title="Et si le trafic ralentissait ici ?" icon={Zap}>
        <form className="form" onSubmit={run}>
          <label>Capteur
            <select value={sensor} onChange={(e) => setSensor(e.target.value)}>
              {(network?.sensors || []).map((s) => <option key={s.id} value={s.id}>{s.id} — {mph(s.speed)}</option>)}
            </select>
          </label>
          <label>Vitesse imposée sur les 15 dernières minutes : <strong>{speed} mph</strong>
            <input type="range" min="3" max="65" value={speed} onChange={(e) => setSpeed(Number(e.target.value))} />
          </label>
          <button type="submit" className="primary" disabled={state.loading}>{state.loading ? 'Calcul…' : 'Lancer la simulation'}</button>
          <p className="hint">On modifie la mesure à {clock(time)}, puis on relance le GNN et les règles. Le résultat montre comment le modèle réagit ; ce n'est pas une simulation physique du trafic.</p>
        </form>
      </Panel>
      <Panel title="Effet estimé sur le réseau">
        {state.error && <p className="notice error" role="alert">{state.error}</p>}
        {!d && !state.error && <p className="notice">Choisissez un capteur et une vitesse, puis lancez la simulation.</p>}
        {d && (
          <div className="padded">
            <p className="verdict">
              Capteur {d.sensor_id} : {mph(d.observed_speed)} → {mph(d.injected_speed)} à {clock(d.time)}. À +{d.horizon} min, sa vitesse prédite passe
              de <strong>{mph(d.epicenter.before)}</strong> à <strong>{mph(d.epicenter.after)}</strong>.
            </p>
            <p>{d.new_hypotheses.length
              ? <>Les règles ajoutent une hypothèse de remontée de file pour : <strong>{d.new_hypotheses.join(', ')}</strong>.</>
              : "Les règles n'ajoutent aucune hypothèse de remontée de file."}</p>
            {d.impacted.length ? (
              <table>
                <thead><tr><th>Capteur</th><th>Avant</th><th>Après</th><th>Écart</th><th>Règle R3</th></tr></thead>
                <tbody>{d.impacted.map((r) => (
                  <tr key={r.sensor_id}><td>{r.sensor_id}</td><td>{mph(r.before)}</td><td>{mph(r.after)}</td><td>{r.delta > 0 ? '+' : ''}{num(r.delta)}</td><td>{r.rule_hypothesis ? 'remontée de file' : '—'}</td></tr>
                ))}</tbody>
              </table>
            ) : <p className="notice">Aucun autre capteur ne change de plus de 0,1 mph.</p>}
          </div>
        )}
      </Panel>
    </div>
  );
}
