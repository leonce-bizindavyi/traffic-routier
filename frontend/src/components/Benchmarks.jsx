import { useState } from 'react';
import { Line } from 'react-chartjs-2';
import { BarChart3, Scale, TrendingDown } from 'lucide-react';
import { line, lineOptions } from '../lib/chart';
import { useApi } from '../lib/api';
import { COLORS, num, pct } from '../lib/format';
import { Loaded, Panel, Segmented } from './ui';

const MODELS = {
  persistence: ['Persistance', 'répète la dernière mesure'],
  historical: ['Moyenne historique', 'même jour de semaine, même heure'],
  v0: ['Première version (GCN-GRU)', '5 époques, graphe erroné'],
  stgnn_nograph: ['Modèle sans graphe', 'ablation : aucun échange entre capteurs'],
  stgnn: ['Modèle avec graphe', 'diffusion sur le graphe routier'],
  dcrnn: ['DCRNN (référence)', 'prédictions fournies avec DCRNN_PyTorch'],
};
const DETECTORS = {
  rules: ['Règles seules', 'R2 ou R3'],
  gnn: ['GNN seul', 'vitesse prédite sous le seuil'],
  gnn_tuned: ['GNN, seuil réglé', 'décalage choisi en validation'],
  hybrid: ['Hybride', 'le seuil dépend des règles'],
  corroborated: ['Alerte corroborée', 'R5 étendue : règle et GNN d’accord'],
  dcrnn: ['DCRNN (référence)', 'vitesse prédite sous le seuil'],
};
const HORIZONS = ['15', '30', '60'];

function Name({ entry, mine }) {
  return <td className="name"><strong>{entry[0]}{mine && <span className="tag">notre modèle</span>}</strong><small>{entry[1]}</small></td>;
}

/** Écart en % de notre modèle par rapport à un autre, sur la MAE à 30 min. */
function Headline({ data }) {
  const ours = data.stgnn['30'].mae;
  const versus = (k) => (data[k] ? (ours / data[k]['30'].mae - 1) * 100 : null);
  const items = [
    ['v0', 'par rapport à la première version'],
    ['dcrnn', 'par rapport aux prédictions DCRNN'],
    ['stgnn_nograph', 'grâce au graphe routier (ablation)'],
  ].map(([k, text]) => [text, versus(k)]).filter(([, v]) => v != null);
  return (
    <div className="kpis headline">
      <div className="kpi lead">
        <span className="kpi-label">Erreur moyenne de notre modèle à 30 min</span>
        <strong>{num(ours, 2)}<small> mph</small></strong>
      </div>
      {items.map(([text, v]) => (
        <div className="kpi" key={text}>
          <strong>{v > 0 ? '+' : '−'}{num(Math.abs(v), 1)}<small> %</small></strong>
          <span className="kpi-detail">d'erreur {text}</span>
        </div>
      ))}
    </div>
  );
}

function Forecasting({ data }) {
  const [metric, setMetric] = useState('mae');
  const digits = metric === 'mape' ? 1 : 2;
  const top = Math.max(...Object.keys(MODELS).filter((k) => data[k]).flatMap((k) => HORIZONS.map((h) => data[k][h][metric])));
  return (
    <Panel title="Erreur de prévision sur le jeu de test" icon={BarChart3} tools={
      <Segmented label="Métrique" value={metric} onChange={setMetric} options={[['mae', 'MAE (mph)'], ['rmse', 'RMSE (mph)'], ['mape', 'MAPE (%)']]} />
    }>
      <table>
        <thead><tr><th>Modèle</th>{HORIZONS.map((h) => <th key={h}>+{h} min</th>)}</tr></thead>
        <tbody>
          {Object.keys(MODELS).filter((k) => data[k]).map((k) => (
            <tr key={k} className={k === 'stgnn' ? 'mine' : ''}>
              <Name entry={MODELS[k]} mine={k === 'stgnn'} />
              {HORIZONS.map((h) => <td key={h} className="bar-cell">{num(data[k][h][metric], digits)}<i aria-hidden="true"><b style={{ width: `${(data[k][h][metric] / top) * 100}%` }} /></i></td>)}
            </tr>
          ))}
        </tbody>
      </table>
      <p className="hint padded">Les valeurs manquantes sont exclues du calcul.</p>
    </Panel>
  );
}

function Detection({ data }) {
  const [threshold, setThreshold] = useState(40);
  const [horizon, setHorizon] = useState(30);
  const [scope, setScope] = useState('all');
  const rows = data[`${threshold}-${horizon}`][scope];
  return (
    <Panel title="Détection de congestion : règles, GNN et combinaison" icon={Scale} tools={
      <>
        <Segmented label="Seuil" value={threshold} onChange={setThreshold} options={[[30, '30 mph'], [40, '40 mph'], [50, '50 mph']]} />
        <Segmented label="Horizon" value={horizon} onChange={setHorizon} options={[[15, '+15'], [30, '+30'], [60, '+60']]} />
        <Segmented label="Cas évalués" value={scope} onChange={setScope} options={[['all', 'Tous les cas'], ['onset', 'Nouvelles congestions']]} />
      </>
    }>
      <table>
        <thead><tr><th>Détecteur</th><th>Précision</th><th>Rappel</th><th>F1</th></tr></thead>
        <tbody>
          {Object.keys(DETECTORS).filter((k) => rows[k]).map((k) => (
            <tr key={k} className={k === 'hybrid' ? 'mine' : ''}>
              <Name entry={DETECTORS[k]} /><td>{pct(rows[k].precision)}</td><td>{pct(rows[k].recall)}</td><td><strong>{num(rows[k].f1, 3)}</strong></td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="hint padded">« Nouvelles congestions » ne garde que les capteurs encore fluides au moment de prédire : c'est le cas difficile et le plus utile.</p>
    </Panel>
  );
}

function Training({ training }) {
  const [a, b] = [training.stgnn.history, training.stgnn_nograph?.history || []];
  const longest = a.length >= b.length ? a : b;
  return (
    <Panel title="Apprentissage : erreur de validation" icon={TrendingDown}>
      <div className="chart tall">
        <Line options={lineOptions('Époque', 'MAE de validation (mph)')} role="img" aria-label="Erreur de validation par époque"
          data={{ labels: longest.map((e) => e.epoch), datasets: [
            line('Avec graphe', COLORS.predicted, a.map((e) => e.val_mae), { pointRadius: 4 }),
            ...(b.length ? [line('Sans graphe', COLORS.observed, b.map((e) => e.val_mae), { borderDash: [7, 4], pointRadius: 4 })] : []),
          ] }} />
      </div>
      <p className="hint padded">
        {training.stgnn.parameters.toLocaleString('fr-FR')} paramètres. Meilleure époque retenue : {training.stgnn.best_epoch}. Graine aléatoire : {training.stgnn.seed}.
      </p>
    </Panel>
  );
}

export default function Benchmarks() {
  const res = useApi('/benchmarks/');
  return (
    <Loaded state={res}>
      {(m) => (
        <div className="bench">
          <p className="verdict">
            Mesuré le {new Date(m.generated).toLocaleDateString('fr-FR')} sur {m.dataset.samples.test.toLocaleString('fr-FR')} séquences de test. Pour la MAE, plus petit = meilleur.
          </p>
          <Headline data={m.forecasting} />
          <div className="bench-grid">
            <Forecasting data={m.forecasting} />
            <Training training={m.training} />
          </div>
          <Detection data={m.detection} />
        </div>
      )}
    </Loaded>
  );
}
