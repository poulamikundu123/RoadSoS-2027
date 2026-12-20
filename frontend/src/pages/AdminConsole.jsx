import React, { useCallback, useEffect, useState } from 'react';
import { ArrowsClockwise, DownloadSimple, Plus } from '@phosphor-icons/react';
import { useApp } from '../AppContext';
import { apiRequest } from '../lib/api';
import {
  formatAuditAction,
  formatFacilityType,
  formatFlagList,
  formatIncidentStatus,
  formatLocalTime,
  formatRole,
  formatTargetType,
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

export default function AdminConsole() {
  const { showToast, t } = useApp();
  const [overview, setOverview] = useState(null);
  const [facilities, setFacilities] = useState([]);
  const [logs, setLogs] = useState([]);
  const [tab, setTab] = useState('incidents');
  const [assignTarget, setAssignTarget] = useState({});
  const [showAddFac, setShowAddFac] = useState(false);
  const [newFac, setNewFac] = useState({
    name: '',
    facility_type: 'trauma_center',
    trauma_tier: 'level_1',
    has_24x7_er: true,
    has_ct_scan: true,
    has_blood_bank: true,
    lat: 20.2961,
    lng: 85.8245,
    phone: '',
    data_source: 'govt_public_list',
  });

  const loadAll = useCallback(async () => {
    try {
      const [ov, fac, au] = await Promise.all([
        apiRequest('/api/admin/overview'),
        apiRequest('/api/admin/facilities'),
        apiRequest('/api/admin/audit-logs?limit=60'),
      ]);
      setOverview(ov);
      setFacilities(fac.facilities || []);
      setLogs(au.logs || []);
    } catch (err) {
      showToast(err.message, 'danger');
    }
  }, [showToast]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const decideFacility = async (id, decision) => {
    const verb = decision === 'approve' ? 'approve' : decision === 'reject' ? 'reject' : 'pause access for';
    const reason = window.prompt(`Short note for why you want to ${verb} this hospital:`) || '';
    if (reason.trim().length < 3) return;
    try {
      await apiRequest(`/api/admin/facilities/${id}/decision`, {
        method: 'POST',
        body: { decision, reason },
      });
      showToast('Hospital status updated', 'ok');
      await loadAll();
    } catch (err) {
      showToast(err.message, 'danger');
    }
  };

  const assignIncident = async (incId) => {
    const facId = Number(assignTarget[incId]);
    if (!facId) return;
    const reason = window.prompt('Why are you assigning this hospital?') || 'Balanced workload';
    if (reason.trim().length < 3) return;
    try {
      await apiRequest(`/api/admin/incidents/${incId}/assign`, {
        method: 'POST',
        body: { facility_id: facId, reason },
      });
      showToast('Hospital assigned', 'ok');
      await loadAll();
    } catch (err) {
      showToast(err.message, 'danger');
    }
  };

  const closeIncident = async (incId, status) => {
    const label = status === 'false_alarm' ? 'a false alarm' : 'completed';
    const reason = window.prompt(`Short note for marking this alert as ${label}:`) || 'Completed';
    if (reason.trim().length < 3) return;
    try {
      await apiRequest(`/api/admin/incidents/${incId}/close`, {
        method: 'POST',
        body: { status, reason },
      });
      showToast('Alert updated', 'ok');
      await loadAll();
    } catch (err) {
      showToast(err.message, 'danger');
    }
  };

  const handleAddFacility = async (e) => {
    e.preventDefault();
    try {
      await apiRequest('/api/admin/facilities', {
        method: 'POST',
        body: {
          ...newFac,
          lat: Number(newFac.lat),
          lng: Number(newFac.lng),
          phone: newFac.phone || undefined,
          verification_status: 'verified',
        },
      });
      showToast('Hospital added and approved', 'ok');
      setShowAddFac(false);
      await loadAll();
    } catch (err) {
      showToast(err.message, 'danger');
    }
  };

  const exportBundle = async () => {
    try {
      const bundle = await apiRequest('/api/admin/edar-bundle');
      downloadJson(bundle, 'roadsos-district-handoff.json');
    } catch (err) {
      showToast(err.message, 'danger');
    }
  };

  const kpis = overview?.kpis;
  const verifiedFacs = facilities.filter((f) => f.verification_status === 'verified' || f.verification_status === 'reverify');

  return (
    <div className="page-wrap wide">
      <div className="page-header">
        <div className="row-between">
          <div className="stack-sm" style={{ gap: 4 }}>
            <span className="tag tag-ink" style={{ alignSelf: 'flex-start' }}>Coordinator</span>
            <h1 className="page-title">District overview</h1>
          </div>
          <div className="row">
            <button type="button" className="btn btn-quiet btn-sm" onClick={loadAll}>
              <ArrowsClockwise size={14} weight="bold" aria-hidden="true" />
              Refresh
            </button>
            <button type="button" className="btn btn-ink btn-sm" onClick={exportBundle}>
              <DownloadSimple size={14} weight="bold" aria-hidden="true" />
              Download all reports
            </button>
          </div>
        </div>
      </div>

      <div className="stack">
        {kpis && (
          <div className="kpi-grid">
            <div className="kpi-card">
              <div className="micro">Open alerts</div>
              <div className="kpi-value red">{kpis.incidents_active}</div>
              <div className="meta mono" style={{ fontSize: 12 }}>{kpis.incidents_total} total</div>
            </div>
            <div className="kpi-card">
              <div className="micro">Waiting for review</div>
              <div className="kpi-value">{kpis.facilities_pending + kpis.facilities_reverify}</div>
              <div className="meta" style={{ fontSize: 12 }}>{kpis.facilities_pending} new · {kpis.facilities_reverify} upgrades</div>
            </div>
            <div className="kpi-card">
              <div className="micro">Open hospitals</div>
              <div className="kpi-value green">{kpis.facilities_verified_accepting}</div>
              <div className="meta" style={{ fontSize: 12 }}>{kpis.facilities_verified_diverting} full / paused</div>
            </div>
            <div className="kpi-card">
              <div className="micro">Typical accept time</div>
              <div className="kpi-value">{kpis.median_report_to_accept_min != null ? `${kpis.median_report_to_accept_min}m` : '—'}</div>
              <div className="meta" style={{ fontSize: 12 }}>{kpis.secondary_transfers_avoided} wrong-hospital trips avoided</div>
            </div>
          </div>
        )}

        <div className="chip-group" role="tablist">
          <button type="button" role="tab" aria-selected={tab === 'incidents'} className={`chip ${tab === 'incidents' ? 'selected' : ''}`} onClick={() => setTab('incidents')}>
            Alerts ({overview?.incidents?.length || 0})
          </button>
          <button type="button" role="tab" aria-selected={tab === 'facilities'} className={`chip ${tab === 'facilities' ? 'selected' : ''}`} onClick={() => setTab('facilities')}>
            Hospitals ({facilities.length})
          </button>
          <button type="button" role="tab" aria-selected={tab === 'audit'} className={`chip ${tab === 'audit' ? 'selected' : ''}`} onClick={() => setTab('audit')}>
            Activity log ({logs.length})
          </button>
        </div>

        {tab === 'incidents' && (
          <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="adm-inc-cap">
            <table className="data-table">
              <caption id="adm-inc-cap" className="sr-only">District alerts</caption>
              <thead>
                <tr>
                  <th>Reference</th>
                  <th>Priority</th>
                  <th>Status</th>
                  <th>Hospital</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {(overview?.incidents || []).map((inc) => {
                  const assignedFac = verifiedFacs.find((f) => f.id === inc.assigned_facility_id);
                  return (
                  <tr key={inc.id}>
                    <th className="mono">{inc.public_code}</th>
                    <td data-label="Priority">
                      <span className={`tag ${inc.severity === 'CR' ? 'tag-red' : inc.severity === 'MD' ? 'tag-amber' : 'tag-green'}`}>
                        {t.sevLabels[inc.severity] || inc.severity}
                      </span>{' '}
                      <span className="meta" style={{ fontSize: 12 }}>{formatFlagList(inc.flags, t.flagLabels)}</span>
                    </td>
                    <td data-label="Status">{formatIncidentStatus(inc.status)}</td>
                    <td data-label="Hospital">{inc.assigned_facility_id ? (assignedFac?.name || `Hospital #${inc.assigned_facility_id}`) : 'Not assigned yet'}</td>
                    <td data-label="Actions">
                      {inc.status !== 'resolved' && inc.status !== 'false_alarm' ? (
                        <div className="row" style={{ gap: 6 }}>
                          <select
                            className="select"
                            style={{ minHeight: 36, padding: '4px 8px', width: '100%', maxWidth: 220, minWidth: 140, fontSize: 13 }}
                            value={assignTarget[inc.id] || ''}
                            onChange={(e) => setAssignTarget({ ...assignTarget, [inc.id]: e.target.value })}
                          >
                            <option value="">Choose hospital...</option>
                            {verifiedFacs.map((f) => (
                              <option key={f.id} value={f.id}>{f.name}</option>
                            ))}
                          </select>
                          <button type="button" className="btn btn-ink btn-sm" onClick={() => assignIncident(inc.id)}>Assign</button>
                          <button type="button" className="btn btn-accept btn-sm" onClick={() => closeIncident(inc.id, 'resolved')}>Done</button>
                          <button type="button" className="btn btn-quiet btn-sm" onClick={() => closeIncident(inc.id, 'false_alarm')}>False alarm</button>
                        </div>
                      ) : (
                        <span className="meta" style={{ fontSize: 12 }}>Closed</span>
                      )}
                    </td>
                  </tr>
                  );
                })}
                {(!overview?.incidents || overview.incidents.length === 0) && (
                  <tr><td colSpan={5} className="meta">No alerts reported yet.</td></tr>
                )}
              </tbody>
            </table>
          </div>
        )}

        {tab === 'facilities' && (
          <div className="stack">
            <div className="row-between">
              <h2 className="section-title">Hospitals &amp; approvals</h2>
              <button type="button" className="btn btn-ink btn-sm" onClick={() => setShowAddFac((s) => !s)}>
                <Plus size={14} weight="bold" aria-hidden="true" />
                Add hospital
              </button>
            </div>

            {showAddFac && (
              <form onSubmit={handleAddFacility} className="card-recessed grid-3" style={{ gap: 10 }}>
                <input className="input" required placeholder="Hospital name" value={newFac.name} onChange={(e) => setNewFac({ ...newFac, name: e.target.value })} />
                <select className="select" value={newFac.facility_type} onChange={(e) => setNewFac({ ...newFac, facility_type: e.target.value })}>
                  <option value="trauma_center">Trauma center</option>
                  <option value="hospital">Hospital</option>
                  <option value="chc">Community health center (CHC)</option>
                  <option value="phc">Primary clinic (PHC)</option>
                  <option value="blood_bank">Blood bank</option>
                </select>
                <select className="select" value={newFac.trauma_tier} onChange={(e) => setNewFac({ ...newFac, trauma_tier: e.target.value })}>
                  <option value="level_1">Major trauma center (Level 1)</option>
                  <option value="level_2">Trauma center (Level 2)</option>
                  <option value="level_3">Basic trauma center (Level 3)</option>
                  <option value="district_hq">District hospital</option>
                  <option value="chc">Community health center (CHC)</option>
                  <option value="phc">Primary clinic (PHC)</option>
                  <option value="none">Not a hospital</option>
                </select>
                <input className="input mono" type="number" step="any" required placeholder="Map latitude (e.g. 20.29)" value={newFac.lat} onChange={(e) => setNewFac({ ...newFac, lat: e.target.value })} />
                <input className="input mono" type="number" step="any" required placeholder="Map longitude (e.g. 85.82)" value={newFac.lng} onChange={(e) => setNewFac({ ...newFac, lng: e.target.value })} />
                <button type="submit" className="btn btn-accept">Save &amp; approve hospital</button>
              </form>
            )}

            <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="adm-fac-cap">
              <table className="data-table">
                <caption id="adm-fac-cap" className="sr-only">Hospital directory</caption>
                <thead>
                  <tr>
                    <th>Hospital</th>
                    <th>Type</th>
                    <th>Approval</th>
                    <th>Status</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {facilities.map((f) => (
                    <tr key={f.id}>
                      <th>{f.name}</th>
                      <td data-label="Type">
                        {formatFacilityType(f.facility_type)} · {formatTraumaTier(f.trauma_tier, true)}
                        {f.pending_trauma_tier ? ` → ${formatTraumaTier(f.pending_trauma_tier, true)}` : ''}
                      </td>
                      <td data-label="Approval">
                        <span className={`tag ${f.verification_status === 'verified' ? 'tag-green' : 'tag-amber'}`}>
                          {formatVerificationStatus(f.verification_status)}
                        </span>
                      </td>
                      <td data-label="Status">
                        <span className={`tag ${f.is_accepting ? 'tag-green' : 'tag-red'}`}>
                          {f.is_accepting ? 'Open' : 'Full / paused'}
                        </span>
                      </td>
                      <td data-label="Actions">
                        <div className="row" style={{ gap: 6 }}>
                          {(f.verification_status === 'pending' || f.verification_status === 'reverify' || f.verification_status === 'rejected') && (
                            <button type="button" className="btn btn-accept btn-sm" onClick={() => decideFacility(f.id, 'approve')}>Approve</button>
                          )}
                          {f.verification_status === 'pending' && (
                            <button type="button" className="btn btn-quiet btn-sm" onClick={() => decideFacility(f.id, 'reject')}>Reject</button>
                          )}
                          {f.verification_status === 'verified' && (
                            <button type="button" className="btn btn-sos btn-sm" onClick={() => decideFacility(f.id, 'revoke')}>Pause</button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                  {facilities.length === 0 && (
                    <tr><td colSpan={5} className="meta">No hospitals registered yet.</td></tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {tab === 'audit' && (
          <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="adm-audit-cap">
            <table className="data-table">
              <caption id="adm-audit-cap" className="sr-only">Activity log</caption>
              <thead>
                <tr>
                  <th>When</th>
                  <th>Who</th>
                  <th>Action</th>
                  <th>Item</th>
                  <th>Note</th>
                </tr>
              </thead>
              <tbody>
                {logs.map((l) => (
                  <tr key={l.id}>
                    <th style={{ fontSize: 12, fontWeight: 500 }}>{formatLocalTime(l.created_at)}</th>
                    <td data-label="Who">{formatRole(l.actor_role)}</td>
                    <td data-label="Action">{formatAuditAction(l.action)}</td>
                    <td data-label="Item">{formatTargetType(l.target_type)} #{l.target_id}</td>
                    <td data-label="Note">{l.reason}</td>
                  </tr>
                ))}
                {logs.length === 0 && (
                  <tr><td colSpan={5} className="meta">No actions recorded yet.</td></tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
