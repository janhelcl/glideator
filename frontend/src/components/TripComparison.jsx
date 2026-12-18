import React, { useEffect, useMemo, useRef, useState } from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { OPENSTREETMAP_ATTRIBUTION, OPENSTREETMAP_TILE_URL } from '../utils/mapTiles';
import './TripComparison.css';

const MAX_SITES = 5;
const percent = (value) => `${Math.round(value * 100)}%`;
const dateLabel = new Intl.DateTimeFormat('en-GB', {
  weekday: 'short', day: 'numeric', month: 'short', timeZone: 'UTC',
});

function ComparisonMap({ sites }) {
  const container = useRef(null);
  useEffect(() => {
    const map = L.map(container.current, { scrollWheelZoom: false });
    map.attributionControl.setPrefix(false);
    L.tileLayer(OPENSTREETMAP_TILE_URL, {
      attribution: OPENSTREETMAP_ATTRIBUTION,
      referrerPolicy: 'strict-origin-when-cross-origin',
      noWrap: true,
      maxZoom: 19,
    }).addTo(map);
    const points = sites.map(({ latitude, longitude }) => [latitude, longitude]);
    sites.forEach((site, index) => {
      const label = document.createElement('span');
      label.textContent = site.site_name;
      L.marker(points[index], {
        title: site.site_name,
        icon: L.divIcon({ className: 'trip-pin', html: String(index + 1), iconSize: [28, 28] }),
      }).bindTooltip(label).addTo(map);
    });
    const fit = () => {
      map.invalidateSize();
      map.fitBounds(points, { padding: [24, 24], maxZoom: 12, animate: false });
    };
    fit();
    const observer = new ResizeObserver(fit);
    observer.observe(container.current);
    return () => {
      observer.disconnect();
      map.remove();
    };
  }, [sites]);
  return <div ref={container} className="trip-map" role="region" aria-label="Selected sites map" />;
}

function ComparisonTable({ sites, metric }) {
  // The trip service emits one entry per requested date, including missing estimates.
  const days = sites[0].daily_probabilities;
  return (
    <>
      <div className="trip-grid" role="region" aria-label="Daily comparison" tabIndex={0}>
        <table>
          <thead>
            <tr>
              <th scope="col">{metric}</th>
              {sites.map((site, i) => (
                <th scope="col" key={site.site_id}><span className="trip-number">{i + 1}</span> {site.site_name}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            <tr className="trip-mean">
              <th scope="row">Average</th>
              {sites.map(site => <td key={site.site_id}>{percent(site.average_flyability)}</td>)}
            </tr>
            <tr>
              <th scope="row">Coverage</th>
              {sites.map(site => (
                <td key={site.site_id}>{site.daily_probabilities.filter(d => d.probability != null).length}/{days.length} days</td>
              ))}
            </tr>
            <tr>
              <th scope="row">Distance</th>
              {sites.map(site => <td key={site.site_id}>{site.distance_km == null ? '—' : `${site.distance_km} km`}</td>)}
            </tr>
            {days.map(({ date }, i) => (
              <tr key={date}>
                <th scope="row"><time dateTime={date}>{dateLabel.format(new Date(date))}</time></th>
                {sites.map(site => {
                  const { probability, source } = site.daily_probabilities[i];
                  return (
                    <td key={site.site_id}>
                      {probability == null ? <small>Unavailable</small> : (
                        <>
                          <strong>{percent(probability)}</strong>
                          <small>{source === 'forecast' ? 'Forecast' : 'Monthly history'}</small>
                        </>
                      )}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p>
        Averages include only days with data. {' '}
        {sites.some(site => site.distance_km == null)
          ? 'Choose an origin to see straight-line distances.'
          : 'Distances are straight-line from the origin.'}
      </p>
      <ComparisonMap sites={sites} />
    </>
  );
}

export default function TripComparison({ sites, metric, active = true }) {
  const [ids, setIds] = useState(null);
  const selected = useMemo(() => (
    ids === null ? sites.slice(0, MAX_SITES) : sites.filter(site => ids.includes(site.site_id))
  ), [ids, sites]);

  if (!active) return null;
  if (!sites.length) return <p>No sites with estimates match this trip.</p>;

  const selectedIds = selected.map(site => site.site_id);
  const full = selected.length >= MAX_SITES;
  return (
    <section className="trip-comparison">
      <details>
        <summary>Choose sites ({selected.length}/{MAX_SITES})</summary>
        {full && sites.length > MAX_SITES && <p>Uncheck a site to add another.</p>}
        <div className="trip-options">
          {sites.map(({ site_id, site_name }) => {
            const checked = selectedIds.includes(site_id);
            return (
              <label key={site_id}>
                <input
                  type="checkbox"
                  checked={checked}
                  disabled={!checked && full}
                  onChange={() => setIds(checked
                    ? selectedIds.filter(id => id !== site_id)
                    : [...selectedIds, site_id])}
                />
                {site_name}
              </label>
            );
          })}
        </div>
      </details>
      {selected.length ? <ComparisonTable sites={selected} metric={metric} /> : <p>Choose up to five sites to compare.</p>}
    </section>
  );
}
