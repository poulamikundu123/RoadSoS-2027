import React, { useEffect, useRef } from 'react';
import { WarningCircle, X } from '@phosphor-icons/react';
import { useApp } from '../AppContext';

export default function CrashCountdownDialog() {
  const { crashCountdown, cancelCrashCountdown, confirmCrashNow } = useApp();
  const dialogRef = useRef(null);

  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;
    if (crashCountdown !== null) {
      if (!dlg.open) dlg.showModal();
    } else if (dlg.open) {
      dlg.returnValue = '';
      dlg.close();
    }
  }, [crashCountdown]);

  return (
    <dialog
      ref={dialogRef}
      className="rs-dialog"
      aria-labelledby="crash-countdown-title"
      onCancel={(e) => {
        e.preventDefault();
        cancelCrashCountdown();
      }}
    >
      <div className="stack">
        <div className="row">
          <WarningCircle size={22} weight="bold" color="#C81E2B" aria-hidden="true" />
          <h1 id="crash-countdown-title" className="section-title">
            Hard hit detected
          </h1>
        </div>
        <p className="lead">
          Preparing an SOS alert in{' '}
          <strong className="mono" style={{ color: 'var(--signal-red-text)', fontSize: 20 }}>
            {crashCountdown ?? 0}s
          </strong>
          . Tap cancel if you dropped your phone or hit a pothole.
        </p>
        <div className="row dialog-actions">
          <button type="button" className="btn btn-accept" autoFocus onClick={cancelCrashCountdown}>
            <X size={16} weight="bold" aria-hidden="true" />
            I am safe — cancel
          </button>
          <button type="button" className="btn btn-sos" onClick={confirmCrashNow}>
            Send SOS now
          </button>
        </div>
      </div>
    </dialog>
  );
}
