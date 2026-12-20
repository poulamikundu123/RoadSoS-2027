import React, { useEffect, useMemo, useState } from 'react';
import { DeviceMobile, Play, Pulse } from '@phosphor-icons/react';
import { useApp } from '../AppContext';
import { apiRequest } from '../lib/api';
import { detectCrashTrace } from '../lib/crashDetector';
import { SCENARIO_INFO } from '../lib/labels';

function WaveformChart({ samples, thresholdG }) {
  const { pathD, maxG, thresholdY } = useMemo(() => {
    if (!samples || samples.length === 0) return { pathD: '', maxG: 8, thresholdY: 50 };
    const mags = samples.map((s) => Math.sqrt(s.ax * s.ax + s.ay * s.ay + s.az * s.az));
    const localMax = Math.max(thresholdG + 2, ...mags);
    const w = 480;
    const h = 96;
    const pts = mags.map((m, i) => {
      const x = (i / Math.max(1, mags.length - 1)) * w;
      const y = h - 8 - (m / localMax) * (h - 16);
      return `${i === 0 ? 'M' : 'L'}${x.toFixed(1)},${y.toFixed(1)}`;
    });
    const ty = h - 8 - (thresholdG / localMax) * (h - 16);
    return { pathD: pts.join(' '), maxG: localMax, thresholdY: ty };
  }, [samples, thresholdG]);

  return (
    <svg
      viewBox="0 0 480 96"
      role="img"
      aria-label={`Impact force trace peaking at ${maxG.toFixed(1)}g`}
      style={{
        width: '100%',
        height: 98,
        borderRadius: 6,
        background: '#FAFAF8',
        border: '1px solid #E5E4DF',
        display: 'block',
      }}
    >
      <line
        x1="0"
        y1={thresholdY}
        x2="480"
        y2={thresholdY}
        stroke="#C81E2B"
        strokeWidth="1"
        strokeDasharray="4 4"
      />
      <text
        x="8"
        y={Math.max(12, thresholdY - 4)}
        fill="#8F1620"
        fontSize="10"
        fontFamily="IBM Plex Sans, system-ui, sans-serif"
      >
        Crash alert line ({thresholdG}g)
      </text>
      {pathD && <path d={pathD} fill="none" stroke="#141517" strokeWidth="1.8" />}
    </svg>
  );
}

export default function CrashMonitor() {
  const {
    crashConfig,
    crashEnabled,
    sensorStatus,
    enableCrashSensor,
    disableCrashSensor,
    requestMotionPermission,
    startCrashCountdown,
    lastCrashResult,
    setLastCrashResult,
  } = useApp();

  const [traces, setTraces] = useState([]);
  const [selectedId, setSelectedId] = useState('impact_2w');

  useEffect(() => {
    apiRequest('/api/crash/replay-traces')
      .then((d) => setTraces(d?.traces || []))
      .catch(() => setTraces([]));
  }, []);

  const cfg = crashConfig;
  const activeTrace = traces.find((t) => t.id === selectedId) || null;

  const handlePlayReplay = () => {
    if (!activeTrace) return;
    const res = detectCrashTrace(activeTrace.samples, cfg);
    setLastCrashResult({ label: activeTrace.label, expected: activeTrace.expected_crash, ...res });
    if (res.triggered) {
      startCrashCountdown({
        source_channel: 'auto_crash',
        severity: 'CR',
        mechanism: selectedId === 'rollover_4w' ? '4W' : '2W',
        flags: ['UNC'],
      });
    }
  };

  const statusMeta = (() => {
    switch (sensorStatus) {
      case 'active':
        return {
          tagClass: 'tag-green',
          tagLabel: 'Watching live',
          note: 'Stays active across every page while this app stays open.',
          btnLabel: 'Turn off',
          btnClass: 'btn-outline',
          onClick: disableCrashSensor,
        };
      case 'starting':
        return {
          tagClass: '',
          tagLabel: 'Checking...',
          note: 'Checking if this device has a motion sensor.',
          btnLabel: 'Turn off',
          btnClass: 'btn-outline',
          onClick: disableCrashSensor,
        };
      case 'needs_permission':
        return {
          tagClass: 'tag-amber',
          tagLabel: 'Tap to allow',
          note: 'iPhone needs one tap to turn on automatic crash alerts.',
          btnLabel: 'Allow sensor',
          btnClass: 'btn-ink',
          onClick: requestMotionPermission,
        };
      case 'permission_denied':
        return {
          tagClass: 'tag-red',
          tagLabel: 'Blocked',
          note: 'Motion access was denied. Tap to allow again or check browser settings.',
          btnLabel: 'Try again',
          btnClass: 'btn-ink',
          onClick: requestMotionPermission,
        };
      case 'unsupported':
        return {
          tagClass: '',
          tagLabel: 'No phone sensor',
          note: 'No motion sensor found on this device. Works automatically on phones over HTTPS.',
          btnLabel: crashEnabled ? 'Turn off' : 'Turn on',
          btnClass: 'btn-outline',
          onClick: crashEnabled ? disableCrashSensor : () => enableCrashSensor({ fromUserGesture: true }),
        };
      default:
        return {
          tagClass: 'tag-amber',
          tagLabel: 'Paused',
          note: 'Crash detection is off. We will remind you after 1 hour.',
          btnLabel: 'Turn on',
          btnClass: 'btn-accept',
          onClick: () => enableCrashSensor({ fromUserGesture: true }),
        };
    }
  })();

  return (
    <div className="window-card">
      <div className="window-bar">
        <div className="window-dots" aria-hidden="true">
          <span />
          <span />
          <span />
        </div>
        <div className="window-title">Auto crash alert · {cfg.cancel_countdown_seconds}s to cancel</div>
        <Pulse size={15} weight="bold" color="#63656B" aria-hidden="true" />
      </div>

      <div className="window-body stack-sm">
        <div className="row-between" style={{ gap: 8 }}>
          <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
            <h2 className="card-title">Automatic crash detection</h2>
            <span className={`tag ${statusMeta.tagClass}`}>{statusMeta.tagLabel}</span>
          </div>
          <button
            type="button"
            className={`btn btn-sm ${statusMeta.btnClass}`}
            onClick={statusMeta.onClick}
          >
            <DeviceMobile size={14} weight="bold" aria-hidden="true" />
            {statusMeta.btnLabel}
          </button>
        </div>

        <p className="meta" style={{ fontSize: 12.5 }}>
          {statusMeta.note}
        </p>

        {traces.length > 0 && (
          <>
            <div className="chip-group" role="group" aria-label="Sample situations">
              {traces.map((tr) => {
                const friendly = SCENARIO_INFO[tr.id];
                return (
                  <button
                    key={tr.id}
                    type="button"
                    className={`chip ${selectedId === tr.id ? 'selected' : ''}`}
                    style={{ minHeight: 34, padding: '5px 11px', fontSize: 12.5 }}
                    onClick={() => {
                      setSelectedId(tr.id);
                      setLastCrashResult(null);
                    }}
                  >
                    {friendly ? friendly.label : tr.label.replace(' (Known Edge Case)', '')}
                  </button>
                );
              })}
            </div>

            {activeTrace && (
              <>
                <WaveformChart samples={activeTrace.samples} thresholdG={cfg.impact_peak_g} />
                <div className="row-between" style={{ gap: 10 }}>
                  <span className="meta" style={{ fontSize: 12.5, flex: '1 1 200px' }}>
                    {SCENARIO_INFO[activeTrace.id]?.desc || activeTrace.note}
                  </span>
                  <button type="button" className="btn btn-ink btn-sm" onClick={handlePlayReplay}>
                    <Play size={13} weight="bold" aria-hidden="true" />
                    Try this scenario
                  </button>
                </div>
              </>
            )}
          </>
        )}

        {lastCrashResult && (
          <div className={`notice ${lastCrashResult.triggered ? 'notice-red' : 'notice-green'}`}>
            <div className="row-between">
              <strong style={{ fontSize: 12.5 }}>
                {lastCrashResult.triggered ? 'Warning started — you have 15s to cancel' : 'No alert — looked like normal riding'}
              </strong>
              <span className="meta mono" style={{ fontSize: 11 }}>
                Force: {lastCrashResult.peak_g}g
              </span>
            </div>
            <div style={{ fontSize: 12, marginTop: 4 }}>
              {lastCrashResult.triggered
                ? 'Felt a strong hit followed by stillness or tilt.'
                : 'Ignored so you do not get false alarms on rough roads.'}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
