import React from 'react';
import { BrowserRouter, Link, Navigate, Route, Routes } from 'react-router-dom';
import { AppProvider, useApp } from './AppContext';
import Navbar, { StatusBanners } from './components/Navbar';
import SOSModal from './components/SOSModal';
import CrashCountdownDialog from './components/CrashCountdownDialog';
import Home from './pages/Home';
import MapPage from './pages/MapPage';
import TriagePage from './pages/TriagePage';
import IceCardPage from './pages/IceCardPage';
import BenchmarksPage from './pages/BenchmarksPage';
import LoginPage from './pages/LoginPage';
import RegisterFacilityPage from './pages/RegisterFacilityPage';
import FacilityDesk from './pages/FacilityDesk';
import AdminConsole from './pages/AdminConsole';
import { formatRole } from './lib/labels';

function RiderOnlyRoute({ children }) {
  const { user, authReady } = useApp();
  if (!authReady) {
    return (
      <div className="page-wrap">
        <div className="card-recessed">Loading...</div>
      </div>
    );
  }
  if (user?.role === 'facility') return <Navigate to="/facility" replace />;
  if (user?.role === 'admin') return <Navigate to="/admin" replace />;
  return children;
}

function RoleGate({ role, children }) {
  const { user, authReady } = useApp();
  if (!authReady) {
    return (
      <div className="page-wrap">
        <div className="card-recessed">Loading...</div>
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;
  if (user.role !== role) {
    return (
      <div className="page-wrap">
        <div className="notice notice-red stack-sm">
          <strong>Only {formatRole(role).toLowerCase()} accounts can open this page.</strong>
          <div style={{ fontSize: 13 }}>
            You are signed in as {formatRole(user.role)}.
          </div>
          <Link to="/" className="btn btn-ink btn-sm" style={{ alignSelf: 'flex-start' }}>
            Go back home
          </Link>
        </div>
      </div>
    );
  }
  return children;
}

function ToastBar() {
  const { toast } = useApp();
  if (!toast) return null;
  const toneClass =
    toast.tone === 'ok'
      ? 'toast-ok'
      : toast.tone === 'danger'
      ? 'toast-danger'
      : toast.tone === 'warn'
      ? 'toast-warn'
      : 'toast-info';
  return (
    <div role="status" aria-live="polite" className={`toast-bar ${toneClass}`}>
      {toast.message}
    </div>
  );
}

function AppShell() {
  const { user, isStaff } = useApp();
  const role = user?.role || null;

  return (
    <div className="app-shell">
      <Navbar />
      <div className="workspace">
        <StatusBanners />
        <main className="main-content">
          <Routes>
            <Route
              path="/"
              element={
                <RiderOnlyRoute>
                  <Home />
                </RiderOnlyRoute>
              }
            />
            <Route path="/map" element={<MapPage />} />
            <Route
              path="/triage"
              element={
                <RiderOnlyRoute>
                  <TriagePage />
                </RiderOnlyRoute>
              }
            />
            <Route
              path="/ice"
              element={
                <RiderOnlyRoute>
                  <IceCardPage />
                </RiderOnlyRoute>
              }
            />
            <Route
              path="/benchmarks"
              element={
                <RoleGate role="admin">
                  <BenchmarksPage />
                </RoleGate>
              }
            />
            <Route path="/login" element={<LoginPage />} />
            <Route path="/register-facility" element={<RegisterFacilityPage />} />
            <Route
              path="/facility"
              element={
                <RoleGate role="facility">
                  <FacilityDesk />
                </RoleGate>
              }
            />
            <Route
              path="/admin"
              element={
                <RoleGate role="admin">
                  <AdminConsole />
                </RoleGate>
              }
            />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </main>

        <footer className="site-footer">
          <div className="row-between footer-inner">
            <span className="mono" style={{ fontWeight: 600, color: 'var(--ink)' }}>
              RoadSoS
            </span>
            <div className="row" style={{ gap: 16 }}>
              {role === 'facility' ? (
                <>
                  <Link to="/facility">Hospital inbox</Link>
                  <Link to="/map">Hospitals</Link>
                  <a href="tel:108" className="mono">108</a>
                  <a href="tel:112" className="mono">112</a>
                </>
              ) : role === 'admin' ? (
                <>
                  <Link to="/admin">Overview</Link>
                  <Link to="/map">Hospitals</Link>
                  <Link to="/benchmarks">Test results</Link>
                </>
              ) : (
                <>
                  <Link to="/triage">First aid</Link>
                  <Link to="/map">Hospitals</Link>
                  <a href="tel:108" className="mono">108</a>
                  <a href="tel:112" className="mono">112</a>
                </>
              )}
            </div>
          </div>
        </footer>
      </div>
      {!isStaff && <SOSModal />}
      {!isStaff && <CrashCountdownDialog />}
      <ToastBar />
    </div>
  );
}

export default function App() {
  return (
    <AppProvider>
      <BrowserRouter>
        <AppShell />
      </BrowserRouter>
    </AppProvider>
  );
}
