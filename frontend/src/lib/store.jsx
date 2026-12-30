import { createContext, useContext, useEffect, useMemo, useState } from 'react';
import { useApi } from './api';
import { toDate, toIso } from './format';

const Ctx = createContext(null);
export const useStore = () => useContext(Ctx);
export const DAY_STEPS = 288;

export function StoreProvider({ children }) {
  const replay = useApi('/replay/');
  const [step, setStep] = useState(null);
  const [horizon, setHorizon] = useState(30);
  const [sensor, setSensor] = useState('764766');
  const [playing, setPlaying] = useState(false);
  const [tab, showTab] = useState(() => window.location.hash.slice(1) || 'live');
  const setTab = (id) => {
    window.history.replaceState(null, '', `#${id}`);
    showTab(id);
  };

  const info = replay.data;
  const start = info && toDate(info.start);
  const max = info ? Math.round((toDate(info.end) - start) / 300000) : 0;
  const current = step ?? (info ? Math.round((toDate(info.default) - start) / 300000) : 0);
  const time = info ? toIso(new Date(start.getTime() + current * 300000)) : null;

  const network = useApi(time && '/network/', { t: time, horizon });

  useEffect(() => {
    if (!playing || network.loading) return undefined;
    if (current >= max) {
      setPlaying(false);
      return undefined;
    }
    const timer = setTimeout(() => setStep(current + 1), 500);
    return () => clearTimeout(timer);
  }, [playing, network.loading, current, max]);

  const value = useMemo(
    () => ({
      info, time, step: current, max, setStep, horizon, setHorizon, sensor, setSensor, playing, setPlaying, tab, setTab,
      network: network.data, error: replay.error || network.error, threshold: info?.threshold ?? 40,
    }),
    [info, time, current, max, horizon, sensor, playing, tab, network.data, network.error, replay.error]
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
