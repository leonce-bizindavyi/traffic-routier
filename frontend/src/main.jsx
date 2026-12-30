import React from 'react';
import ReactDOM from 'react-dom/client';
import '@fontsource-variable/overpass';
import '@fontsource-variable/overpass-mono';
import 'leaflet/dist/leaflet.css';
import App from './App';
import './index.css';

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
