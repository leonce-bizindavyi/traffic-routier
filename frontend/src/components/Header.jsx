import { BarChart3, Compass, Database, Map as MapIcon, ShieldCheck, Zap } from 'lucide-react';
import { useApi } from '../lib/api';
import { num } from '../lib/format';
import { useStore } from '../lib/store';

export const VIEWS = {
  live: { label: 'Supervision', icon: MapIcon, title: 'Supervision du réseau', text: "Trafic mesuré, prédit et expliqué, capteur par capteur." },
  explore: { label: 'Explorer', icon: Compass, title: 'Explorer la carte', text: 'Los Angeles et ses capteurs, ou les provinces du Burundi.' },
  simulator: { label: 'Simulation', icon: Zap, title: 'Simuler un ralentissement', text: 'Imposez une vitesse à un capteur et observez la réaction du modèle.' },
  benchmarks: { label: 'Évaluation', icon: BarChart3, title: 'Évaluation des modèles', text: "Scores calculés sur des données jamais vues à l'entraînement." },
  sparql: { label: 'SPARQL', icon: Database, title: 'Interroger le graphe', text: 'Six questions prêtes, ou votre propre requête.' },
  governance: { label: 'Qualité', icon: ShieldCheck, title: 'Qualité des données', text: 'Contrôle SHACL, provenance et données RDF.' },
};

export function Sidebar() {
  const { tab, setTab } = useStore();
  const model = useApi('/health/').data?.model;
  return (
    <aside className="sidebar">
      <div className="brand">
        <img src="/favicon.svg" alt="" width="34" height="34" />
        <div><strong>METR-LA</strong><span>Trafic de Los Angeles</span></div>
      </div>
      <nav aria-label="Sections">
        {Object.entries(VIEWS).map(([id, { label, icon: Icon }]) => (
          <button key={id} type="button" title={label} aria-current={tab === id ? 'page' : undefined} onClick={() => setTab(id)}>
            <Icon size={18} aria-hidden="true" /><span>{label}</span>
          </button>
        ))}
      </nav>
      {model && (
        <dl className="model-info">
          <div><dt>Modèle</dt><dd>GNN de diffusion</dd></div>
          <div><dt>Paramètres</dt><dd>{model.parameters.toLocaleString('fr-FR')}</dd></div>
          <div><dt>MAE validation</dt><dd>{num(model.val_mae, 2)} mph</dd></div>
        </dl>
      )}
    </aside>
  );
}

export function PageTitle() {
  const { tab } = useStore();
  const view = VIEWS[tab] || VIEWS.live;
  return (
    <div className="page-title">
      <h1>{view.title}</h1>
      <p>{view.text}</p>
    </div>
  );
}
