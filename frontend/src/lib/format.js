export const COLORS = {
  observed: '#3987e5',
  predicted: '#d95926',
  actual: '#199e70',
  dcrnn: '#c98500',
  missing: '#69717d',
  critical: '#dc3c3d',
  warning: '#fbb315',
  grid: '#262b33',
  ink: '#c5cbd3',
  muted: '#939ba6',
};

const nf = (d) => new Intl.NumberFormat('fr-FR', { minimumFractionDigits: d, maximumFractionDigits: d });
export const num = (v, d = 1) => (v == null ? '—' : nf(d).format(v));
export const mph = (v, d = 1) => (v == null ? 'manquant' : `${num(v, d)} mph`);
export const pct = (v) => (v == null ? '—' : `${num(v * 100, 1)} %`);

/** Les instants METR-LA sont en heure locale : on les traite comme UTC pour éviter tout décalage. */
export const toDate = (iso) => new Date(`${iso.slice(0, 16)}:00Z`);
export const toIso = (date) => date.toISOString().slice(0, 16);
export const clock = (iso) => iso?.slice(11, 16);
export const dayLabel = (iso) =>
  toDate(iso).toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' });

export function state(speed, threshold = 40) {
  if (speed == null) return { key: 'missing', label: 'Pas de mesure', color: COLORS.missing };
  if (speed < threshold) return { key: 'critical', label: 'Congestionné', color: COLORS.critical };
  if (speed < threshold + 10) return { key: 'warning', label: 'Ralenti', color: COLORS.warning };
  return { key: 'free', label: 'Fluide', color: COLORS.observed };
}
