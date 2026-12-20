/** Thin fetch wrapper + auth token persistence + IndexedDB offline SOS queue. */

const TOKEN_KEY = 'roadsos_token';
const ICE_LOCAL_KEY = 'roadsos_guest_ice';
const OUTBOX_DB = 'roadsos-outbox-v2';

export function getStoredToken() {
  try {
    return localStorage.getItem(TOKEN_KEY) || '';
  } catch {
    return '';
  }
}

export function setStoredToken(token) {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    // ignore storage errors
  }
}

export function getLocalIceCard() {
  try {
    const raw = localStorage.getItem(ICE_LOCAL_KEY);
    if (!raw) return { blood_group: 'UNK', allergies: '', chronic_conditions: '', victim_name: '', reporter_phone: '', ice_contacts: [] };
    return JSON.parse(raw);
  } catch {
    return { blood_group: 'UNK', allergies: '', chronic_conditions: '', victim_name: '', reporter_phone: '', ice_contacts: [] };
  }
}

export function setLocalIceCard(card) {
  try {
    localStorage.setItem(ICE_LOCAL_KEY, JSON.stringify(card));
  } catch {
    // ignore
  }
}

export async function apiRequest(path, { method = 'GET', body, token } = {}) {
  const tok = token !== undefined ? token : getStoredToken();
  const headers = {};
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (tok) headers['Authorization'] = `Bearer ${tok}`;

  const res = await fetch(path, {
    method,
    headers,
    credentials: 'same-origin',
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });

  const text = await res.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = { raw: text };
  }

  if (!res.ok) {
    const msg =
      (data && (data.error || (Array.isArray(data.detail) ? data.detail[0]?.msg : data.detail))) ||
      `Request failed (${res.status})`;
    const err = new Error(msg);
    err.status = res.status;
    err.data = data;
    throw err;
  }
  return data;
}

function openOutbox() {
  return new Promise((resolve, reject) => {
    if (!window.indexedDB) return reject(new Error('IndexedDB unavailable'));
    const req = indexedDB.open(OUTBOX_DB, 1);
    req.onupgradeneeded = (e) => {
      const db = e.target.result;
      if (!db.objectStoreNames.contains('sos-queue')) {
        db.createObjectStore('sos-queue', { keyPath: 'id', autoIncrement: true });
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

export async function queueOfflineSOS(payload) {
  const db = await openOutbox();
  return new Promise((resolve, reject) => {
    const tx = db.transaction('sos-queue', 'readwrite');
    const req = tx.objectStore('sos-queue').add({
      payload,
      token: getStoredToken() || null,
      queued_at: new Date().toISOString(),
    });
    req.onsuccess = async () => {
      if ('serviceWorker' in navigator && 'SyncManager' in window) {
        try {
          const reg = await navigator.serviceWorker.ready;
          await reg.sync.register('sync-sos-v2');
        } catch {
          // fallback handled by online event listener
        }
      }
      resolve(req.result);
    };
    req.onerror = () => reject(req.error);
  });
}

export async function getQueuedSOSCount() {
  try {
    const db = await openOutbox();
    return await new Promise((resolve) => {
      const tx = db.transaction('sos-queue', 'readonly');
      const req = tx.objectStore('sos-queue').count();
      req.onsuccess = () => resolve(req.result || 0);
      req.onerror = () => resolve(0);
    });
  } catch {
    return 0;
  }
}

export async function flushOfflineSOSQueue() {
  try {
    const db = await openOutbox();
    const items = await new Promise((resolve) => {
      const tx = db.transaction('sos-queue', 'readonly');
      const req = tx.objectStore('sos-queue').getAll();
      req.onsuccess = () => resolve(req.result || []);
      req.onerror = () => resolve([]);
    });
    let flushed = 0;
    for (const item of items) {
      try {
        await apiRequest('/api/incidents', {
          method: 'POST',
          body: item.payload,
          token: item.token || '',
        });
        flushed += 1;
        await new Promise((done) => {
          const del = db.transaction('sos-queue', 'readwrite').objectStore('sos-queue').delete(item.id);
          del.onsuccess = done;
          del.onerror = done;
        });
      } catch (err) {
        if (err.status && err.status >= 400 && err.status < 500 && err.status !== 429) {
          await new Promise((done) => {
            const del = db.transaction('sos-queue', 'readwrite').objectStore('sos-queue').delete(item.id);
            del.onsuccess = done;
            del.onerror = done;
          });
        } else {
          break;
        }
      }
    }
    return flushed;
  } catch {
    return 0;
  }
}
