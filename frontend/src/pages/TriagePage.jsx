import React, { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { PaperPlaneTilt, Phone, Prohibit, SpeakerHigh, SpeakerSlash } from '@phosphor-icons/react';
import { useApp } from '../AppContext';
import DispatchStrip from '../components/DispatchStrip';
import { apiRequest } from '../lib/api';

const QUICK_FLAGS = ['FIR', 'NBR', 'UNC', 'BLD', 'SPN', 'TRP', 'CHD', 'BRN', 'FRC'];

export default function TriagePage() {
  const { t, openSOS } = useApp();
  const [searchParams] = useSearchParams();
  const [protocols, setProtocols] = useState(null);
  const [mechanism, setMechanism] = useState(() => searchParams.get('mech') || '2W');
  const [flags, setFlags] = useState(() => {
    const pre = searchParams.get('flag');
    return pre && QUICK_FLAGS.includes(pre) ? [pre] : ['UNC', 'BLD'];
  });
  const [victimCount, setVictimCount] = useState(1);
  const [ttsNote, setTtsNote] = useState('');
  const [speaking, setSpeaking] = useState(false);

  useEffect(() => {
    apiRequest('/api/triage/protocols?lang=en')
      .then((d) => setProtocols(d))
      .catch(() => setProtocols(null));
  }, []);

  const toggleFlag = (code) => {
    setFlags((prev) => (prev.includes(code) ? prev.filter((x) => x !== code) : [...prev, code]));
  };

  const severity = (() => {
    const crit = ['UNC', 'NBR', 'BLD', 'SPN', 'TRP', 'FIR', 'CHD'];
    if (victimCount >= 2 || flags.some((f) => crit.includes(f))) return 'CR';
    if (flags.includes('BRN') || flags.includes('FRC')) return 'MD';
    return 'MN';
  })();

  const selectedCards = (() => {
    if (!protocols?.cards) return [];
    const byFlag = Object.fromEntries(protocols.cards.map((c) => [c.flag_code, c]));
    const order = ['FIR', 'NBR', 'UNC', 'BLD', 'SPN', 'TRP', 'CHD', 'BRN', 'FRC'];
    const out = order.filter((code) => flags.includes(code) && byFlag[code]).map((c) => byFlag[c]);
    if (mechanism === '2W' && !flags.includes('SPN') && byFlag.HELMET_2W) {
      out.push(byFlag.HELMET_2W);
    }
    if (!out.length && byFlag.GENERAL_MINOR) out.push(byFlag.GENERAL_MINOR);
    return out;
  })();

  const speakCard = (card) => {
    setTtsNote('');
    if (!('speechSynthesis' in window)) {
      setTtsNote("Read-aloud isn't supported on this device.");
      return;
    }
    if (window.speechSynthesis.speaking) {
      window.speechSynthesis.cancel();
      setSpeaking(false);
      return;
    }
    const text = `${card.title}. ${card.steps.join('. ')}. ${protocols?.ui_labels?.do_not || 'DO NOT'}: ${card.do_not}`;
    const utt = new SpeechSynthesisUtterance(text);
    utt.lang = 'en-IN';
    utt.rate = 0.95;
    utt.onend = () => setSpeaking(false);
    utt.onerror = () => setSpeaking(false);
    setSpeaking(true);
    window.speechSynthesis.speak(utt);
  };

  return (
    <div className="page-wrap">
      <DispatchStrip />

      <div className="page-header">
        <div className="row-between">
          <div className="stack-sm" style={{ gap: 4 }}>
            <h1 className="page-title">First-aid steps</h1>
            <p className="lead">
              {protocols?.ui_labels?.scene_check || 'Check for traffic, fire, or fuel leaks before approaching.'}
            </p>
          </div>
          <a href="tel:108" className="btn btn-sos">
            <Phone size={15} weight="bold" aria-hidden="true" />
            Call 108
          </a>
        </div>
      </div>

      <div className="stack">
        <div className="card stack">
          <div className="row-between">
            <div className="stack-sm" style={{ gap: 6 }}>
              <span className="micro">Vehicle involved</span>
              <div className="chip-group">
                {Object.entries(t.mechLabels).map(([k, label]) => (
                  <button
                    key={k}
                    type="button"
                    className={`chip ${mechanism === k ? 'selected' : ''}`}
                    onClick={() => setMechanism(k)}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </div>
            <div className="field" style={{ width: 132 }}>
              <label htmlFor="triage-victims">How many hurt?</label>
              <input
                id="triage-victims"
                type="number"
                min={1}
                max={20}
                className="input mono"
                style={{ minHeight: 40 }}
                value={victimCount}
                onChange={(e) => setVictimCount(Math.max(1, Number(e.target.value) || 1))}
              />
            </div>
          </div>

          <div className="stack-sm" style={{ gap: 6 }}>
            <span className="micro">Tap signs you see</span>
            <div className="chip-group">
              {QUICK_FLAGS.map((code) => {
                const active = flags.includes(code);
                return (
                  <button
                    key={code}
                    type="button"
                    className={`chip ${active ? 'selected-red' : ''}`}
                    aria-pressed={active}
                    onClick={() => toggleFlag(code)}
                  >
                    {t.flagLabels[code]}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="row-between">
            <span className={`tag ${severity === 'CR' ? 'tag-red' : severity === 'MD' ? 'tag-amber' : 'tag-green'}`}>
              Priority: {t.sevLabels[severity]}
            </span>
            <button
              type="button"
              className="btn btn-ink btn-sm"
              onClick={() => openSOS({ mechanism, flags, source_channel: 'app_sos' })}
            >
              <PaperPlaneTilt size={14} weight="bold" aria-hidden="true" />
              Send in an SOS text
            </button>
          </div>
        </div>

        {ttsNote && <div className="notice notice-amber">{ttsNote}</div>}

        {protocols ? (
          <div className="grid-2">
            {selectedCards.map((card) => (
              <article key={card.id} className="card stack">
                <div className="row-between">
                  <h2 className="section-title">{card.title}</h2>
                  <button type="button" className="btn btn-quiet btn-sm" onClick={() => speakCard(card)}>
                    {speaking ? <SpeakerSlash size={15} weight="bold" aria-hidden="true" /> : <SpeakerHigh size={15} weight="bold" aria-hidden="true" />}
                    {speaking ? 'Stop' : 'Read'}
                  </button>
                </div>
                <ol style={{ margin: 0, paddingLeft: 20, display: 'flex', flexDirection: 'column', gap: 8 }}>
                  {card.steps.map((step, idx) => (
                    <li key={idx} style={{ fontSize: 15, lineHeight: 1.55 }}>
                      {step}
                    </li>
                  ))}
                </ol>
                <div className="notice notice-red row" style={{ alignItems: 'flex-start', gap: 8 }}>
                  <Prohibit size={17} weight="bold" style={{ flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
                  <div>
                    <strong>{protocols.ui_labels?.do_not || 'DO NOT'}:</strong> {card.do_not}
                  </div>
                </div>
                <p className="meta" style={{ fontWeight: 600, color: 'var(--ink)' }}>
                  {card.call_note}
                </p>
              </article>
            ))}
          </div>
        ) : (
          <div className="card-recessed">Loading offline first-aid cards...</div>
        )}

        {protocols && (
          <div className="card-recessed stack-sm" style={{ fontSize: 12 }}>
            <div><strong>Note:</strong> {protocols.disclaimer}</div>
            <div className="meta">References: {(protocols.sources || []).join(' · ')}</div>
          </div>
        )}
      </div>
    </div>
  );
}
