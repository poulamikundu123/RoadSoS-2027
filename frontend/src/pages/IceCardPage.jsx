import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { FloppyDisk, Lock, Plus, Trash } from '@phosphor-icons/react';
import { useApp } from '../AppContext';
import DispatchStrip from '../components/DispatchStrip';
import { apiRequest } from '../lib/api';
import { formatIncidentStatus } from '../lib/labels';

const BLOOD_GROUPS = ['UNK', 'O+', 'O-', 'A+', 'A-', 'B+', 'B-', 'AB+', 'AB-'];

export default function IceCardPage() {
  const { user, iceCard, saveIceCard, showToast, t } = useApp();
  const [form, setForm] = useState(iceCard);
  const [saving, setSaving] = useState(false);
  const [history, setHistory] = useState([]);

  useEffect(() => {
    setForm(iceCard);
  }, [iceCard]);

  useEffect(() => {
    if (user?.role === 'citizen') {
      apiRequest('/api/citizen/incidents')
        .then((d) => setHistory(d.incidents || []))
        .catch(() => setHistory([]));
    }
  }, [user]);

  const addContact = () => {
    if ((form.ice_contacts || []).length >= 5) return;
    setForm((prev) => ({
      ...prev,
      ice_contacts: [...(prev.ice_contacts || []), { name: '', phone: '', relation: '' }],
    }));
  };

  const updateContact = (idx, key, val) => {
    setForm((prev) => {
      const next = [...(prev.ice_contacts || [])];
      next[idx] = { ...next[idx], [key]: val };
      return { ...prev, ice_contacts: next };
    });
  };

  const removeContact = (idx) => {
    setForm((prev) => ({
      ...prev,
      ice_contacts: (prev.ice_contacts || []).filter((_, i) => i !== idx),
    }));
  };

  const handleSave = async (e) => {
    e.preventDefault();
    setSaving(true);
    const cleaned = {
      ...form,
      ice_contacts: (form.ice_contacts || []).filter((c) => c.name.trim() && c.phone.trim()),
    };
    saveIceCard(cleaned);
    if (user?.role === 'citizen') {
      try {
        await apiRequest('/api/citizen/profile', {
          method: 'PUT',
          body: {
            blood_group: cleaned.blood_group,
            allergies: cleaned.allergies,
            chronic_conditions: cleaned.chronic_conditions,
            ice_contacts: cleaned.ice_contacts,
          },
        });
        showToast('Saved to your account and this phone', 'ok');
      } catch (err) {
        showToast(`Saved on this phone (${err.message})`, 'warn');
      }
    } else {
      showToast('Saved on this phone', 'ok');
    }
    setSaving(false);
  };

  return (
    <div className="page-wrap">
      <DispatchStrip />

      <div className="page-header">
        <div className="row-between">
          <div className="stack-sm" style={{ gap: 4 }}>
            <h1 className="page-title">Emergency medical card</h1>
            <p className="lead">
              Fill this out once so your blood group and allergies go inside every SOS text message.
            </p>
          </div>
          <span className={`tag ${user?.role === 'citizen' ? 'tag-green' : 'tag-blue'}`}>
            {user?.role === 'citizen' ? 'Backed up' : 'On this phone only'}
          </span>
        </div>
      </div>

      <div className="grid-2" style={{ alignItems: 'start' }}>
        <form onSubmit={handleSave} className="card stack">
          <h2 className="section-title">Your medical details</h2>
          <div className="grid-2" style={{ gap: 10 }}>
            <div className="field">
              <label htmlFor="ice-name">Full name</label>
              <input
                id="ice-name"
                className="input"
                value={form.victim_name || ''}
                onChange={(e) => setForm({ ...form, victim_name: e.target.value })}
              />
            </div>
            <div className="field">
              <label htmlFor="ice-phone">Phone</label>
              <input
                id="ice-phone"
                className="input mono"
                type="tel"
                placeholder="+91..."
                value={form.reporter_phone || ''}
                onChange={(e) => setForm({ ...form, reporter_phone: e.target.value })}
              />
            </div>
          </div>

          <div className="grid-2" style={{ gap: 10 }}>
            <div className="field">
              <label htmlFor="ice-bg">Blood group</label>
              <select
                id="ice-bg"
                className="select mono"
                value={form.blood_group || 'UNK'}
                onChange={(e) => setForm({ ...form, blood_group: e.target.value })}
              >
                {BLOOD_GROUPS.map((bg) => (
                  <option key={bg} value={bg}>
                    {bg}
                  </option>
                ))}
              </select>
            </div>
            <div className="field">
              <label htmlFor="ice-allergies">Allergies</label>
              <input
                id="ice-allergies"
                className="input"
                placeholder="Penicillin, sulfa"
                value={form.allergies || ''}
                onChange={(e) => setForm({ ...form, allergies: e.target.value })}
              />
            </div>
          </div>

          <div className="field">
            <label htmlFor="ice-cond">Health conditions</label>
            <input
              id="ice-cond"
              className="input"
              placeholder="Diabetes, asthma"
              value={form.chronic_conditions || ''}
              onChange={(e) => setForm({ ...form, chronic_conditions: e.target.value })}
            />
          </div>

          <div className="stack-sm">
            <div className="row-between">
              <span className="micro">Emergency contacts (max 5)</span>
              <button type="button" className="btn btn-quiet btn-sm" onClick={addContact}>
                <Plus size={14} weight="bold" aria-hidden="true" />
                Add contact
              </button>
            </div>
            {(form.ice_contacts || []).map((c, idx) => (
              <div key={idx} className="ice-contact-row">
                <input
                  className="input"
                  style={{ minHeight: 42 }}
                  placeholder="Name"
                  value={c.name}
                  onChange={(e) => updateContact(idx, 'name', e.target.value)}
                />
                <input
                  className="input mono"
                  style={{ minHeight: 42 }}
                  placeholder="+91..."
                  value={c.phone}
                  onChange={(e) => updateContact(idx, 'phone', e.target.value)}
                />
                <button
                  type="button"
                  className="btn btn-outline btn-sm"
                  aria-label="Remove contact"
                  onClick={() => removeContact(idx)}
                >
                  <Trash size={14} weight="bold" aria-hidden="true" />
                </button>
              </div>
            ))}
          </div>

          <button type="submit" className="btn btn-ink" disabled={saving}>
            <FloppyDisk size={16} weight="bold" aria-hidden="true" />
            {saving ? 'Saving...' : 'Save changes'}
          </button>
        </form>

        <div className="stack">
          <div className="notice notice-green stack-sm">
            <div className="row" style={{ gap: 8 }}>
              <Lock size={15} weight="bold" aria-hidden="true" />
              <strong>Your details stay private</strong>
            </div>
            <p style={{ margin: 0 }}>
              Nearby hospitals only see basic injury info at first. Your name, phone, and allergies are shared only after one hospital accepts your case.
            </p>
            {!user && (
              <Link to="/login" className="btn btn-outline btn-sm" style={{ alignSelf: 'flex-start' }}>
                Sign in to back up
              </Link>
            )}
          </div>

          {user?.role === 'citizen' && (
            <div className="card stack-sm">
              <h2 className="card-title">Past alerts</h2>
              {history.length === 0 ? (
                <p className="meta">No alerts sent from this account yet.</p>
              ) : (
                <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="citizen-hist-cap">
                  <table className="data-table">
                    <caption id="citizen-hist-cap" className="sr-only">Past SOS alerts</caption>
                    <thead>
                      <tr>
                        <th>Reference</th>
                        <th>Priority</th>
                        <th>Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {history.map((inc) => (
                        <tr key={inc.id}>
                          <th className="mono">{inc.public_code}</th>
                          <td data-label="Priority">
                            <span className={`tag ${inc.severity === 'CR' ? 'tag-red' : inc.severity === 'MD' ? 'tag-amber' : 'tag-green'}`}>
                              {t.sevLabels[inc.severity] || inc.severity}
                            </span>
                          </td>
                          <td data-label="Status">{formatIncidentStatus(inc.status)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
