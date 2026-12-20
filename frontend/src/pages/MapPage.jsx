import React, { useCallback, useEffect, useState } from 'react';
import {
  CloudRain,
  Crosshair,
  Moon,
  Phone,
  Sun,
  WarningOctagon,
  WifiSlash,
} from '@phosphor-icons/react';
import { useApp } from '../AppContext';
import CapabilityMap from '../components/CapabilityMap';
import DispatchStrip from '../components/DispatchStrip';
import { apiRequest } from '../lib/api';
import { formatMissingCapability, formatRoutingSummary, formatTraumaTier } from '../lib/labels';

const CRIT_FLAGS = ['UNC', 'NBR', 'BLD', 'SPN', 'TRP', 'FIR', 'CHD'];

export default function MapPage() {
  const { coords, setCoords, requestGps, t, openSOS, isOnline, isStaff } = useApp();
  const [severity, setSeverity] = useState('CR');
  const [flags, setFlags] = useState(['UNC', 'BLD']);
  const [weather, setWeather] = useState('clear_day');
  const [offlineSim, setOfflineSim] = useState(!isOnline);
  const [radiusKm, setRadiusKm] = useState(35);
  const [facilities, setFacilities] = useState([]);
  const [routing, setRouting] = useState(null);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  const loadData = useCallback(async () => {
    setLoading(true);
    setErrorMsg('');
    try {
      const [nearRes, recRes] = await Promise.all([
        apiRequest(
          `/api/facilities/nearby?lat=${coords.lat}&lng=${coords.lng}&radius_km=${radiusKm}&include_diverting=true`
        ),
        apiRequest('/api/routing/recommend', {
          method: 'POST',
          body: {
            lat: coords.lat,
            lng: coords.lng,
            severity,
            flags,
            weather_context: weather,
            offline: offlineSim,
          },
        }),
      ]);
      setFacilities(nearRes.facilities || []);
      setRouting(recRes);
    } catch (err) {
      setErrorMsg(err.message || 'Could not load nearby hospitals right now.');
    } finally {
      setLoading(false);
    }
  }, [coords.lat, coords.lng, radiusKm, severity, flags, weather, offlineSim]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const toggleFlag = (code) => {
    setFlags((prev) => (prev.includes(code) ? prev.filter((x) => x !== code) : [...prev, code]));
  };

  return (
    <div className="page-wrap wide">
      {!isStaff && <DispatchStrip />}

      <div className="page-header">
        <div className="row-between">
          <div className="stack-sm" style={{ gap: 4 }}>
            <h1 className="page-title">Best open hospitals nearby</h1>
            <p className="lead">
              For serious crashes, we skip clinics without CT scans or blood banks and point you to the closest open hospital ready for major injuries.
            </p>
          </div>
          {!isStaff && (
            <button
              type="button"
              className="btn btn-sos"
              onClick={() => openSOS({ severity, flags, source_channel: 'app_sos' })}
            >
              <WarningOctagon size={16} weight="bold" aria-hidden="true" />
              Send SOS here
            </button>
          )}
        </div>
      </div>

      <div className="stack">
        <div className="card stack-sm">
          <div className="row-between">
            <div className="row" style={{ gap: 8 }}>
              <button type="button" className="btn btn-quiet btn-sm" onClick={requestGps}>
                <Crosshair size={14} weight="bold" aria-hidden="true" />
                Use my location
              </button>
              <span className="mono meta" style={{ fontSize: 12 }}>
                {coords.lat.toFixed(4)}, {coords.lng.toFixed(4)}
              </span>
            </div>

            <div className="row" role="group" aria-label="Conditions">
              <button
                type="button"
                className={`chip ${weather === 'clear_day' ? 'selected' : ''}`}
                style={{ minHeight: 34, padding: '4px 10px', fontSize: 12 }}
                onClick={() => setWeather('clear_day')}
              >
                <Sun size={14} weight="bold" aria-hidden="true" /> Day
              </button>
              <button
                type="button"
                className={`chip ${weather === 'night' ? 'selected' : ''}`}
                style={{ minHeight: 34, padding: '4px 10px', fontSize: 12 }}
                onClick={() => setWeather('night')}
              >
                <Moon size={14} weight="bold" aria-hidden="true" /> Night
              </button>
              <button
                type="button"
                className={`chip ${weather === 'rain' ? 'selected' : ''}`}
                style={{ minHeight: 34, padding: '4px 10px', fontSize: 12 }}
                onClick={() => setWeather('rain')}
              >
                <CloudRain size={14} weight="bold" aria-hidden="true" /> Rain
              </button>
              <button
                type="button"
                className={`chip ${offlineSim ? 'selected-red' : ''}`}
                style={{ minHeight: 34, padding: '4px 10px', fontSize: 12 }}
                onClick={() => setOfflineSim((o) => !o)}
              >
                <WifiSlash size={14} weight="bold" aria-hidden="true" /> {offlineSim ? 'No-internet map' : 'Hide map tiles'}
              </button>
            </div>
          </div>

          <div className="row-between">
            <div className="chip-group">
              {['CR', 'MD', 'MN'].map((s) => (
                <button
                  key={s}
                  type="button"
                  className={`chip ${severity === s ? (s === 'CR' ? 'selected-red' : 'selected') : ''}`}
                  style={{ minHeight: 34, padding: '4px 12px', fontSize: 12 }}
                  onClick={() => setSeverity(s)}
                >
                  {t.sevLabels[s]}
                </button>
              ))}
            </div>
            <div className="row" style={{ fontSize: 13 }}>
              <label htmlFor="map-radius" className="micro">Search distance</label>
              <select
                id="map-radius"
                className="select"
                style={{ width: 112, minHeight: 36, padding: '4px 8px', fontSize: 13 }}
                value={radiusKm}
                onChange={(e) => setRadiusKm(Number(e.target.value))}
              >
                <option value={15}>15 km</option>
                <option value={35}>35 km</option>
                <option value={50}>50 km</option>
                <option value={100}>100 km</option>
              </select>
            </div>
          </div>

          <div className="chip-group" role="group" aria-label="Injuries">
            {CRIT_FLAGS.map((code) => (
              <button
                key={code}
                type="button"
                className={`chip ${flags.includes(code) ? 'selected' : ''}`}
                style={{ minHeight: 32, padding: '4px 10px', fontSize: 12 }}
                onClick={() => toggleFlag(code)}
              >
                {t.flagLabels[code]}
              </button>
            ))}
          </div>
        </div>

        {errorMsg && <div className="notice notice-red">{errorMsg}</div>}

        <CapabilityMap
          center={[coords.lat, coords.lng]}
          facilities={facilities}
          recommended={routing?.recommended}
          nearest={routing?.nearest}
          offline={offlineSim}
          onPickCenter={(lat, lng) => setCoords({ lat, lng, source: 'map_click' })}
        />

        <p className="meta" style={{ fontSize: 12 }}>
          Tap anywhere on the map to move the crash pin. Drive times are rough estimates from road distance, weather, and light — not live traffic.
        </p>

        {routing && (routing.nearest || routing.recommended) ? (
          <div className="grid-2">
            <div className="notice notice-amber stack-sm">
              <div className="row-between">
                <span className="tag tag-amber">Closest hospital</span>
                <span className="mono" style={{ fontSize: 12 }}>
                  {routing.nearest?.eta_min} min · {routing.nearest?.distance_km} km
                </span>
              </div>
              <h2 className="card-title">{routing.nearest?.name}</h2>
              <div style={{ fontSize: 13 }}>
                {routing.nearest?.is_accepting ? 'Open for cases' : 'Full / paused'} ·{' '}
                {formatTraumaTier(routing.nearest?.trauma_tier)}
              </div>
              {routing.nearest?.missing_capabilities?.length > 0 && (
                <div style={{ fontSize: 12 }}>
                  Missing: {routing.nearest.missing_capabilities.map(formatMissingCapability).join(', ')}
                </div>
              )}
            </div>

            <div className="notice notice-green stack-sm">
              <div className="row-between">
                <span className="tag tag-green">Best match</span>
                <span className="mono" style={{ fontSize: 12 }}>
                  {routing.recommended
                    ? `${routing.recommended.eta_min} min · ${routing.recommended.distance_km} km`
                    : 'None open'}
                </span>
              </div>
              <h2 className="card-title">{routing.recommended?.name || 'All nearby hospitals are full'}</h2>
              <div style={{ fontSize: 13 }}>{formatRoutingSummary(routing)}</div>
              {routing.recommended?.phone && (
                <a href={`tel:${routing.recommended.phone}`} className="btn btn-accept btn-sm" style={{ alignSelf: 'flex-start' }}>
                  <Phone size={14} weight="bold" aria-hidden="true" />
                  Call {routing.recommended.phone}
                </a>
              )}
            </div>
          </div>
        ) : (
          <div className="card-recessed stack-sm">
            <div className="card-title">{loading ? 'Searching nearby...' : 'No approved hospitals in this area yet'}</div>
            <p className="meta">
              Hospitals show up here once they sign up and get approved. Call <kbd className="kbd-dial">108</kbd> or <kbd className="kbd-dial">112</kbd> for an ambulance right away.
            </p>
          </div>
        )}

        {facilities.length > 0 && (
          <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="nearby-fac-cap">
            <table className="data-table">
              <caption id="nearby-fac-cap" className="sr-only">Approved hospitals within selected distance</caption>
              <thead>
                <tr>
                  <th>Hospital</th>
                  <th>Type</th>
                  <th>Services</th>
                  <th>Status</th>
                  <th>Distance</th>
                </tr>
              </thead>
              <tbody>
                {facilities.map((f) => (
                  <tr key={f.id}>
                    <th>{f.name}</th>
                    <td data-label="Type">{formatTraumaTier(f.trauma_tier, true)}</td>
                    <td data-label="Services">
                      {[f.has_24x7_er ? '24/7 ER' : null, f.has_ct_scan ? 'CT scan' : null, f.has_blood_bank ? 'Blood bank' : null]
                        .filter(Boolean)
                        .join(' · ') || '—'}
                    </td>
                    <td data-label="Status">
                      <span className={`tag ${f.is_accepting ? 'tag-green' : 'tag-red'}`}>
                        {f.is_accepting ? 'Open' : 'Full / paused'}
                      </span>
                    </td>
                    <td data-label="Distance" className="mono">{f.distance_km} km</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
