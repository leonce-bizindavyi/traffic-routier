import { useEffect, useState } from 'react';

const BASE = import.meta.env.VITE_API_BASE_URL || '/api/v1';

function firstMessage(value) {
  if (typeof value === 'string') return value;
  if (value && typeof value === 'object') return firstMessage(Object.values(value)[0]);
  return null;
}

export async function request(path, { params, body, signal, text } = {}) {
  const query = new URLSearchParams(Object.entries(params || {}).filter(([, v]) => v != null));
  let res;
  try {
    res = await fetch(`${BASE}${path}${query.size ? `?${query}` : ''}`, {
      signal,
      ...(body && { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }),
    });
  } catch (err) {
    if (err.name === 'AbortError') throw err;
    throw new Error("L'API ne répond pas. Vérifiez que le backend est lancé.");
  }
  if (!res.ok) {
    const data = await res.json().catch(() => null);
    throw new Error(firstMessage(data?.details) || `L'API a répondu avec une erreur ${res.status}.`);
  }
  return text ? res.text() : res.json();
}

/** Charge `path` à chaque changement de paramètres. Garde les anciennes données pendant le rechargement. */
export function useApi(path, params, { delay = 0, paused = false, text = false } = {}) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const key = JSON.stringify([path, params]);
  useEffect(() => {
    if (!path || paused) return undefined;
    const ctrl = new AbortController();
    const timer = setTimeout(() => {
      setState((s) => ({ ...s, loading: true }));
      request(path, { params, signal: ctrl.signal, text })
        .then((data) => setState({ data, error: null, loading: false }))
        .catch((err) => {
          if (err.name !== 'AbortError') setState({ data: null, error: err.message, loading: false });
        });
    }, delay);
    return () => {
      clearTimeout(timer);
      ctrl.abort();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, paused, delay, text]);
  return state;
}
