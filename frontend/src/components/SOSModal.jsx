import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Crosshair, Phone, WarningOctagon, X } from '@phosphor-icons/react';
import { useApp } from '../AppContext';
import { apiRequest, getQueuedSOSCount, queueOfflineSOS } from '../lib/api';
import { formatRoutingSummary } from '../lib/labels';
import { encodeSmsPacket } from '../lib/smsCodec';
import PacketCard from './PacketCard';

const ALL_FLAGS = ['UNC', 'NBR', 'BLD', 'SPN', 'TRP', 'FIR', 'CHD', 'BRN', 'FRC'];

export default function SOSModal() {
  const {
    sosModalOpen,
    sosPrefill,
    closeSOS,
    coords,
    requestGps,
    iceCard,
    t,
    setQueuedCount,
    showToast,
  } = useApp();

  const dialogRef = useRef(null);
  const [mechanism, setMechanism] = useState('2W');
  const [flags, setFlags] = useState(['UNC']);
  const [victimCount, setVictimCount] = useState(1);
  const [landmark, setLandmark] = useState('');
  const [weather, setWeather] = useState('clear_day');
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState(null);
  const [errorMsg, setErrorMsg] = useState('');

  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;
    if (sosModalOpen) {
      setResult(null);
      setErrorMsg('');
      if (sosPrefill) {
        if (sosPrefill.mechanism) setMechanism(sosPrefill.mechanism);
        if (Array.isArray(sosPrefill.flags)) setFlags(sosPrefill.flags);
      }
      if (!dlg.open) dlg.showModal();
    } else if (dlg.open) {
      dlg.returnValue = '';
      dlg.close();
    }
  }, [sosModalOpen, sosPrefill]);

  const toggleFlag = (code) => {
    setFlags((prev) => (prev.includes(code) ? prev.filter((x) => x !== code) : [...prev, code]));
  };

  const derivedSeverity = useMemo(() => {
    const crit = ['UNC', 'NBR', 'BLD', 'SPN', 'TRP', 'FIR', 'CHD'];
    if (victimCount >= 2 || flags.some((f) => crit.includes(f))) return 'CR';
    if (flags.includes('BRN') || flags.includes('FRC')) return 'MD';
    return 'MN';
  }, [flags, victimCount]);

  const livePacket = useMemo(
    () =>
      encodeSmsPacket({
        lat: coords.lat,
        lng: coords.lng,
        severity: derivedSeverity,
        mechanism,
        flags,
        victim_count: victimCount,
        blood_group: iceCard.blood_group || 'UNK',
        allergy: iceCard.allergies || '',
        landmark,
        smsRecipient: iceCard.ice_contacts?.[0]?.phone || '',
      }),
    [coords, derivedSeverity, mechanism, flags, victimCount, iceCard, landmark]
  );

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setErrorMsg('');
    const payload = {
      lat: coords.lat,
      lng: coords.lng,
      severity: derivedSeverity,
      mechanism,
      flags,
      victim_count: Number(victimCount) || 1,
      source_channel: sosPrefill?.source_channel || 'app_sos',
      blood_group: iceCard.blood_group || 'UNK',
      allergies: iceCard.allergies || '',
      chronic_conditions: iceCard.chronic_conditions || '',
      victim_name: iceCard.victim_name || '',
      reporter_phone: iceCard.reporter_phone || undefined,
      landmark_note: landmark,
      weather_context: weather,
    };
    try {
      const res = await apiRequest('/api/incidents', { method: 'POST', body: payload });
      setResult(res);
      showToast(`Alert sent (${res.public_code})`, 'ok');
    } catch (err) {
      if (!err.status) {
        try {
          await queueOfflineSOS(payload);
          setQueuedCount(await getQueuedSOSCount());
          setResult({
            offlineQueued: true,
            sms_packet: livePacket.packet,
            septet_count: livePacket.septetCount,
            sms_uri_template: livePacket.smsUri,
          });
          showToast('Saved offline — send via SMS app now', 'warn');
        } catch {
          setErrorMsg('Offline storage unavailable. Open the SMS app below.');
        }
      } else {
        setErrorMsg(err.message);
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <dialog
      ref={dialogRef}
      className="rs-dialog"
      aria-labelledby="sos-dialog-title"
      onCancel={closeSOS}
      onClose={() => {
        if (dialogRef.current) dialogRef.current.returnValue = '';
        closeSOS();
      }}
    >
      <div className="stack">
        <div className="row-between">
          <div className="row" style={{ gap: 8 }}>
            <WarningOctagon size={20} weight="fill" color="#C81E2B" aria-hidden="true" />
            <h1 id="sos-dialog-title" className="section-title">
              Send SOS
            </h1>
          </div>
          <button type="button" className="btn btn-quiet btn-sm" onClick={closeSOS} aria-label="Close SOS dialog">
            <X size={16} weight="bold" aria-hidden="true" />
          </button>
        </div>

        <div className="row-between card-recessed" style={{ padding: '10px 12px' }}>
          <div className="mono" style={{ fontSize: 12 }}>
            {coords.lat.toFixed(4)}, {coords.lng.toFixed(4)}{' '}
            <span className={`tag ${coords.source === 'gps' ? 'tag-green' : 'tag-amber'}`}>
              {coords.source === 'gps' ? 'My location' : 'Map pin'}
            </span>
          </div>
          <button type="button" className="btn btn-outline btn-sm" onClick={requestGps}>
            <Crosshair size={14} weight="bold" aria-hidden="true" />
            Use my location
          </button>
        </div>

        {!result ? (
          <form onSubmit={handleSubmit} className="stack">
            <div className="grid-2" style={{ gap: 10 }}>
              <div className="field">
                <label htmlFor="sos-mech">Vehicle</label>
                <select
                  id="sos-mech"
                  className="select"
                  value={mechanism}
                  onChange={(e) => setMechanism(e.target.value)}
                >
                  {Object.entries(t.mechLabels).map(([k, v]) => (
                    <option key={k} value={k}>
                      {v}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label htmlFor="sos-victims">People injured</label>
                <input
                  id="sos-victims"
                  className="input mono"
                  type="number"
                  min={1}
                  max={99}
                  value={victimCount}
                  onChange={(e) => setVictimCount(e.target.value)}
                />
              </div>
            </div>

            <div className="field">
              <div className="row-between">
                <label>What do you see?</label>
                <span className={`tag ${derivedSeverity === 'CR' ? 'tag-red' : derivedSeverity === 'MD' ? 'tag-amber' : 'tag-green'}`}>
                  {t.sevLabels[derivedSeverity]}
                </span>
              </div>
              <div className="chip-group">
                {ALL_FLAGS.map((code) => {
                  const sel = flags.includes(code);
                  return (
                    <button
                      key={code}
                      type="button"
                      className={`chip ${sel ? 'selected-red' : ''}`}
                      style={{ minHeight: 38, padding: '5px 10px', fontSize: 12 }}
                      aria-pressed={sel}
                      onClick={() => toggleFlag(code)}
                    >
                      {t.flagLabels[code]}
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="grid-2" style={{ gap: 10 }}>
              <div className="field">
                <label htmlFor="sos-landmark">Landmark (optional)</label>
                <input
                  id="sos-landmark"
                  className="input"
                  maxLength={40}
                  placeholder="Near bus stop, bridge, or shop"
                  value={landmark}
                  onChange={(e) => setLandmark(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="sos-weather">Weather / light</label>
                <select
                  id="sos-weather"
                  className="select"
                  value={weather}
                  onChange={(e) => setWeather(e.target.value)}
                >
                  <option value="clear_day">Day, clear</option>
                  <option value="night">Night</option>
                  <option value="rain">Rain</option>
                  <option value="night_rain">Night and rain</option>
                </select>
              </div>
            </div>

            {errorMsg && (
              <div className="notice notice-red" role="alert">
                {errorMsg}
              </div>
            )}

            <PacketCard
              packet={livePacket.packet}
              septetCount={livePacket.septetCount}
              maxSeptets={livePacket.maxSeptets}
              smsUri={livePacket.smsUri}
              truncatedFields={livePacket.truncatedFields}
            />

            <div className="row-between dialog-actions">
              <button type="button" className="btn btn-quiet" autoFocus onClick={closeSOS}>
                Cancel
              </button>
              <button type="submit" className="btn btn-sos" disabled={submitting}>
                {submitting ? 'Sending...' : 'Send help alert'}
              </button>
            </div>
          </form>
        ) : (
          <div className="stack">
            <div className={`notice ${result.offlineQueued ? 'notice-amber' : 'notice-green'}`}>
              <strong>
                {result.offlineQueued
                  ? 'Saved on your phone — tap Open SMS app below to send without internet.'
                  : `Help alert sent (ref ${result.public_code})`}
              </strong>
              {!result.offlineQueued && (
                <div style={{ marginTop: 4 }}>
                  Hospitals alerted nearby: <strong>{result.notified_facilities_count}</strong>
                </div>
              )}
            </div>
            <PacketCard
              packet={result.sms_packet}
              septetCount={result.septet_count}
              smsUri={result.sms_uri_template}
            />
            {result.routing?.recommended && (
              <div className="card-recessed stack-sm">
                <span className="tag tag-green" style={{ alignSelf: 'flex-start' }}>
                  Best hospital match
                </span>
                <p style={{ margin: 0, fontSize: 14 }}>
                  <strong>{result.routing.recommended.name}</strong> ({result.routing.recommended.eta_min} min,{' '}
                  {result.routing.recommended.distance_km} km)
                </p>
                <p className="meta" style={{ fontSize: 12 }}>{formatRoutingSummary(result.routing)}</p>
              </div>
            )}
            <div className="row dialog-actions">
              <a href="tel:108" className="btn btn-sos">
                <Phone size={15} weight="bold" aria-hidden="true" />
                Call 108
              </a>
              <button type="button" className="btn btn-ink" onClick={closeSOS}>
                Done
              </button>
            </div>
          </div>
        )}
      </div>
    </dialog>
  );
}
