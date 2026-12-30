import { useState } from 'react';
import { Line } from 'react-chartjs-2';
import { LineChart } from 'lucide-react';
import { line, lineOptions } from '../lib/chart';
import { useApi } from '../lib/api';
import { useStore } from '../lib/store';
import { COLORS } from '../lib/format';
import { Loaded, Panel } from './ui';

export function SeriesPanel() {
  const { sensor, time, threshold } = useStore();
  const [dcrnn, setDcrnn] = useState(false);
  const series = useApi(`/sensors/${sensor}/series/`, { t: time });
  return (
    <Panel title={`Capteur ${sensor}`} icon={LineChart} tools={
      <label className="check"><input type="checkbox" checked={dcrnn} onChange={(e) => setDcrnn(e.target.checked)} />Comparer à DCRNN</label>
    }>
      <Loaded state={series}>
        {({ observed, forecast }) => {
          const pad = observed.length - 1;
          const last = observed[pad].speed;
          const future = (key) => [...Array(pad).fill(null), last, ...forecast.map((f) => f[key])];
          const labels = [...observed, ...forecast].map((p) => p.clock);
          const data = {
            labels,
            datasets: [
              line('Mesuré', COLORS.observed, observed.map((o) => o.speed)),
              line('Prédit (notre GNN)', COLORS.predicted, future('predicted')),
              line('Réel ensuite', COLORS.actual, future('actual'), { borderDash: [2, 3] }),
              ...(dcrnn ? [line('Prédit (DCRNN)', COLORS.dcrnn, future('dcrnn'), { borderDash: [7, 4] })] : []),
              line(`Seuil ${threshold} mph`, COLORS.muted, labels.map(() => threshold), { borderWidth: 1, borderDash: [4, 4], pointHoverRadius: 0 }),
            ],
          };
          return <div className="chart"><Line data={data} options={lineOptions('', 'Vitesse (mph)', { y: { min: 0, max: 80 } })}
            aria-label={`Vitesses du capteur ${sensor}, une heure mesurée puis une heure prédite`} role="img" /></div>;
        }}
      </Loaded>
    </Panel>
  );
}
