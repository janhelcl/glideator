import { createElement } from 'react';
import { createRoot } from 'react-dom/client';
import TripComparison from '../src/components/TripComparison.jsx';
import { connectChartWidget } from './chartHost.js';

const root = createRoot(document.getElementById('comparison'));
let revision = 0;
connectChartWidget({
  appInfo: { name: 'glideator-trip-comparison', version: '1.0.0' },
  onResult({ structuredContent, isError }) {
    if (isError || !Array.isArray(structuredContent?.sites)) {
      root.render('Trip estimates are unavailable. Try another search.');
      return;
    }
    const { sites, metric } = structuredContent;
    root.render(createElement(TripComparison, { key: ++revision, sites, metric }));
  },
  onTeardown: () => root.unmount(),
});
