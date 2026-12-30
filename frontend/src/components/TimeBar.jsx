import { useMemo } from 'react';
import { Pause, Play, SkipBack, SkipForward } from 'lucide-react';
import { useApi } from '../lib/api';
import { DAY_STEPS, useStore } from '../lib/store';
import { clock, dayLabel } from '../lib/format';
import { Segmented } from './ui';

/** Nombre de capteurs congestionnés au fil de la journée, dessiné derrière le curseur. */
function DayProfile({ counts, scale }) {
  const path = useMemo(() => {
    const points = counts.map((c, i) => `L${i} ${100 - (c / scale) * 100}`).join('');
    return `M0 100${points}L${counts.length - 1} 100Z`;
  }, [counts, scale]);
  return (
    <svg viewBox={`0 0 ${DAY_STEPS - 1} 100`} preserveAspectRatio="none" aria-hidden="true"><path d={path} /></svg>
  );
}

export function TimeBar() {
  const { time, step, max, setStep, playing, setPlaying, horizon, setHorizon } = useStore();
  const timeline = useApi('/timeline/').data?.congested;
  const day = Math.floor(step / DAY_STEPS);
  const first = day * DAY_STEPS;
  const move = (n) => setStep(Math.max(0, Math.min(max, n)));
  const scale = useMemo(() => Math.max(1, ...(timeline || [])), [timeline]);
  const counts = useMemo(() => timeline?.slice(first, first + DAY_STEPS), [timeline, first]);
  return (
    <div className="timebar">
      <div className="time-now">
        <strong>{clock(time)}</strong>
        <span>{dayLabel(time)}</span>
      </div>
      <div className="time-buttons">
        <button type="button" onClick={() => move(step - 1)} aria-label="Reculer de 5 minutes"><SkipBack size={16} /></button>
        <button type="button" className="play" onClick={() => setPlaying(!playing)} aria-label={playing ? 'Mettre en pause' : 'Lancer la relecture'}>
          {playing ? <Pause size={18} /> : <Play size={18} />}
        </button>
        <button type="button" onClick={() => move(step + 1)} aria-label="Avancer de 5 minutes"><SkipForward size={16} /></button>
      </div>
      <div className="day">
        <div className="day-track">
          {counts && <DayProfile counts={counts} scale={scale} />}
          <input
            type="range" min={first} max={first + DAY_STEPS - 1} value={step}
            onChange={(e) => { setPlaying(false); move(Number(e.target.value)); }}
            aria-label="Heure de la journée" aria-valuetext={`${clock(time)}, ${timeline?.[step] ?? 0} capteurs congestionnés`}
          />
        </div>
        <div className="day-hours" aria-hidden="true">
          <span>00:00</span><span>06:00</span><span>12:00</span><span>18:00</span><span>24:00</span>
        </div>
      </div>
      <div className="time-options">
        <Segmented label="Jour" value={day} options={[[0, '13 juin'], [1, '14 juin'], [2, '15 juin']]}
          onChange={(d) => move(d * DAY_STEPS + (step % DAY_STEPS))} />
        <Segmented label="Horizon de prédiction" value={horizon} options={[[15, '+15 min'], [30, '+30 min'], [60, '+60 min']]} onChange={setHorizon} />
      </div>
    </div>
  );
}
