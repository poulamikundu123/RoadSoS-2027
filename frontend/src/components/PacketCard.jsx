import React, { useState } from 'react';
import { ChatText, Check, Copy } from '@phosphor-icons/react';
import { useApp } from '../AppContext';

export default function PacketCard({ packet, septetCount, maxSeptets = 160, smsUri, truncatedFields = [] }) {
  const { t } = useApp();
  const [copied, setCopied] = useState(false);

  const pct = Math.min(100, Math.round((septetCount / maxSeptets) * 100));
  const fillClass = septetCount >= 150 ? 'full' : septetCount >= 120 ? 'warn' : '';
  const tagClass = septetCount >= 150 ? 'tag-red' : septetCount >= 120 ? 'tag-amber' : 'tag-green';

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(packet);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // ignore clipboard errors
    }
  };

  return (
    <div className="stack-sm">
      <div className="row-between">
        <span className="card-title" style={{ fontSize: 13.5 }}>{t.smsTitle}</span>
        <span className={`tag mono ${tagClass}`}>
          {septetCount} / {maxSeptets} chars
        </span>
      </div>

      <div className="ruler-track" aria-label={`Text length ${septetCount} of ${maxSeptets} characters`}>
        <div className={`ruler-fill ${fillClass}`} style={{ width: `${pct}%` }} />
      </div>

      <p className="meta" style={{ fontSize: 12 }}>
        Tap <strong>Open SMS app</strong> to send this over regular mobile signal, even without internet.
      </p>

      <details style={{ fontSize: 12 }}>
        <summary style={{ cursor: 'pointer', color: 'var(--ink-muted)', fontWeight: 500 }}>
          View exact text message
        </summary>
        <div className="packet-box" data-testid="sms-packet" style={{ marginTop: 8 }}>
          {packet}
        </div>
      </details>

      {truncatedFields.length > 0 && (
        <p className="meta" style={{ fontSize: 12 }}>
          Shortened {truncatedFields.join(', ')} so it fits in 1 text message.
        </p>
      )}

      <div className="row">
        <a href={smsUri} className="btn btn-sos">
          <ChatText size={16} weight="bold" aria-hidden="true" />
          {t.smsSendBtn}
        </a>
        <button type="button" className="btn btn-outline" onClick={handleCopy}>
          {copied ? <Check size={16} weight="bold" aria-hidden="true" /> : <Copy size={16} weight="bold" aria-hidden="true" />}
          {copied ? t.smsCopied : t.smsCopyBtn}
        </button>
      </div>
    </div>
  );
}
