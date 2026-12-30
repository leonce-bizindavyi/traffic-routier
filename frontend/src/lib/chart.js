import { CategoryScale, Chart, Filler, Legend, LinearScale, LineElement, PointElement, Tooltip } from 'chart.js';
import { COLORS } from './format';

Chart.register(CategoryScale, LinearScale, LineElement, PointElement, Tooltip, Legend, Filler);
Chart.defaults.color = COLORS.muted;
Chart.defaults.font.family = getComputedStyle(document.documentElement).getPropertyValue('--font-sans') || 'sans-serif';

export const line = (label, color, data, extra = {}) => ({
  label, data, borderColor: color, backgroundColor: color, borderWidth: 2, pointRadius: 0, pointHoverRadius: 5, tension: 0.2, ...extra,
});

export const lineOptions = (xTitle, yTitle, more = {}) => ({
  responsive: true,
  maintainAspectRatio: false,
  animation: false,
  interaction: { mode: 'index', intersect: false },
  plugins: {
    legend: { position: 'top', align: 'start', labels: { boxWidth: 16, boxHeight: 2, padding: 14, color: COLORS.ink } },
    tooltip: { backgroundColor: '#262b33', titleColor: '#f4f6f8', bodyColor: COLORS.ink, padding: 10, cornerRadius: 6, boxWidth: 10, boxHeight: 2, callbacks: { label: (c) => `${c.dataset.label} : ${c.parsed.y?.toLocaleString('fr-FR')} mph` } },
    ...more.plugins,
  },
  scales: {
    x: { title: { display: Boolean(xTitle), text: xTitle }, grid: { display: false }, ticks: { maxTicksLimit: 9, maxRotation: 0 } },
    y: { title: { display: true, text: yTitle }, grid: { color: COLORS.grid }, ...more.y },
  },
});
