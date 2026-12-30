import { lazy, Suspense } from 'react';
import { StoreProvider, useStore } from './lib/store';
import { PageTitle, Sidebar } from './components/Header';
import { TimeBar } from './components/TimeBar';
import { LiveView } from './components/LiveView';

const ExploreMap = lazy(() => import('./components/ExploreMap'));
const Simulator = lazy(() => import('./components/Simulator'));
const Benchmarks = lazy(() => import('./components/Benchmarks'));
const Sparql = lazy(() => import('./components/Sparql'));
const Governance = lazy(() => import('./components/Governance'));

const VIEWS = { live: LiveView, explore: ExploreMap, simulator: Simulator, benchmarks: Benchmarks, sparql: Sparql, governance: Governance };

function Shell() {
  const { info, tab, error } = useStore();
  const View = VIEWS[tab] || LiveView;
  return (
    <div className="shell">
      <Sidebar />
      <div className="page">
      <PageTitle />
      {error && <p className="notice error" role="alert">{error}</p>}
      {!info && !error && <p className="notice">Chargement du réseau METR-LA…</p>}
      {info && (
        <>
          {tab !== 'benchmarks' && <TimeBar />}
          <main className="workspace" key={tab}>
            <Suspense fallback={<p className="notice">Chargement…</p>}>
              <View />
            </Suspense>
          </main>
        </>
      )}
      </div>
    </div>
  );
}

export default function App() {
  return (
    <StoreProvider>
      <Shell />
    </StoreProvider>
  );
}
