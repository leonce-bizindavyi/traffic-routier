import { useStore } from '../lib/store';
import { num, state } from '../lib/format';
import { MapPanel } from './MapPanel';
import { SeriesPanel } from './SeriesPanel';
import { ExplainPanel } from './ExplainPanel';
import { TopologyPanel } from './TopologyPanel';

const ORDER = ['critical', 'warning', 'free', 'missing'];

function Kpi({ label, value, unit, detail }) {
  return (
    <div className="kpi">
      <span className="kpi-label">{label}</span>
      <strong>{value}{unit && <small> {unit}</small>}</strong>
      <span className="kpi-detail">{detail}</span>
    </div>
  );
}

/** Répartition des 207 capteurs par état ; elle sert aussi de légende à la carte. */
function StateBar({ sensors, threshold }) {
  const groups = {};
  sensors.forEach((s) => {
    const st = state(s.speed, threshold);
    groups[st.key] = { ...st, count: (groups[st.key]?.count || 0) + 1 };
  });
  const shown = ORDER.filter((k) => groups[k]).map((k) => groups[k]);
  return (
    <div className="kpi state-bar">
      <span className="kpi-label">État des {sensors.length} capteurs</span>
      <div className="stack" aria-hidden="true">
        {shown.map((g) => <i key={g.key} style={{ flexGrow: g.count, background: g.color }} />)}
      </div>
      <ul className="legend">
        {shown.map((g) => <li key={g.key}><i style={{ background: g.color }} />{g.label} <b>{g.count}</b></li>)}
      </ul>
    </div>
  );
}

export function LiveView() {
  const { network, horizon, threshold } = useStore();
  const s = network?.summary;
  const trend = s ? s.predicted_congested - s.congested : 0;
  return (
    <div className="live">
      <div className="kpis">
        <StateBar sensors={network?.sensors || []} threshold={threshold} />
        <Kpi label="Vitesse moyenne" value={num(s?.mean_speed)} unit="mph" detail="mesurée maintenant" />
        <Kpi label={`Congestions dans ${horizon} min`} value={s?.predicted_congested ?? '—'}
          detail={trend === 0 ? 'stable selon le GNN' : `${trend > 0 ? '+' : '−'}${Math.abs(trend)} par rapport à maintenant`} />
        <Kpi label="Erreur du modèle" value={num(s?.mae, 2)} unit="mph" detail="écart moyen, à cet instant" />
      </div>
      <div className="grid-live">
        <MapPanel />
        <SeriesPanel />
        <ExplainPanel />
        <TopologyPanel />
      </div>
    </div>
  );
}
