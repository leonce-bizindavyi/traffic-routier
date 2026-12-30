import { useMemo, useState } from 'react';
import { CircleMarker, MapContainer, Polyline, TileLayer, Tooltip } from 'react-leaflet';
import { Map as MapIcon } from 'lucide-react';
import { useApi } from '../lib/api';
import { useStore } from '../lib/store';
import { COLORS, mph, state } from '../lib/format';
import { Panel, Segmented } from './ui';

export function MapPanel() {
  const { network, sensor, setSensor, horizon, threshold } = useStore();
  const [mode, setMode] = useState('speed');
  const near = useApi(`/sensors/${sensor}/neighbors/`);
  const byId = useMemo(() => new Map((network?.sensors || []).map((s) => [s.id, s])), [network]);
  const selected = byId.get(sensor);

  return (
    <Panel title="Carte du réseau" icon={MapIcon} className="map-panel" tools={
      <>
        <input className="search" list="sensor-ids" placeholder="Capteur…" aria-label="Rechercher un capteur"
          onChange={(e) => byId.has(e.target.value) && setSensor(e.target.value)} />
        <datalist id="sensor-ids">{[...byId.keys()].map((id) => <option key={id} value={id} />)}</datalist>
        <Segmented label="Valeur affichée" value={mode} onChange={setMode}
          options={[['speed', 'Mesuré'], ['predicted', `Prédit +${horizon}`], ['actual', `Réel +${horizon}`]]} />
      </>
    }>
      <MapContainer center={[34.13, -118.33]} zoom={11} className="map" preferCanvas>
        <TileLayer url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
          attribution="&copy; <a href='https://www.openstreetmap.org/copyright'>OpenStreetMap</a>" />
        {selected && (near.data || []).map((n) => {
          const other = byId.get(n.id);
          return other && (
            <Polyline key={n.id} positions={[[selected.latitude, selected.longitude], [other.latitude, other.longitude]]}
              pathOptions={{ color: COLORS.ink, weight: 1 + 2 * n.weight, opacity: 0.6, dashArray: n.direction === 'nearby' ? '4 5' : null }} />
          );
        })}
        {[...byId.values()].map((s) => {
          const st = state(s[mode], threshold);
          const active = s.id === sensor;
          return (
            <CircleMarker key={s.id} center={[s.latitude, s.longitude]}
              radius={active ? 10 : st.key === 'critical' ? 7 : 5}
              pathOptions={{ color: active ? '#ffffff' : '#13161b', weight: active ? 3 : 1, fillColor: st.color, fillOpacity: st.key === 'missing' ? 0.35 : 0.95 }}
              eventHandlers={{ click: () => setSensor(s.id) }}>
              <Tooltip direction="top">
                <strong>Capteur {s.id}</strong> — {st.label}<br />
                Mesuré : {mph(s.speed)}<br />Prédit à +{horizon} min : {mph(s.predicted)}<br />Réel à +{horizon} min : {mph(s.actual)}
              </Tooltip>
            </CircleMarker>
          );
        })}
      </MapContainer>
    </Panel>
  );
}
