import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import {
  apiRequest,
  flushOfflineSOSQueue,
  getLocalIceCard,
  getQueuedSOSCount,
  getStoredToken,
  setLocalIceCard,
  setStoredToken,
} from './lib/api';
import { DEFAULT_CRASH_CONFIG, detectCrashTrace } from './lib/crashDetector';
import { UI_STRINGS } from './lib/i18n';

const AppContext = createContext(null);

const ONE_HOUR_MS = 60 * 60 * 1000;
const SENSOR_CHECK_MS = 1800;
const REMINDER_POLL_MS = 30 * 1000;
const AUTO_TRIGGER_COOLDOWN_MS = 20 * 1000;

const LS_CRASH_ENABLED = 'roadsos_crash_enabled';
const LS_CRASH_PAUSED_AT = 'roadsos_crash_paused_at';
const LS_CRASH_SNOOZE_UNTIL = 'roadsos_crash_snooze_until';

function readLS(key) {
  try {
    return typeof window !== 'undefined' ? window.localStorage.getItem(key) : null;
  } catch {
    return null;
  }
}

function writeLS(key, val) {
  try {
    if (typeof window !== 'undefined') window.localStorage.setItem(key, val);
  } catch {
    // ignore storage errors in private mode
  }
}

function removeLS(key) {
  try {
    if (typeof window !== 'undefined') window.localStorage.removeItem(key);
  } catch {
    // ignore
  }
}

function hasMotionApi() {
  return typeof window !== 'undefined' && 'DeviceMotionEvent' in window;
}

function needsIosMotionPermission() {
  return hasMotionApi() && typeof DeviceMotionEvent.requestPermission === 'function';
}

export function AppProvider({ children }) {
  const [user, setUser] = useState(null);
  const [authReady, setAuthReady] = useState(false);
  const lang = 'en';
  const [isOnline, setIsOnline] = useState(typeof navigator !== 'undefined' ? navigator.onLine : true);
  const [queuedCount, setQueuedCount] = useState(0);
  const [iceCard, setIceCardState] = useState(getLocalIceCard);
  const [coords, setCoords] = useState({ lat: 20.2961, lng: 85.8245, source: 'default_placeholder' });
  const [sosModalOpen, setSosModalOpen] = useState(false);
  const [sosPrefill, setSosPrefill] = useState(null);
  const [toast, setToast] = useState(null);

  // Global crash detection state (ON by default across all pages)
  const [crashConfig, setCrashConfig] = useState(DEFAULT_CRASH_CONFIG);
  const [crashEnabled, setCrashEnabled] = useState(() => readLS(LS_CRASH_ENABLED) !== '0');
  const [iosMotionGranted, setIosMotionGranted] = useState(false);
  const [sensorStatus, setSensorStatus] = useState(() => {
    if (readLS(LS_CRASH_ENABLED) === '0') return 'paused';
    if (!hasMotionApi()) return 'unsupported';
    if (needsIosMotionPermission()) return 'needs_permission';
    return 'starting';
  });
  const [crashReminderDue, setCrashReminderDue] = useState(false);
  const [crashCountdown, setCrashCountdown] = useState(null);
  const [crashPrefill, setCrashPrefill] = useState(null);
  const [lastCrashResult, setLastCrashResult] = useState(null);

  const liveSamplesRef = useRef([]);
  const lastAutoTriggerRef = useRef(0);
  const reminderNotifiedRef = useRef(false);
  const crashPrefillRef = useRef(null);

  useEffect(() => {
    crashPrefillRef.current = crashPrefill;
  }, [crashPrefill]);

  const showToast = useCallback((message, tone = 'info') => {
    setToast({ message, tone, id: Date.now() });
    setTimeout(() => {
      setToast((prev) => (prev && Date.now() - prev.id >= 3800 ? null : prev));
    }, 4000);
  }, []);

  const saveIceCard = useCallback((next) => {
    setIceCardState(next);
    setLocalIceCard(next);
  }, []);

  const refreshMe = useCallback(async () => {
    const tok = getStoredToken();
    if (!tok) {
      setUser(null);
      setAuthReady(true);
      return null;
    }
    try {
      const me = await apiRequest('/api/auth/me');
      setUser(me);
      if (me.role === 'citizen') {
        try {
          const prof = await apiRequest('/api/citizen/profile');
          saveIceCard({
            blood_group: prof.blood_group || 'UNK',
            allergies: prof.allergies || '',
            chronic_conditions: prof.chronic_conditions || '',
            victim_name: me.full_name || '',
            reporter_phone: me.phone || '',
            ice_contacts: prof.ice_contacts || [],
          });
        } catch {
          // keep local copy if offline
        }
      }
      setAuthReady(true);
      return me;
    } catch {
      setStoredToken('');
      setUser(null);
      setAuthReady(true);
      return null;
    }
  }, [saveIceCard]);

  const loginSuccess = useCallback(
    async (authResponse) => {
      setStoredToken(authResponse.access_token);
      setUser(authResponse.user);
      if (authResponse.user?.role === 'citizen') {
        await refreshMe();
      }
    },
    [refreshMe]
  );

  const logout = useCallback(async () => {
    try {
      await apiRequest('/api/auth/logout', { method: 'POST' });
    } catch {
      // ignore
    }
    setStoredToken('');
    setUser(null);
    showToast('Signed out.', 'info');
  }, [showToast]);

  const requestGps = useCallback(() => {
    return new Promise((resolve) => {
      if (!navigator.geolocation) {
        resolve(coords);
        return;
      }
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          const next = {
            lat: Number(pos.coords.latitude.toFixed(5)),
            lng: Number(pos.coords.longitude.toFixed(5)),
            source: 'gps',
          };
          setCoords(next);
          resolve(next);
        },
        () => resolve(coords),
        { enableHighAccuracy: true, timeout: 6000, maximumAge: 15000 }
      );
    });
  }, [coords]);

  const openSOS = useCallback((prefill = null) => {
    setSosPrefill(prefill);
    setSosModalOpen(true);
  }, []);

  const closeSOS = useCallback(() => {
    setSosModalOpen(false);
    setSosPrefill(null);
  }, []);

  const startCrashCountdown = useCallback(
    (prefill) => {
      const nextPrefill = prefill || {
        source_channel: 'auto_crash',
        severity: 'CR',
        mechanism: '2W',
        flags: ['UNC'],
      };
      setCrashPrefill(nextPrefill);
      setCrashCountdown(crashConfig.cancel_countdown_seconds || 15);
      try {
        if (typeof navigator !== 'undefined' && typeof navigator.vibrate === 'function') {
          navigator.vibrate([250, 120, 250, 120, 400]);
        }
      } catch {
        // ignore vibration restrictions
      }
    },
    [crashConfig.cancel_countdown_seconds]
  );

  const cancelCrashCountdown = useCallback(() => {
    setCrashCountdown(null);
    setCrashPrefill(null);
    try {
      if (typeof navigator !== 'undefined' && typeof navigator.vibrate === 'function') {
        navigator.vibrate(0);
      }
    } catch {
      // ignore
    }
  }, []);

  const confirmCrashNow = useCallback(() => {
    const pre = crashPrefillRef.current || {
      source_channel: 'auto_crash',
      severity: 'CR',
      mechanism: '2W',
      flags: ['UNC'],
    };
    setCrashCountdown(null);
    setCrashPrefill(null);
    openSOS(pre);
  }, [openSOS]);

  // Global 15-second cancel countdown timer
  useEffect(() => {
    if (crashCountdown === null) return undefined;
    if (crashCountdown <= 0) {
      confirmCrashNow();
      return undefined;
    }
    const timer = setTimeout(() => {
      setCrashCountdown((c) => (c === null ? null : c - 1));
    }, 1000);
    return () => clearTimeout(timer);
  }, [crashCountdown, confirmCrashNow]);

  const enableCrashSensor = useCallback(
    async ({ fromUserGesture = false } = {}) => {
      removeLS(LS_CRASH_PAUSED_AT);
      removeLS(LS_CRASH_SNOOZE_UNTIL);
      writeLS(LS_CRASH_ENABLED, '1');
      setCrashReminderDue(false);
      reminderNotifiedRef.current = false;
      setCrashEnabled(true);
      liveSamplesRef.current = [];

      if (!hasMotionApi()) {
        setSensorStatus('unsupported');
        return;
      }

      if (needsIosMotionPermission()) {
        if (!fromUserGesture) {
          setSensorStatus('needs_permission');
          return;
        }
        try {
          const perm = await DeviceMotionEvent.requestPermission();
          if (perm !== 'granted') {
            setIosMotionGranted(false);
            setSensorStatus('permission_denied');
            showToast('Motion permission was blocked.', 'warn');
            return;
          }
          setIosMotionGranted(true);
          setSensorStatus('starting');
          showToast('Crash detection is now on.', 'ok');
        } catch {
          setSensorStatus('permission_denied');
          showToast('Could not ask for motion permission.', 'warn');
        }
        return;
      }

      setSensorStatus('starting');
      if (fromUserGesture) showToast('Crash detection is now on.', 'ok');
    },
    [showToast]
  );

  const disableCrashSensor = useCallback(() => {
    writeLS(LS_CRASH_ENABLED, '0');
    writeLS(LS_CRASH_PAUSED_AT, String(Date.now()));
    removeLS(LS_CRASH_SNOOZE_UNTIL);
    liveSamplesRef.current = [];
    setCrashEnabled(false);
    setSensorStatus('paused');
    setCrashReminderDue(false);
    reminderNotifiedRef.current = false;
    showToast('Crash detection paused. We will remind you after 1 hour.', 'info');
  }, [showToast]);

  const snoozeCrashReminder = useCallback(() => {
    writeLS(LS_CRASH_SNOOZE_UNTIL, String(Date.now() + ONE_HOUR_MS));
    setCrashReminderDue(false);
    reminderNotifiedRef.current = false;
    showToast('Okay — will remind you again in 1 hour.', 'info');
  }, [showToast]);

  const requestMotionPermission = useCallback(
    () => enableCrashSensor({ fromUserGesture: true }),
    [enableCrashSensor]
  );

  const userRole = user?.role || null;
  const isStaff = userRole === 'facility' || userRole === 'admin';

  // Fetch shared crash thresholds once (offline fallback stays active)
  useEffect(() => {
    apiRequest('/api/crash/config')
      .then((cfg) => {
        if (cfg && typeof cfg.impact_peak_g === 'number') setCrashConfig(cfg);
      })
      .catch(() => {
        // keep DEFAULT_CRASH_CONFIG offline
      });
  }, []);

  // Global devicemotion listener (active on EVERY rider page; OFF for hospital/admin desks)
  useEffect(() => {
    if (isStaff) {
      setCrashCountdown(null);
      setCrashPrefill(null);
      setCrashReminderDue(false);
      liveSamplesRef.current = [];
      setSensorStatus('paused');
      return undefined;
    }
    if (!crashEnabled) {
      setSensorStatus('paused');
      return undefined;
    }
    if (!hasMotionApi()) {
      setSensorStatus('unsupported');
      return undefined;
    }
    if (needsIosMotionPermission() && !iosMotionGranted) {
      setSensorStatus('needs_permission');
      return undefined;
    }

    let gotRealReading = false;
    setSensorStatus('starting');
    const checkTimer = setTimeout(() => {
      if (!gotRealReading) setSensorStatus('unsupported');
    }, SENSOR_CHECK_MS);

    const start = performance.now();
    const handler = (e) => {
      const acc = e.accelerationIncludingGravity;
      if (!acc) return;
      if (acc.x === null && acc.y === null && acc.z === null) return;

      if (!gotRealReading) {
        gotRealReading = true;
        clearTimeout(checkTimer);
        setSensorStatus('active');
      }

      const g = 9.80665;
      const sample = {
        t: (performance.now() - start) / 1000,
        ax: (acc.x || 0) / g,
        ay: (acc.y || 0) / g,
        az: (acc.z || 0) / g,
      };
      const arr = liveSamplesRef.current;
      arr.push(sample);
      if (arr.length > 250) arr.shift();

      if (
        arr.length >= 120 &&
        arr.length % 20 === 0 &&
        Date.now() - lastAutoTriggerRef.current > AUTO_TRIGGER_COOLDOWN_MS
      ) {
        const res = detectCrashTrace(arr, crashConfig);
        if (res.triggered) {
          lastAutoTriggerRef.current = Date.now();
          liveSamplesRef.current = [];
          setLastCrashResult({ label: 'Live phone sensor', expected: true, ...res });
          startCrashCountdown({
            source_channel: 'auto_crash',
            severity: 'CR',
            mechanism: '2W',
            flags: ['UNC'],
          });
        }
      }
    };

    window.addEventListener('devicemotion', handler);
    return () => {
      clearTimeout(checkTimer);
      window.removeEventListener('devicemotion', handler);
    };
  }, [isStaff, crashEnabled, iosMotionGranted, crashConfig, startCrashCountdown]);

  // 1-hour reminder checker whenever crash detection is paused (riders/guests only)
  useEffect(() => {
    if (isStaff || crashEnabled) {
      setCrashReminderDue(false);
      return undefined;
    }

    const checkReminder = () => {
      const now = Date.now();
      let pausedAt = Number(readLS(LS_CRASH_PAUSED_AT) || '0');
      if (!pausedAt) {
        pausedAt = now;
        writeLS(LS_CRASH_PAUSED_AT, String(pausedAt));
      }
      const snoozeUntil = Number(readLS(LS_CRASH_SNOOZE_UNTIL) || '0');
      const dueAt = snoozeUntil > 0 ? snoozeUntil : pausedAt + ONE_HOUR_MS;
      if (now >= dueAt) {
        setCrashReminderDue(true);
        if (!reminderNotifiedRef.current) {
          reminderNotifiedRef.current = true;
          try {
            if (typeof window !== 'undefined' && 'Notification' in window && Notification.permission === 'granted') {
              const n = new Notification('Crash detection is off', {
                body: 'It has been paused for over 1 hour. Open RoadSoS to turn it back on.',
              });
              n.onclick = () => {
                window.focus();
                n.close();
              };
            }
          } catch {
            // ignore notification errors on unsupported browsers
          }
        }
      }
    };

    checkReminder();
    const id = setInterval(checkReminder, REMINDER_POLL_MS);
    return () => clearInterval(id);
  }, [isStaff, crashEnabled]);

  useEffect(() => {
    refreshMe();
    getQueuedSOSCount().then(setQueuedCount);
    const onOnline = async () => {
      setIsOnline(true);
      const sent = await flushOfflineSOSQueue();
      const rem = await getQueuedSOSCount();
      setQueuedCount(rem);
      if (sent > 0) showToast(`Sent ${sent} saved offline alert(s).`, 'ok');
    };
    const onOffline = () => setIsOnline(false);
    window.addEventListener('online', onOnline);
    window.addEventListener('offline', onOffline);
    return () => {
      window.removeEventListener('online', onOnline);
      window.removeEventListener('offline', onOffline);
    };
  }, [refreshMe, showToast]);

  const t = UI_STRINGS.en;

  return (
    <AppContext.Provider
      value={{
        user,
        isStaff,
        authReady,
        lang,
        t,
        isOnline,
        queuedCount,
        setQueuedCount,
        iceCard,
        saveIceCard,
        coords,
        setCoords,
        requestGps,
        loginSuccess,
        logout,
        refreshMe,
        sosModalOpen,
        sosPrefill,
        openSOS,
        closeSOS,
        toast,
        showToast,
        crashConfig,
        crashEnabled,
        sensorStatus,
        crashReminderDue,
        crashCountdown,
        lastCrashResult,
        setLastCrashResult,
        enableCrashSensor,
        disableCrashSensor,
        requestMotionPermission,
        snoozeCrashReminder,
        startCrashCountdown,
        cancelCrashCountdown,
        confirmCrashNow,
      }}
    >
      {children}
    </AppContext.Provider>
  );
}

export function useApp() {
  return useContext(AppContext);
}
