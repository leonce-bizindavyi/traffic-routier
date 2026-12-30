import { Lightbulb } from 'lucide-react';
import { useApi } from '../lib/api';
import { useStore } from '../lib/store';
import { clock, mph, num } from '../lib/format';
import { Loaded, Panel } from './ui';

function Proof({ node, root }) {
  return (
    <li>
      <div className={`proof ${root ? 'root' : ''}`}>
        <strong>{node.label}</strong>
        <span>
          capteur {node.sensor_id}{node.time && `, ${clock(node.time)}`}{node.speed != null && ` : ${mph(node.speed)}`}
        </span>
        {node.rules.length > 0 && <em>{node.rules.join(' · ')}</em>}
      </div>
      {node.premises.length > 0 && <ul>{node.premises.map((p) => <Proof key={p.uri} node={p} />)}</ul>}
    </li>
  );
}

function Occlusion({ rows, sensor }) {
  if (!rows.length) return <p className="notice">Ce capteur n'a aucun voisin routier.</p>;
  const max = Math.max(0.5, ...rows.map((r) => Math.abs(r.effect_mph)));
  return (
    <ul className="occlusion">
      {rows.map((r) => (
        <li key={r.id} title={`Sans la mesure de ${r.id}, la prédiction pour ${sensor} changerait de ${num(-r.effect_mph, 2)} mph`}>
          <span>{r.id}</span>
          <i className="track"><b style={{ width: `${(Math.abs(r.effect_mph) / max) * 50}%`, [r.effect_mph < 0 ? 'right' : 'left']: '50%' }} className={r.effect_mph < 0 ? 'neg' : 'pos'} /></i>
          <span className="value">{r.effect_mph > 0 ? '+' : ''}{num(r.effect_mph, 2)}</span>
        </li>
      ))}
    </ul>
  );
}

export function ExplainPanel() {
  const { sensor, time, horizon, playing } = useStore();
  const res = useApi(`/sensors/${sensor}/explain/`, { t: time, horizon }, { delay: 300, paused: playing });
  return (
    <Panel title="Pourquoi cette prédiction ?" icon={Lightbulb} tools={playing && <span className="hint">mis à jour à la pause</span>}>
      <Loaded state={res}>
        {(d) => (
          <div className="explain">
            <p className="verdict">
              À {clock(d.target_time)}, le GNN prévoit <strong>{mph(d.predicted_speed)}</strong>. Vitesse réellement mesurée : <strong>{mph(d.actual_speed)}</strong>.
            </p>
            <div className="explain-cols">
              <div>
                <h3>Raisonnement symbolique</h3>
                {d.proofs.length ? <ul className="tree">{d.proofs.map((p) => <Proof key={p.uri} node={p} root />)}</ul>
                  : <p className="notice">Aucune règle ne se déclenche ici : pas de congestion mesurée, prédite ou en approche.</p>}
              </div>
              <div>
                <h3>Influence des voisins sur le GNN (mph)</h3>
                <Occlusion rows={d.occlusion} sensor={sensor} />
                <p className="hint">Négatif : la mesure du voisin fait baisser la vitesse prédite.</p>
              </div>
            </div>
          </div>
        )}
      </Loaded>
    </Panel>
  );
}
