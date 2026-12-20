import React, { useRef } from 'react';
import { Link, NavLink, useNavigate } from 'react-router-dom';
import {
  ChartBar,
  DotsThree,
  FirstAidKit,
  Hospital,
  IdentificationCard,
  PlusSquare,
  ShieldCheck,
  SignIn,
  SignOut,
  WarningOctagon,
  X,
} from '@phosphor-icons/react';
import { useApp } from '../AppContext';
import { formatRole } from '../lib/labels';

export function StatusBanners() {
  const {
    t,
    isStaff,
    isOnline,
    queuedCount,
    crashReminderDue,
    enableCrashSensor,
    snoozeCrashReminder,
  } = useApp();

  const showReminder = !isStaff && crashReminderDue;
  const showQueued = !isStaff && queuedCount > 0;
  if (isOnline && !showQueued && !showReminder) return null;

  return (
    <div className="status-banners">
      {!isOnline && (
        <div className="offline-bar" role="status">
          {isStaff
            ? 'No internet — showing last loaded data.'
            : `${t.offlineBanner}${showQueued ? ` (${queuedCount} saved to send later)` : ''}`}
        </div>
      )}
      {isOnline && showQueued && (
        <div className="offline-bar queued" role="status">
          {queuedCount} saved alert(s) waiting to send
        </div>
      )}
      {showReminder && (
        <div className="reminder-bar" role="status">
          <span>Crash detection has been off for over 1 hour.</span>
          <div className="row" style={{ gap: 8 }}>
            <button
              type="button"
              className="btn btn-accept btn-sm"
              onClick={() => enableCrashSensor({ fromUserGesture: true })}
            >
              Turn back on
            </button>
            <button type="button" className="btn btn-outline btn-sm" onClick={snoozeCrashReminder}>
              Remind in 1 hr
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

export default function Navbar() {
  const {
    user,
    isStaff,
    t,
    logout,
    isOnline,
    sensorStatus,
    requestMotionPermission,
  } = useApp();
  const moreDialogRef = useRef(null);
  const navigate = useNavigate();

  const openMore = () => {
    const dlg = moreDialogRef.current;
    if (dlg && !dlg.open) dlg.showModal();
  };

  const closeMore = () => {
    const dlg = moreDialogRef.current;
    if (dlg && dlg.open) {
      dlg.returnValue = '';
      dlg.close();
    }
  };

  const handleLogout = async () => {
    closeMore();
    await logout();
    navigate('/');
  };

  const role = user?.role || null;
  const brandTo = role === 'facility' ? '/facility' : role === 'admin' ? '/admin' : '/';

  const sectionLabel = role === 'facility' ? 'Hospital' : role === 'admin' ? 'Coordinator' : 'Help';

  const navLinks =
    role === 'facility'
      ? [
          { to: '/facility', label: t.nav.facility, shortLabel: 'Inbox', icon: PlusSquare },
          { to: '/map', label: t.nav.map, shortLabel: 'Hospitals', icon: Hospital },
        ]
      : role === 'admin'
      ? [
          { to: '/admin', label: 'Overview', shortLabel: 'Overview', icon: ShieldCheck },
          { to: '/map', label: t.nav.map, shortLabel: 'Hospitals', icon: Hospital },
          { to: '/benchmarks', label: t.nav.benchmarks, shortLabel: 'Results', icon: ChartBar },
        ]
      : [
          { to: '/', label: t.nav.home, shortLabel: t.nav.home, icon: WarningOctagon, end: true },
          { to: '/map', label: t.nav.map, shortLabel: t.nav.map, icon: Hospital },
          { to: '/triage', label: t.nav.triage, shortLabel: t.nav.triage, icon: FirstAidKit },
          { to: '/ice', label: t.nav.ice, shortLabel: t.nav.ice, icon: IdentificationCard },
        ];

  const mobileColumnCount = navLinks.length + 1;

  return (
    <>
      {/* Desktop Sticky Left Rail (>= 960px) */}
      <aside className="side-rail" aria-label="Primary navigation">
        <Link to={brandTo} className="brand-link">
          <span className="brand-square" aria-hidden="true">
            <FirstAidKit size={15} weight="fill" />
          </span>
          <span>RoadSoS</span>
        </Link>

        <nav className="rail-nav">
          <div className="rail-section-label">{sectionLabel}</div>
          {navLinks.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) => `rail-link ${isActive ? 'active' : ''}`}
              >
                <Icon size={17} weight="bold" aria-hidden="true" />
                <span>{item.label}</span>
              </NavLink>
            );
          })}
        </nav>

        <div className="rail-footer">
          <div className="stack-sm" style={{ gap: 6 }}>
            <div className="telemetry-meta">
              <span className={`live-dot ${isOnline ? '' : 'offline'}`} aria-hidden="true" />
              <span>{isOnline ? 'Online' : 'Offline'}</span>
            </div>
            {!isStaff && sensorStatus === 'active' && (
              <div className="telemetry-meta">
                <span className="live-dot" aria-hidden="true" />
                <span>Crash alert: On</span>
              </div>
            )}
            {!isStaff && sensorStatus === 'paused' && (
              <div className="telemetry-meta">
                <span className="live-dot paused" aria-hidden="true" />
                <span>Crash alert: Off</span>
              </div>
            )}
            {!isStaff && sensorStatus === 'needs_permission' && (
              <button type="button" className="btn btn-outline btn-sm btn-block" onClick={requestMotionPermission}>
                Allow crash sensor
              </button>
            )}
          </div>

          {user ? (
            <div className="stack-sm">
              <span className="tag tag-ink" style={{ alignSelf: 'flex-start' }}>{formatRole(user.role)}</span>
              <button type="button" className="btn btn-quiet btn-sm btn-block" onClick={handleLogout}>
                <SignOut size={15} weight="bold" aria-hidden="true" />
                {t.nav.logout}
              </button>
            </div>
          ) : (
            <div className="stack-sm">
              <Link to="/login" className="btn btn-ink btn-sm btn-block">
                <SignIn size={15} weight="bold" aria-hidden="true" />
                {t.nav.login}
              </Link>
              <Link to="/register-facility" className="btn btn-outline btn-sm btn-block">
                <PlusSquare size={15} weight="bold" aria-hidden="true" />
                {t.nav.registerFacility}
              </Link>
            </div>
          )}
        </div>
      </aside>

      {/* Mobile Slim Top Header (< 960px) */}
      <header className="mobile-topbar">
        <Link to={brandTo} className="brand-link">
          <span className="brand-square" aria-hidden="true">
            <FirstAidKit size={15} weight="fill" />
          </span>
          <span>RoadSoS</span>
        </Link>

        <div className="row" style={{ gap: 10 }}>
          {!isStaff && sensorStatus === 'active' && (
            <div className="telemetry-meta">
              <span className="live-dot" aria-hidden="true" />
              <span>Alert on</span>
            </div>
          )}
          {!isStaff && sensorStatus === 'paused' && (
            <div className="telemetry-meta">
              <span className="live-dot paused" aria-hidden="true" />
              <span>Alert off</span>
            </div>
          )}
          {!isStaff && sensorStatus === 'needs_permission' && (
            <button
              type="button"
              className="btn btn-outline btn-sm"
              style={{ minHeight: 30, padding: '2px 8px', fontSize: 11 }}
              onClick={requestMotionPermission}
            >
              Allow sensor
            </button>
          )}
          {isStaff && (
            <span className="tag tag-ink">{formatRole(role)}</span>
          )}
          <div className="telemetry-meta">
            <span className={`live-dot ${isOnline ? '' : 'offline'}`} aria-hidden="true" />
            <span>{isOnline ? 'Online' : 'Offline'}</span>
          </div>
        </div>
      </header>

      {/* Mobile Sticky Bottom Thumb Nav (< 960px) */}
      <nav
        className="bottom-nav"
        aria-label="Bottom navigation"
        style={{ gridTemplateColumns: `repeat(${mobileColumnCount}, minmax(0, 1fr))` }}
      >
        {navLinks.map((item) => {
          const Icon = item.icon;
          const isHome = item.to === '/';
          return (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              className={({ isActive }) => `bottom-tab ${isHome ? 'sos-tab' : ''} ${isActive ? 'active' : ''}`}
            >
              <Icon size={21} weight={isHome ? 'fill' : 'bold'} aria-hidden="true" />
              <span>{item.shortLabel}</span>
            </NavLink>
          );
        })}

        {isStaff ? (
          <button type="button" className="bottom-tab" onClick={handleLogout} aria-label="Sign out">
            <SignOut size={21} weight="bold" aria-hidden="true" />
            <span>{t.nav.logout}</span>
          </button>
        ) : (
          <button type="button" className="bottom-tab" onClick={openMore} aria-label="Open more menu">
            <DotsThree size={24} weight="bold" aria-hidden="true" />
            <span>{t.nav.more}</span>
          </button>
        )}
      </nav>

      {/* Mobile More Menu Dialog (guests and riders only) */}
      {!isStaff && (
        <dialog
          ref={moreDialogRef}
          className="rs-dialog"
          aria-labelledby="more-menu-title"
          onClose={() => {
            if (moreDialogRef.current) moreDialogRef.current.returnValue = '';
          }}
        >
          <div className="stack">
            <div className="row-between">
              <h1 id="more-menu-title" className="section-title">Account</h1>
              <button type="button" className="btn btn-quiet btn-sm" onClick={closeMore} aria-label="Close menu">
                <X size={16} weight="bold" aria-hidden="true" />
              </button>
            </div>
            <div className="stack-sm">
              {user ? (
                <button type="button" className="btn btn-ink btn-block" onClick={handleLogout}>
                  <SignOut size={16} weight="bold" aria-hidden="true" />
                  {t.nav.logout} ({formatRole(user.role)})
                </button>
              ) : (
                <>
                  <Link to="/register-facility" className="btn btn-outline btn-block" onClick={closeMore}>
                    <PlusSquare size={16} weight="bold" aria-hidden="true" />
                    {t.nav.registerFacility}
                  </Link>
                  <Link to="/login" className="btn btn-ink btn-block" onClick={closeMore}>
                    <SignIn size={16} weight="bold" aria-hidden="true" />
                    {t.nav.login}
                  </Link>
                </>
              )}
            </div>
          </div>
        </dialog>
      )}
    </>
  );
}
