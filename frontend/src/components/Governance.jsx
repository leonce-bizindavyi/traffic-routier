import { useState } from 'react';
import { CircleCheck, FileCode2, ShieldCheck, TriangleAlert } from 'lucide-react';
import { useApi } from '../lib/api';
import { useStore } from '../lib/store';
import { num } from '../lib/format';
import { Loaded, Panel } from './ui';

const CLASSES = {
  LoopDetector: 'Capteurs', Link: 'Liens routiers', SpeedObservation: 'Observations', Prediction: 'Prédictions',
  CongestionEvent: 'Congestions observées', PredictedCongestion: 'Congestions prédites',
  PropagationHypothesis: 'Hypothèses de remontée', CorroboratedAlert: 'Alertes corroborées',
};

export default function Governance() {
  const { time, sensor, playing } = useStore();
  const [inject, setInject] = useState(false);
  const audit = useApi('/governance/', { t: time, inject }, { delay: 400, paused: playing });
  const rdf = useApi(`/sensors/${sensor}/rdf/`, { t: time }, { delay: 400, paused: playing, text: true });
  return (
    <div className="split">
      <Panel title="Validation SHACL du graphe" icon={ShieldCheck} tools={
        <label className="check"><input type="checkbox" checked={inject} onChange={(e) => setInject(e.target.checked)} />Injecter 3 entités invalides</label>
      }>
        <Loaded state={audit}>
          {({ shacl, dataset }) => (
            <div className="padded">
              <p className={`status ${shacl.conforms ? 'ok' : 'bad'}`}>
                {shacl.conforms ? <CircleCheck size={18} /> : <TriangleAlert size={18} />}
                {shacl.conforms ? `Conforme : ${shacl.triples.toLocaleString('fr-FR')} triplets contrôlés` : `${shacl.violations.length} violations détectées`}
              </p>
              {shacl.violations.length > 0 && (
                <table><thead><tr><th>Élément</th><th>Problème</th></tr></thead>
                  <tbody>{shacl.violations.map((v, i) => <tr key={i}><td>{v.focus_node.split('/id/').pop()}</td><td>{v.message}</td></tr>)}</tbody></table>
              )}
              <h3>Éléments contrôlés</h3>
              <dl>{Object.entries(shacl.checked).map(([k, n]) => <div key={k}><dt>{CLASSES[k] || k}</dt><dd>{n.toLocaleString('fr-FR')}</dd></div>)}</dl>
              <h3>Jeu de données</h3>
              <dl>
                <div><dt>Source</dt><dd><a href={dataset.source} target="_blank" rel="noreferrer">{dataset.name}, dépôt DCRNN</a></dd></div>
                <div><dt>Période</dt><dd>{dataset.start.slice(0, 10)} au {dataset.end.slice(0, 10)}</dd></div>
                <div><dt>Mesures</dt><dd>{dataset.steps.toLocaleString('fr-FR')} pas de 5 min × {dataset.sensors} capteurs</dd></div>
                <div><dt>Valeurs manquantes</dt><dd>{num(dataset.missing_percent)} % ({num(dataset.missing_percent_test)} % dans le test)</dd></div>
                <div><dt>Licence</dt><dd>{dataset.license}</dd></div>
                <div><dt>Limites</dt><dd>{dataset.limits}</dd></div>
                <div><dt>Empreinte SHA-256</dt><dd className="hash">{dataset.sha256}</dd></div>
              </dl>
            </div>
          )}
        </Loaded>
      </Panel>
      <Panel title={`RDF du capteur ${sensor}`} icon={FileCode2} tools={
        <a className="button" href={`/api/v1/sensors/${sensor}/rdf/?format=json-ld&t=${time}`} target="_blank" rel="noreferrer">JSON-LD</a>
      }>
        <Loaded state={rdf}>{(ttl) => <pre className="code">{ttl}</pre>}</Loaded>
      </Panel>
    </div>
  );
}
