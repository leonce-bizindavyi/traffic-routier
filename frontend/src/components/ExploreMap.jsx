import { useEffect, useMemo, useRef, useState } from 'react';
import mapboxgl from 'mapbox-gl';
import 'mapbox-gl/dist/mapbox-gl.css';
import { LocateFixed, Search, X } from 'lucide-react';
import { PROVINCES } from '../lib/burundi';
import { COLORS, mph, state } from '../lib/format';
import { useStore } from '../lib/store';
import { Segmented } from './ui';

const TOKEN = import.meta.env.VITE_MAPBOX_TOKEN;
const REGIONS = {
  la: { label: 'Los Angeles', bounds: [[-118.54, 34.03], [-118.12, 34.25]] },
  bi: { label: 'Burundi', bounds: [[28.95, -4.5], [30.9, -2.3]] },
};
const STYLES = {
  dark: ['Sombre', 'mapbox://styles/mapbox/dark-v11'],
  streets: ['Rues', 'mapbox://styles/mapbox/streets-v12'],
  satellite: ['Satellite', 'mapbox://styles/mapbox/satellite-streets-v12'],
};
const GEO_ERRORS = {
  1: "Accès à la position refusé. Autorisez-le dans les réglages du navigateur.",
  2: 'Position introuvable.',
  3: 'La recherche de la position a pris trop de temps.',
};

/** Laisse la place du panneau de gauche quand il est posé sur la carte. */
const framing = (width) => ({ top: 70, right: 60, bottom: 60, left: width > 800 ? 330 : 60 });

const plain = (text) => text.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();

const toGeoJson = (places, selectedId) => ({
  type: 'FeatureCollection',
  features: places.map((p) => ({
    type: 'Feature',
    geometry: { type: 'Point', coordinates: [p.longitude, p.latitude] },
    properties: { id: p.id, color: p.color, name: p.showName ? p.id : '', active: p.id === selectedId },
  })),
});

function addPlaces(map, data) {
  if (map.getSource('places')) return;
  map.addSource('places', { type: 'geojson', data });
  map.addLayer({
    id: 'places', type: 'circle', source: 'places',
    paint: {
      'circle-color': ['get', 'color'],
      'circle-radius': ['interpolate', ['linear'], ['zoom'], 7, ['case', ['get', 'active'], 10, 6], 14, ['case', ['get', 'active'], 15, 10]],
      'circle-stroke-color': '#ffffff',
      'circle-stroke-width': ['case', ['get', 'active'], 3, 1],
    },
  });
  map.addLayer({
    id: 'place-names', type: 'symbol', source: 'places',
    layout: { 'text-field': ['get', 'name'], 'text-size': 14, 'text-font': ['DIN Pro Bold', 'Arial Unicode MS Bold'], 'text-variable-anchor': ['top', 'right', 'left', 'bottom'], 'text-radial-offset': 0.9 },
    paint: { 'text-color': '#ffffff', 'text-halo-color': '#0b0d10', 'text-halo-width': 2 },
  });
}

export default function ExploreMap() {
  const { network, sensor, setSensor, setTab, horizon, threshold } = useStore();
  const box = useRef(null);
  const mapRef = useRef(null);
  const userMarker = useRef(null);
  const [region, setRegion] = useState('la');
  const [style, setStyle] = useState('dark');
  const [province, setProvince] = useState(null);
  const [query, setQuery] = useState('');
  const [onlyVisible, setOnlyVisible] = useState(false);
  const [view, setView] = useState(null);
  const [locating, setLocating] = useState(false);
  const [message, setMessage] = useState(null);

  const places = useMemo(() => {
    if (region === 'bi') return PROVINCES.map((p) => ({ ...p, color: COLORS.observed, showName: true }));
    return (network?.sensors || []).map((s) => ({ ...s, color: state(s.speed, threshold).color }));
  }, [region, network, threshold]);
  const selectedId = region === 'bi' ? province : sensor;
  const selected = places.find((p) => p.id === selectedId);
  const data = useMemo(() => toGeoJson(places, selectedId), [places, selectedId]);

  const results = useMemo(() => {
    const inView = (p) => !onlyVisible || !view || view.contains([p.longitude, p.latitude]);
    if (!query.trim() && !onlyVisible) return [];
    return places.filter((p) => plain(p.id).includes(plain(query.trim())) && inView(p));
  }, [places, query, onlyVisible, view]);

  const select = (id) => (region === 'bi' ? setProvince(id) : setSensor(id));

  // Les écouteurs de la carte sont posés une seule fois : ils lisent l'état courant ici.
  const latest = useRef({});
  useEffect(() => {
    latest.current = { data, select };
  });

  useEffect(() => {
    if (!TOKEN) return undefined;
    let map;
    try {
      map = new mapboxgl.Map({
        accessToken: TOKEN, container: box.current, style: STYLES.dark[1], language: 'fr',
        bounds: REGIONS.la.bounds, fitBoundsOptions: { padding: framing(box.current.clientWidth) },
      });
    } catch {
      setMessage("La carte ne peut pas s'afficher : WebGL est indisponible dans ce navigateur.");
      return undefined;
    }
    mapRef.current = map;
    map.addControl(new mapboxgl.NavigationControl(), 'bottom-right');
    map.addControl(new mapboxgl.FullscreenControl(), 'bottom-right');
    map.addControl(new mapboxgl.ScaleControl(), 'bottom-left');
    // Un changement de fond efface les couches : on les remet à chaque chargement de style.
    map.on('style.load', () => addPlaces(map, latest.current.data));
    map.on('moveend', () => setView(map.getBounds()));
    map.on('click', 'places', (e) => latest.current.select(e.features[0].properties.id));
    map.on('mouseenter', 'places', () => { map.getCanvas().style.cursor = 'pointer'; });
    map.on('mouseleave', 'places', () => { map.getCanvas().style.cursor = ''; });
    map.on('error', (e) => {
      if (e.error?.status === 401 || e.error?.status === 403) setMessage('Mapbox refuse le jeton. Vérifiez VITE_MAPBOX_TOKEN.');
    });
    return () => {
      userMarker.current = null;
      mapRef.current = null;
      map.remove();
    };
  }, []);

  useEffect(() => {
    mapRef.current?.getSource('places')?.setData(data);
  }, [data]);

  const changeRegion = (id) => {
    setRegion(id);
    setQuery('');
    mapRef.current?.fitBounds(REGIONS[id].bounds, { padding: framing(box.current.clientWidth), duration: 2500 });
  };
  const changeStyle = (id) => {
    setStyle(id);
    mapRef.current?.setStyle(STYLES[id][1]);
  };
  const goTo = (place) => {
    select(place.id);
    setQuery('');
    mapRef.current?.flyTo({ center: [place.longitude, place.latitude], zoom: region === 'bi' ? 10 : 14 });
  };
  const locate = () => {
    if (!navigator.geolocation) {
      setMessage('Ce navigateur ne permet pas la géolocalisation.');
      return;
    }
    setLocating(true);
    setMessage(null);
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        setLocating(false);
        const map = mapRef.current;
        if (!map) return;
        const point = [coords.longitude, coords.latitude];
        userMarker.current ??= new mapboxgl.Marker({ color: COLORS.critical });
        userMarker.current.setLngLat(point).addTo(map);
        map.flyTo({ center: point, zoom: 13 });
      },
      (error) => {
        setLocating(false);
        setMessage(GEO_ERRORS[error.code] || 'Position introuvable.');
      },
      { enableHighAccuracy: true, timeout: 15000 }
    );
  };

  if (!TOKEN) {
    return <p className="notice error" role="alert">Ajoutez VITE_MAPBOX_TOKEN dans frontend/.env, puis relancez le serveur.</p>;
  }
  const kind = region === 'bi' ? 'une province' : 'un capteur';
  return (
    <section className="explore" aria-label="Carte à explorer">
      <div ref={box} className="explore-map" />

      <div className="explore-side">
        <Segmented label="Région" value={region} onChange={changeRegion}
          options={Object.entries(REGIONS).map(([id, r]) => [id, r.label])} />
        <form className="explore-search" role="search"
          onSubmit={(e) => { e.preventDefault(); if (results[0]) goTo(results[0]); }}>
          <Search size={16} aria-hidden="true" />
          <input value={query} onChange={(e) => setQuery(e.target.value)} onKeyDown={(e) => e.key === 'Escape' && setQuery('')}
            placeholder={`Chercher ${kind}…`} aria-label={`Chercher ${kind}`} />
          {query && <button type="button" onClick={() => setQuery('')} aria-label="Effacer la recherche"><X size={16} /></button>}
        </form>
        <label className="check">
          <input type="checkbox" checked={onlyVisible} onChange={(e) => setOnlyVisible(e.target.checked)} />
          Limiter à la zone visible
        </label>
        {(query.trim() || onlyVisible) && (
          <div className="explore-results">
            <p className="hint" role="status">{results.length ? `${results.length} résultat${results.length > 1 ? 's' : ''}` : 'Aucun résultat'}</p>
            <ul>
              {results.slice(0, 30).map((p) => (
                <li key={p.id}>
                  <button type="button" onClick={() => goTo(p)}>
                    <span><i style={{ background: p.color }} />{p.id}</span>
                    {region === 'la' && <span>{mph(p.speed)}</span>}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
        {selected && (
          <div className="explore-card">
            <h2>{region === 'bi' ? selected.id : `Capteur ${selected.id}`}</h2>
            <dl>
              {region === 'la' && (
                <>
                  <div><dt>État</dt><dd>{state(selected.speed, threshold).label}</dd></div>
                  <div><dt>Mesuré</dt><dd>{mph(selected.speed)}</dd></div>
                  <div><dt>Prédit à +{horizon} min</dt><dd>{mph(selected.predicted)}</dd></div>
                </>
              )}
              <div><dt>Latitude</dt><dd>{selected.latitude.toFixed(5)}</dd></div>
              <div><dt>Longitude</dt><dd>{selected.longitude.toFixed(5)}</dd></div>
            </dl>
            {region === 'la' && <button type="button" className="button" onClick={() => setTab('live')}>Voir la prédiction expliquée</button>}
          </div>
        )}
        {region === 'la' && (
          <ul className="legend">
            <li><i style={{ background: COLORS.critical }} />Congestionné</li>
            <li><i style={{ background: COLORS.warning }} />Ralenti</li>
            <li><i style={{ background: COLORS.observed }} />Fluide</li>
            <li><i style={{ background: COLORS.missing }} />Pas de mesure</li>
          </ul>
        )}
        {region === 'bi' && (
          <p className="hint">18 provinces d'avant la réforme de 2025. Aucune mesure de trafic n'est disponible ici : le modèle est entraîné sur Los Angeles.</p>
        )}
      </div>

      <div className="explore-tools">
        <Segmented label="Fond de carte" value={style} onChange={changeStyle}
          options={Object.entries(STYLES).map(([id, [label]]) => [id, label])} />
        <button type="button" className="primary" onClick={locate} disabled={locating}>
          <LocateFixed size={16} aria-hidden="true" />{locating ? 'Recherche…' : 'Ma position'}
        </button>
      </div>
      {message && (
        <p className="explore-message" role="alert">{message}
          <button type="button" onClick={() => setMessage(null)} aria-label="Fermer le message"><X size={16} /></button>
        </p>
      )}
    </section>
  );
}
