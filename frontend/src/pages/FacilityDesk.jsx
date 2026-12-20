import React, { useCallback, useEffect, useState } from 'react';
import { ArrowsClockwise, ChatText, CheckCircle, DownloadSimple, Lock } from '@phosphor-icons/react';
import { useApp } from '../AppContext';
import { apiRequest } from '../lib/api';
import {
  formatChecklistTag,
  formatFacilityType,
  formatIncidentStatus,
  formatTraumaTier,
  formatVerificationStatus,
} from '../lib/labels';

function downloadJson(obj, filename) {
  const blob = new Blob([JSON.stringify(obj, null, 2)], { type: 'application/json' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export default function FacilityDesk() {
  const { showToast, t } = useApp();
  const [facility, setFacility] = useState(null);
  const [alerts, setAlerts] = useState([]);
  const [blockedMsg, setBlockedMsg] = useState('');
  const [smsText, setSmsText] = useState('');
  const [decoded, setDecoded] = useState(null);
  const [tierDraft, setTierDraft] = useState('phc');
  const [busyId, setBusyId] = useState(null);

  const loadFacility = useCallback(async () => {
    try {
      const me = await apiRequest('/api/facility/me');
      setFacility(me);
      setTierDraft(me.trauma_tier);
      if (me.verification_status === 'verified' || me.verification_status === 'reverify') {
        setBlockedMsg('');
        const res = await apiRequest('/api/facility/alerts');
        setAlerts(res.alerts || []);
      } else {
        setAlerts([]);
        setBlockedMsg(
          `Your status is "${formatVerificationStatus(me.verification_status)}". A coordinator must approve your hospital before alerts appear here.`
        );
      }
    } catch (err) {
      setBlockedMsg(err.message);
    }
  }, []);

  useEffect(() => {
    loadFacility();
    const timer = setInterval(loadFacility, 4000);
    return () => clearInterval(timer);
  }, [loadFacility]);

  const patchFacility = async (body, msg) => {
    try {
      const updated = await apiRequest('/api/facility/me', { method: 'PATCH', body });
      setFacility(updated);
      setTierDraft(updated.trauma_tier);
      showToast(msg || 'Details saved', 'ok');
    } catch (err) {
      showToast(err.message, 'danger');
    }
  };

  const handleAccept = async (id) => {
    setBusyId(id);
    try {
      await apiRequest(`/api/facility/alerts/${id}/accept`, { method: 'POST' });
      showToast('Case accepted — patient details are now visible', 'ok');
      await loadFacility();
    } catch (err) {
      showToast(err.message, 'danger');
    } finally {
      setBusyId(null);
    }
  };

  const handleAdvance = async (id, status) => {
    setBusyId(id);
    try {
      await apiRequest(`/api/facility/alerts/${id}/status`, { method: 'POST', body: { status } });
      showToast(`Updated to ${formatIncidentStatus(status)}`, 'ok');
      await loadFacility();
    } catch (err) {
      showToast(err.message, 'danger');
    } finally {
      setBusyId(null);
    }
  };

  const handleExportEdar = async (inc) => {
    try {
      const data = await apiRequest(`/api/facility/alerts/${inc.id}/edar-export`);
      downloadJson(data, `handoff-${inc.public_code}.json`);
    } catch (err) {
      showToast(err.message, 'danger');
    }
  };

  const handleDecodeSms = async (createIncident = false, autoAccept = false) => {
    if (!smsText.trim()) return;
    try {
      const res = await apiRequest('/api/facility/sms-intake', {
        method: 'POST',
        body: { raw_text: smsText, create_incident: createIncident, auto_accept: autoAccept },
      });
      setDecoded(res.decoded);
      if (res.incident) {
        showToast(`Added case ${res.incident.public_code}`, 'ok');
        setSmsText('');
        await loadFacility();
      }
    } catch (err) {
      showToast(err.message, 'danger');
    }
  };

  if (!facility) {
    return (
      <div className="page-wrap">
        <div className="card-recessed">Loading hospital inbox...</div>
      </div>
    );
  }

  const isApproved = facility.verification_status === 'verified' || facility.verification_status === 'reverify';

  return (
    <div className="page-wrap wide">
      <div className="page-header">
        <div className="row-between">
          <div className="stack-sm" style={{ gap: 6 }}>
            <div className="row" style={{ gap: 6 }}>
              <span className="tag">{formatFacilityType(facility.facility_type)}</span>
              <span className={`tag ${isApproved ? 'tag-green' : 'tag-amber'}`}>
                {formatVerificationStatus(facility.verification_status)}
              </span>
              {facility.pending_trauma_tier && (
                <span className="tag tag-amber">
                  Upgrade requested: {formatTraumaTier(facility.pending_trauma_tier, true)}
                </span>
              )}
            </div>
            <h1 className="page-title">{facility.name}</h1>
            <p className="meta" style={{ fontSize: 13 }}>
              {formatTraumaTier(facility.trauma_tier)} · Alert area: {facility.service_radius_km} km
            </p>
          </div>

          <div className="row">
            <button
              type="button"
              className={`btn ${facility.is_accepting ? 'btn-accept' : 'btn-sos'}`}
              onClick={() =>
                patchFacility(
                  { is_accepting: !facility.is_accepting },
                  !facility.is_accepting ? 'Now taking new cases' : 'Marked full / paused'
                )
              }
            >
              {facility.is_accepting ? 'Taking cases' : 'Full / paused'}
            </button>
            <button type="button" className="btn btn-quiet btn-sm" onClick={loadFacility}>
              <ArrowsClockwise size={14} weight="bold" aria-hidden="true" />
              Refresh
            </button>
          </div>
        </div>
      </div>

      <div className="stack">
        {blockedMsg && (
          <div className="notice notice-amber row" style={{ gap: 10 }}>
            <Lock size={16} weight="bold" aria-hidden="true" />
            <span>{blockedMsg}</span>
          </div>
        )}

        {facility.verification_status === 'reverify' && (
          <div className="notice notice-amber">
            Your upgrade to <strong>{formatTraumaTier(facility.pending_trauma_tier)}</strong> is waiting for approval. Your current{' '}
            <strong>{formatTraumaTier(facility.trauma_tier)}</strong> level stays active in the meantime.
          </div>
        )}

        <div className="grid-2" style={{ alignItems: 'start' }}>
          <div className="stack">
            <div className="row-between">
              <h2 className="section-title">Alerts nearby ({alerts.length})</h2>
              <span className="micro">Updates automatically</span>
            </div>

            {alerts.length === 0 && isApproved && (
              <div className="card-recessed">No active crash alerts within {facility.service_radius_km} km.</div>
            )}

            {alerts.map((al) => {
              const isFull = al.privacy_scope === 'full';
              return (
                <article
                  key={al.id}
                  className="card stack-sm"
                  style={al.severity === 'CR' ? { borderColor: '#E5B6BA' } : undefined}
                >
                  <div className="row-between">
                    <div className="row" style={{ gap: 6 }}>
                      <span className={`tag ${al.severity === 'CR' ? 'tag-red' : al.severity === 'MD' ? 'tag-amber' : 'tag-green'}`}>
                        {t.sevLabels[al.severity] || al.severity}
                      </span>
                      <span className="mono" style={{ fontWeight: 600, fontSize: 12 }}>{al.public_code}</span>
                      <span className="tag">{formatIncidentStatus(al.status)}</span>
                    </div>
                    <span className="mono meta" style={{ fontSize: 12 }}>
                      {al.distance_km ?? '—'} km · {al.eta_min ?? '—'} min
                    </span>
                  </div>

                  <div className="row" style={{ gap: 6 }}>
                    <span className="tag tag-blue">{t.mechLabels[al.mechanism] || al.mechanism}</span>
                    <span className="tag">{al.victim_count} hurt</span>
                    <span className="tag">Blood group: {al.blood_group === 'UNK' ? 'Unknown' : al.blood_group}</span>
                    {al.flags.map((f) => (
                      <span key={f} className="tag tag-red">{t.flagLabels[f] || f}</span>
                    ))}
                  </div>

                  {!isFull ? (
                    <div className="card-recessed stack-sm" style={{ padding: 12 }}>
                      <p className="meta" style={{ fontSize: 12 }}>
                        Approximate area only (~{al.approx_lat}, {al.approx_lng}). Name, phone, allergies, and exact map pin appear after you accept.
                      </p>
                      <button
                        type="button"
                        className="btn btn-accept"
                        disabled={busyId === al.id || !facility.is_accepting}
                        onClick={() => handleAccept(al.id)}
                      >
                        <CheckCircle size={16} weight="bold" aria-hidden="true" />
                        Accept case
                      </button>
                    </div>
                  ) : (
                    <div className="stack-sm">
                      <div className="notice notice-green">
                        <strong>Patient:</strong> {al.victim_name || 'Guest'} ·{' '}
                        <span className="mono">{al.reporter_phone || 'no phone given'}</span>
                        <br />
                        <strong>Allergies:</strong> {al.allergies || 'None'} ·{' '}
                        <strong>Health conditions:</strong> {al.chronic_conditions || 'None'}
                        <br />
                        <strong>Exact location:</strong> <span className="mono">{al.lat}, {al.lng}</span>{' '}
                        {al.landmark_note ? `(${al.landmark_note})` : ''}
                      </div>

                      {al.pre_arrival_checklist?.length > 0 && (
                        <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13 }}>
                          {al.pre_arrival_checklist.map((item) => (
                            <li key={item.code}>
                              <strong>{formatChecklistTag(item.code)}:</strong> {item.task}
                            </li>
                          ))}
                        </ul>
                      )}

                      <div className="row">
                        {al.status === 'accepted' && (
                          <button type="button" className="btn btn-ink btn-sm" disabled={busyId === al.id} onClick={() => handleAdvance(al.id, 'bay_ready')}>
                            Room ready for patient
                          </button>
                        )}
                        {al.status === 'bay_ready' && (
                          <button type="button" className="btn btn-accept btn-sm" disabled={busyId === al.id} onClick={() => handleAdvance(al.id, 'arrived')}>
                            Patient arrived
                          </button>
                        )}
                        <button type="button" className="btn btn-outline btn-sm" onClick={() => handleExportEdar(al)}>
                          <DownloadSimple size={14} weight="bold" aria-hidden="true" />
                          Download report
                        </button>
                      </div>
                    </div>
                  )}
                </article>
              );
            })}
          </div>

          <div className="stack">
            {isApproved && (
              <div className="card stack-sm">
                <div className="row">
                  <ChatText size={16} weight="bold" aria-hidden="true" />
                  <h2 className="card-title">Read an SOS text message</h2>
                </div>
                <p className="meta" style={{ fontSize: 12.5 }}>
                  Paste a crash SMS from a rider below to view the injuries and add it to your inbox.
                </p>
                <textarea
                  className="textarea mono"
                  style={{ fontSize: 12 }}
                  placeholder="Paste the SOS text message here..."
                  value={smsText}
                  onChange={(e) => setSmsText(e.target.value)}
                />
                <div className="row">
                  <button type="button" className="btn btn-outline btn-sm" onClick={() => handleDecodeSms(false, false)}>
                    Preview
                  </button>
                  <button type="button" className="btn btn-ink btn-sm" onClick={() => handleDecodeSms(true, true)}>
                    Read text &amp; accept case
                  </button>
                </div>
                {decoded && (
                  <div className={`notice ${decoded.parsed ? 'notice-green' : 'notice-amber'}`}>
                    {decoded.parsed ? (
                      <div className="stack-sm" style={{ gap: 4 }}>
                        <div>
                          <strong>{t.sevLabels[decoded.severity] || decoded.severity}</strong> ·{' '}
                          {t.mechLabels[decoded.mechanism] || decoded.mechanism} · {decoded.victim_count} hurt · Blood group:{' '}
                          <strong>{decoded.blood_group === 'UNK' ? 'Unknown' : decoded.blood_group}</strong> · Allergy:{' '}
                          {decoded.allergy || 'None'}
                        </div>
                        <div>
                          Injuries:{' '}
                          {(decoded.flags || []).map((f) => t.flagLabels[f] || f).join(', ') || 'None'}
                        </div>
                      </div>
                    ) : (
                      <span>Could not read this text cleanly: {(decoded.warnings || []).join(' ')}</span>
                    )}
                  </div>
                )}
              </div>
            )}

            <div className="card stack-sm">
              <h2 className="card-title">Services &amp; alert area</h2>
              <div className="field">
                <label htmlFor="fd-radius">Alert distance ({facility.service_radius_km} km)</label>
                <input
                  id="fd-radius"
                  type="range"
                  min={5}
                  max={50}
                  value={facility.service_radius_km}
                  onChange={(e) => patchFacility({ service_radius_km: Number(e.target.value) })}
                />
              </div>
              {facility.facility_type !== 'blood_bank' && (
                <>
                  <div className="field">
                    <label htmlFor="fd-tier">Hospital type (upgrades need approval)</label>
                    <div className="row">
                      <select
                        id="fd-tier"
                        className="select"
                        style={{ flex: 1 }}
                        value={tierDraft}
                        onChange={(e) => setTierDraft(e.target.value)}
                      >
                        <option value="level_1">Major trauma center (Level 1)</option>
                        <option value="level_2">Trauma center (Level 2)</option>
                        <option value="level_3">Basic trauma center (Level 3)</option>
                        <option value="district_hq">District hospital</option>
                        <option value="chc">Community health center (CHC)</option>
                        <option value="phc">Primary clinic (PHC)</option>
                      </select>
                      <button
                        type="button"
                        className="btn btn-outline btn-sm"
                        onClick={() => patchFacility({ trauma_tier: tierDraft }, 'Hospital type updated')}
                      >
                        Save
                      </button>
                    </div>
                  </div>
                  <div className="stack-sm" style={{ fontSize: 13 }}>
                    <label className="row" style={{ cursor: 'pointer' }}>
                      <input type="checkbox" checked={facility.has_24x7_er} onChange={(e) => patchFacility({ has_24x7_er: e.target.checked })} />
                      24/7 emergency room
                    </label>
                    <label className="row" style={{ cursor: 'pointer' }}>
                      <input type="checkbox" checked={facility.has_ct_scan} onChange={(e) => patchFacility({ has_ct_scan: e.target.checked })} />
                      CT scan available
                    </label>
                    <label className="row" style={{ cursor: 'pointer' }}>
                      <input type="checkbox" checked={facility.has_blood_bank} onChange={(e) => patchFacility({ has_blood_bank: e.target.checked })} />
                      Blood bank on site
                    </label>
                  </div>
                </>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
