import React from 'react';
import { Phone } from '@phosphor-icons/react';
import { useApp } from '../AppContext';
import { EMERGENCY_NUMBERS } from '../lib/i18n';

export default function DispatchStrip({ showAllNumbers = false }) {
  const { coords, isOnline } = useApp();
  const list = showAllNumbers ? EMERGENCY_NUMBERS : EMERGENCY_NUMBERS.slice(0, 3);

  return (
    <div className="dispatch-strip" aria-label="Emergency numbers and location status">
      <div className="kbd-group">
        {list.map((item) => (
          <a key={item.key} href={`tel:${item.num}`} className="kbd-dial">
            <Phone size={12} weight="bold" aria-hidden="true" />
            <kbd style={{ fontFamily: 'inherit', fontWeight: 600 }}>{item.num}</kbd>
            <span className="kbd-sub">{item.label}</span>
          </a>
        ))}
      </div>

      <div className="telemetry-meta">
        <span className={`live-dot ${isOnline ? '' : 'offline'}`} aria-hidden="true" />
        <span>
          {coords.source === 'gps' ? 'My location' : 'Map pin'} {coords.lat.toFixed(3)}, {coords.lng.toFixed(3)}
        </span>
      </div>
    </div>
  );
}
