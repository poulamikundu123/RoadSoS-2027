import React from 'react';
import { createRoot } from 'react-dom/client';
import './styles/design-tokens.css';
import './styles/app.css';
import App from './App';

// Keep aria-invalid and dynamic aria-describedby error links synced with :user-invalid
function initAriaValidationSync() {
  const linkError = (el, shown) => {
    const errorId = el.dataset?.error;
    if (!errorId) return;
    const ids = (el.getAttribute('aria-describedby') || '')
      .split(/\s+/)
      .filter((id) => id && id !== errorId);
    if (shown) ids.push(errorId);
    if (ids.length) el.setAttribute('aria-describedby', ids.join(' '));
    else el.removeAttribute('aria-describedby');
  };
  const sync = (el) => {
    if (!el?.matches?.('input, select, textarea')) return;
    let invalid = false;
    try {
      invalid = el.matches(':user-invalid');
    } catch {
      invalid = !el.validity.valid;
    }
    el.setAttribute('aria-invalid', invalid ? 'true' : 'false');
    linkError(el, invalid);
  };
  document.addEventListener('blur', (e) => sync(e.target), true);
  document.addEventListener('input', (e) => {
    if (e.target?.hasAttribute?.('aria-invalid')) sync(e.target);
  });
  document.addEventListener('invalid', (e) => sync(e.target), true);
}

initAriaValidationSync();

if ('serviceWorker' in navigator && import.meta.env.PROD) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/service-worker.js').catch(() => {});
  });
}

createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
