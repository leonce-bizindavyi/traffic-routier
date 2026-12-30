import { useEffect, useRef } from 'react';
import cytoscape from 'cytoscape';
import { Share2 } from 'lucide-react';
import { useApi } from '../lib/api';
import { useStore } from '../lib/store';
import { COLORS, state } from '../lib/format';
import { Panel } from './ui';

const TEXT = { upstream: 'en amont', downstream: 'en aval' };

export function TopologyPanel() {
  const { sensor, setSensor, network, threshold } = useStore();
  const near = useApi(`/sensors/${sensor}/neighbors/`);
  const box = useRef(null);
  const cy = useRef(null);

  useEffect(() => {
    if (!near.data || !box.current) return undefined;
    const shown = near.data.slice(0, 14);
    const graph = cytoscape({
      container: box.current,
      userZoomingEnabled: false,
      elements: [
        { data: { id: sensor }, classes: 'current' },
        ...shown.map((n) => ({ data: { id: n.id } })),
        ...shown.map((n) => ({
          data: {
            id: `e${n.id}`,
            source: n.direction === 'downstream' ? sensor : n.id,
            target: n.direction === 'downstream' ? n.id : sensor,
            label: `${n.direction === 'nearby' ? '' : `${TEXT[n.direction]}, `}${(n.distance_m / 1000).toFixed(1).replace('.', ',')} km`,
          },
          classes: n.direction,
        })),
      ],
      style: [
        { selector: 'node', style: { label: 'data(id)', 'background-color': COLORS.missing, color: '#f4f6f8', 'font-size': 10, 'font-family': 'Overpass Variable', 'text-valign': 'bottom', 'text-margin-y': 4, width: 20, height: 20 } },
        { selector: '.current', style: { width: 30, height: 30, 'border-width': 3, 'border-color': '#ffffff' } },
        { selector: 'edge', style: { width: 1.5, 'line-color': '#4b535f', 'curve-style': 'bezier', label: 'data(label)', 'font-size': 9, 'font-family': 'Overpass Variable', color: COLORS.muted, 'text-rotation': 'autorotate', 'text-background-color': '#13161b', 'text-background-opacity': 1 } },
        { selector: '.nearby', style: { 'line-style': 'dashed' } },
        { selector: '.upstream, .downstream', style: { 'line-color': COLORS.ink, 'target-arrow-color': COLORS.ink, 'target-arrow-shape': 'triangle' } },
      ],
      layout: { name: 'concentric', concentric: (n) => (n.id() === sensor ? 2 : 1), levelWidth: () => 1, padding: 24 },
    });
    graph.on('tap', 'node', (e) => setSensor(e.target.id()));
    cy.current = graph;
    const observer = new ResizeObserver(() => { graph.resize(); graph.fit(undefined, 24); });
    observer.observe(box.current);
    return () => { observer.disconnect(); graph.destroy(); cy.current = null; };
  }, [near.data, sensor, setSensor]);

  useEffect(() => {
    if (!cy.current || !network) return;
    network.sensors.forEach((s) => cy.current.$id(s.id).style('background-color', state(s.speed, threshold).color));
  }, [network, near.data, threshold]);

  return (
    <Panel title="Voisinage dans le graphe" icon={Share2} >
      {near.error && <p className="notice error">{near.error}</p>}
      {near.data?.length === 0 && <p className="notice">Ce capteur n'a aucun voisin routier.</p>}
      <div ref={box} className="topology" />
      <p className="hint topology-key">Flèche : sens du trafic. Pointillé : simple proximité.</p>
    </Panel>
  );
}
