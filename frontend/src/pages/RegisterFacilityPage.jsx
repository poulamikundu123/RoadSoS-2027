import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Crosshair, PlusSquare } from '@phosphor-icons/react';
import { useApp } from '../AppContext';
import { apiRequest } from '../lib/api';

export default function RegisterFacilityPage() {
  const { coords, requestGps, loginSuccess, showToast } = useApp();
  const navigate = useNavigate();
  const [form, setForm] = useState({
    email: '',
    password: '',
    contact_name: '',
    contact_phone: '',
    facility_name: '',
    facility_type: 'hospital',
    trauma_tier: 'district_hq',
    has_24x7_er: true,
    has_ct_scan: false,
    has_blood_bank: false,
    service_radius_km: 25,
    lat: coords.lat,
    lng: coords.lng,
    facility_phone: '',
    address: '',
  });
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  const handleUseGps = async () => {
    const next = await requestGps();
    setForm((prev) => ({ ...prev, lat: next.lat, lng: next.lng }));
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setErrorMsg('');
    try {
      const payload = {
        ...form,
        contact_phone: form.contact_phone || undefined,
        facility_phone: form.facility_phone || undefined,
        lat: Number(form.lat),
        lng: Number(form.lng),
        service_radius_km: Number(form.service_radius_km),
      };
      const res = await apiRequest('/api/auth/register-facility', { method: 'POST', body: payload });
      await loginSuccess(res);
      showToast('Sent for coordinator approval', 'ok');
      navigate('/facility');
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  const isBloodBank = form.facility_type === 'blood_bank';

  return (
    <div className="page-wrap" style={{ maxWidth: 740 }}>
      <div className="page-header">
        <span className="tag tag-amber" style={{ alignSelf: 'flex-start' }}>Needs approval first</span>
        <h1 className="page-title">Add a hospital or blood bank</h1>
        <p className="lead">
          New accounts stay hidden from crash alerts until a district coordinator approves them.
        </p>
      </div>

      <form onSubmit={handleSubmit} className="card stack">
        <h2 className="section-title">Hospital details</h2>
        <div className="grid-2" style={{ gap: 12 }}>
          <div className="field">
            <label htmlFor="rf-name">Hospital name</label>
            <input id="rf-name" className="input" required minLength={2} value={form.facility_name} onChange={(e) => setForm({ ...form, facility_name: e.target.value })} />
          </div>
          <div className="field">
            <label htmlFor="rf-type">Type</label>
            <select id="rf-type" className="select" value={form.facility_type} onChange={(e) => setForm({ ...form, facility_type: e.target.value })}>
              <option value="trauma_center">Trauma center</option>
              <option value="hospital">Hospital</option>
              <option value="chc">Community health center (CHC)</option>
              <option value="phc">Primary clinic (PHC)</option>
              <option value="blood_bank">Blood bank</option>
            </select>
          </div>
        </div>

        {!isBloodBank && (
          <div className="grid-2" style={{ gap: 12 }}>
            <div className="field">
              <label htmlFor="rf-tier">Hospital care level</label>
              <select id="rf-tier" className="select" value={form.trauma_tier} onChange={(e) => setForm({ ...form, trauma_tier: e.target.value })}>
                <option value="level_1">Major trauma center (Level 1)</option>
                <option value="level_2">Trauma center (Level 2)</option>
                <option value="level_3">Basic trauma center (Level 3)</option>
                <option value="district_hq">District hospital</option>
                <option value="chc">Community health center (CHC)</option>
                <option value="phc">Primary clinic (PHC)</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="rf-radius">Alert distance ({form.service_radius_km} km)</label>
              <input id="rf-radius" type="range" min={5} max={50} value={form.service_radius_km} onChange={(e) => setForm({ ...form, service_radius_km: Number(e.target.value) })} style={{ marginTop: 12 }} />
            </div>
          </div>
        )}

        {!isBloodBank && (
          <div className="row" style={{ gap: 18, fontSize: 14 }}>
            <label className="row" style={{ gap: 6, cursor: 'pointer' }}>
              <input type="checkbox" checked={form.has_24x7_er} onChange={(e) => setForm({ ...form, has_24x7_er: e.target.checked })} />
              24/7 emergency room
            </label>
            <label className="row" style={{ gap: 6, cursor: 'pointer' }}>
              <input type="checkbox" checked={form.has_ct_scan} onChange={(e) => setForm({ ...form, has_ct_scan: e.target.checked })} />
              CT scan
            </label>
            <label className="row" style={{ gap: 6, cursor: 'pointer' }}>
              <input type="checkbox" checked={form.has_blood_bank} onChange={(e) => setForm({ ...form, has_blood_bank: e.target.checked })} />
              Blood bank
            </label>
          </div>
        )}

        <div className="row-between">
          <span className="micro">Location on map</span>
          <button type="button" className="btn btn-quiet btn-sm" onClick={handleUseGps}>
            <Crosshair size={14} weight="bold" aria-hidden="true" />
            Use my location
          </button>
        </div>
        <div className="grid-2" style={{ gap: 12 }}>
          <div className="field">
            <label htmlFor="rf-lat">Latitude (north-south)</label>
            <input id="rf-lat" className="input mono" type="number" step="any" required value={form.lat} onChange={(e) => setForm({ ...form, lat: e.target.value })} />
          </div>
          <div className="field">
            <label htmlFor="rf-lng">Longitude (east-west)</label>
            <input id="rf-lng" className="input mono" type="number" step="any" required value={form.lng} onChange={(e) => setForm({ ...form, lng: e.target.value })} />
          </div>
        </div>

        <div className="grid-2" style={{ gap: 12 }}>
          <div className="field">
            <label htmlFor="rf-fphone">Emergency phone (optional)</label>
            <input id="rf-fphone" className="input mono" type="tel" value={form.facility_phone} onChange={(e) => setForm({ ...form, facility_phone: e.target.value })} />
          </div>
          <div className="field">
            <label htmlFor="rf-addr">Address or landmark</label>
            <input id="rf-addr" className="input" value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} />
          </div>
        </div>

        <hr style={{ border: 0, borderTop: '1px solid var(--border)', margin: '4px 0' }} />
        <h2 className="section-title">Your login</h2>

        <div className="grid-2" style={{ gap: 12 }}>
          <div className="field">
            <label htmlFor="rf-cname">Your name</label>
            <input id="rf-cname" className="input" required value={form.contact_name} onChange={(e) => setForm({ ...form, contact_name: e.target.value })} />
          </div>
          <div className="field">
            <label htmlFor="rf-cphone">Your phone (optional)</label>
            <input id="rf-cphone" className="input mono" type="tel" value={form.contact_phone} onChange={(e) => setForm({ ...form, contact_phone: e.target.value })} />
          </div>
        </div>

        <div className="grid-2" style={{ gap: 12 }}>
          <div className="field">
            <label htmlFor="rf-email">Work email</label>
            <input id="rf-email" className="input" type="email" required autoComplete="email" data-error="rf-email-err" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
            <div id="rf-email-err" className="field-error">Please enter a valid email address.</div>
          </div>
          <div className="field">
            <label htmlFor="rf-pw">Password (at least 8 characters)</label>
            <input id="rf-pw" className="input" type="password" required minLength={8} autoComplete="new-password" data-error="rf-pw-err" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
            <div id="rf-pw-err" className="field-error">Please use at least 8 characters.</div>
          </div>
        </div>

        {errorMsg && <div className="notice notice-red" role="alert">{errorMsg}</div>}

        <button type="submit" className="btn btn-ink" disabled={submitting}>
          <PlusSquare size={16} weight="bold" aria-hidden="true" />
          {submitting ? 'Submitting...' : 'Submit for approval'}
        </button>
      </form>
    </div>
  );
}
