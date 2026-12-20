import React, { useMemo } from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowRight,
  Drop,
  Fire,
  FirstAidKit,
  Hospital,
  Motorcycle,
  Pulse,
  WarningOctagon,
} from '@phosphor-icons/react';
import { useApp } from '../AppContext';
import CrashMonitor from '../components/CrashMonitor';
import DispatchStrip from '../components/DispatchStrip';
import Reveal from '../components/Reveal';
import { encodeSmsPacket } from '../lib/smsCodec';

export default function Home() {
  const { t, openSOS, coords, iceCard } = useApp();

  const previewSms = useMemo(
    () =>
      encodeSmsPacket({
        lat: coords.lat,
        lng: coords.lng,
        severity: 'CR',
        mechanism: '2W',
        flags: ['UNC'],
        victim_count: 1,
        blood_group: iceCard.blood_group || 'UNK',
        allergy: iceCard.allergies || '',
        smsRecipient: iceCard.ice_contacts?.[0]?.phone || '',
      }),
    [coords, iceCard]
  );

  const quickAid = [
    { to: '/triage?flag=UNC&mech=2W', label: t.flagLabels.UNC, icon: Pulse, tag: 'Critical' },
    { to: '/triage?flag=BLD&mech=2W', label: t.flagLabels.BLD, icon: Drop, tag: 'Critical' },
    { to: '/triage?flag=SPN&mech=2W', label: t.flagLabels.SPN, icon: Motorcycle, tag: 'Helmet safety' },
    { to: '/triage?flag=FIR&mech=4W', label: t.flagLabels.FIR, icon: Fire, tag: 'Move away' },
  ];

  return (
    <div className="page-wrap">
      <DispatchStrip />

      {/* Mobile-first action header */}
      <div className="stack" style={{ marginBottom: 16 }}>
        <div className="row-between" style={{ alignItems: 'flex-end' }}>
          <div className="stack-sm" style={{ gap: 4 }}>
            <h1 className="page-title">{t.home.title}</h1>
            <p className="lead">{t.home.sub}</p>
          </div>
          <span className="tag tag-green">{t.home.offlineNote}</span>
        </div>
      </div>

      {/* Primary Asymmetric Bento Grid */}
      <div className="bento bento-home">
        <div className="stack">
          {/* Dominant Signal-Red SOS Action Tile */}
          <button
            type="button"
            className="sos-tile"
            onClick={() => openSOS({ source_channel: 'app_sos' })}
          >
            <div className="row-between" style={{ width: '100%' }}>
              <WarningOctagon size={28} weight="fill" aria-hidden="true" />
              <span
                className="mono"
                style={{ fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.06em', opacity: 0.9 }}
              >
                No login required
              </span>
            </div>
            <div className="stack-sm" style={{ gap: 6 }}>
              <span className="sos-tile-title">{t.home.sosBtn}</span>
              <p className="sos-tile-sub">{t.home.sosSub}</p>
            </div>
            <div className="row" style={{ gap: 6, fontSize: 13, fontWeight: 600 }}>
              <span>Send help alert</span>
              <ArrowRight size={15} weight="bold" aria-hidden="true" />
            </div>
          </button>

          {/* Dual Action Row */}
          <div className="dual-action-grid">
            <Link to="/triage" className="card card-interactive row-between" style={{ padding: 14 }}>
              <div className="row" style={{ gap: 10 }}>
                <FirstAidKit size={20} weight="bold" aria-hidden="true" />
                <div>
                  <div className="card-title">{t.home.guideBtn}</div>
                  <div className="meta" style={{ fontSize: 12 }}>Available offline</div>
                </div>
              </div>
              <ArrowRight size={16} weight="bold" color="#63656B" aria-hidden="true" />
            </Link>

            <Link to="/map" className="card card-interactive row-between" style={{ padding: 14 }}>
              <div className="row" style={{ gap: 10 }}>
                <Hospital size={20} weight="bold" aria-hidden="true" />
                <div>
                  <div className="card-title">{t.home.mapBtn}</div>
                  <div className="meta" style={{ fontSize: 12 }}>Ready for serious injuries</div>
                </div>
              </div>
              <ArrowRight size={16} weight="bold" color="#63656B" aria-hidden="true" />
            </Link>
          </div>

          {/* Plain-English Emergency Text Preview (raw code expandable) */}
          <div className="card stack-sm" style={{ padding: 16 }}>
            <div className="row-between">
              <span className="card-title" style={{ fontSize: 14 }}>Emergency text preview</span>
              <span className="tag tag-green">
                Fits in 1 SMS · {previewSms.septetCount}/160 chars
              </span>
            </div>
            <div className="ruler-track">
              <div
                className="ruler-fill"
                style={{ width: `${Math.min(100, Math.round((previewSms.septetCount / 160) * 100))}%` }}
              />
            </div>
            <p className="meta" style={{ fontSize: 13 }}>
              Automatically includes: <strong>Your map link</strong> · Two-wheeler · Unconscious · Blood group:{' '}
              <strong>{iceCard.blood_group && iceCard.blood_group !== 'UNK' ? iceCard.blood_group : 'Not set'}</strong>
              {iceCard.allergies ? ` · Allergy: ${iceCard.allergies}` : ''}
            </p>
            <details style={{ fontSize: 12 }}>
              <summary style={{ cursor: 'pointer', color: 'var(--ink-muted)', fontWeight: 500 }}>
                Show exact text message hospitals decode
              </summary>
              <div className="packet-box" style={{ fontSize: 11, marginTop: 8 }}>
                {previewSms.packet}
              </div>
            </details>
          </div>
        </div>

        {/* Impact Detector Window Card */}
        <CrashMonitor />
      </div>

      {/* Quick First-Aid 2x2 / 4-up Tiles */}
      <Reveal delayMs={60} style={{ marginTop: 28 }}>
        <div className="stack-sm">
          <div className="row-between">
            <h2 className="section-title">Quick first-aid cards</h2>
            <Link to="/triage" className="meta" style={{ fontWeight: 500 }}>
              View all signs
            </Link>
          </div>
          <div className="quick-grid">
            {quickAid.map((item) => {
              const Icon = item.icon;
              return (
                <Link key={item.to} to={item.to} className="quick-tile">
                  <div className="row-between">
                    <Icon size={20} weight="bold" color="#141517" aria-hidden="true" />
                    <span className="tag tag-red">{item.tag}</span>
                  </div>
                  <span className="card-title">{item.label}</span>
                </Link>
              );
            })}
          </div>
        </div>
      </Reveal>

      {/* Quiet Role Directory (hairline editorial list) */}
      <Reveal delayMs={120} style={{ marginTop: 32 }}>
        <div className="card" style={{ padding: '4px 20px' }}>
          <div className="hairline-row row-between">
            <div>
              <div className="card-title">Riders and bystanders</div>
              <p className="meta">Save your blood group and allergies on your phone — no account needed.</p>
            </div>
            <Link to="/ice" className="btn btn-outline btn-sm">Open medical card</Link>
          </div>
          <div className="hairline-row row-between">
            <div>
              <div className="card-title">Hospitals and blood banks</div>
              <p className="meta">Get nearby crash alerts, see patient details once you accept, and mark when full.</p>
            </div>
            <Link to="/register-facility" className="btn btn-accept btn-sm">Add hospital</Link>
          </div>
          <div className="hairline-row row-between">
            <div>
              <div className="card-title">District coordinators</div>
              <p className="meta">Approve hospitals, help route busy cases, and review honest test results.</p>
            </div>
            <Link to="/login" className="btn btn-ink btn-sm">Sign in</Link>
          </div>
        </div>
      </Reveal>
    </div>
  );
}
