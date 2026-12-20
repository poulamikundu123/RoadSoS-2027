import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useApp } from '../AppContext';
import { apiRequest } from '../lib/api';

export default function LoginPage() {
  const { loginSuccess, showToast } = useApp();
  const navigate = useNavigate();
  const [mode, setMode] = useState('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [phone, setPhone] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setErrorMsg('');
    try {
      const path = mode === 'login' ? '/api/auth/login' : '/api/auth/register-citizen';
      const body =
        mode === 'login'
          ? { email, password }
          : { email, password, full_name: fullName, phone: phone || undefined };
      const res = await apiRequest(path, { method: 'POST', body });
      await loginSuccess(res);
      showToast(`Signed in as ${res.user.full_name}`, 'ok');
      if (res.user.role === 'admin') navigate('/admin');
      else if (res.user.role === 'facility') navigate('/facility');
      else navigate('/ice');
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="page-wrap" style={{ maxWidth: 460 }}>
      <div className="page-header">
        <h1 className="page-title">{mode === 'login' ? 'Sign in' : 'Create account'}</h1>
        <p className="lead">
          SOS alerts and first aid work without an account. Sign in to back up your medical card, or open a hospital or coordinator page.
        </p>
      </div>

      <div className="card stack">
        <div className="chip-group">
          <button
            type="button"
            className={`chip ${mode === 'login' ? 'selected' : ''}`}
            onClick={() => { setMode('login'); setErrorMsg(''); }}
          >
            Sign in
          </button>
          <button
            type="button"
            className={`chip ${mode === 'citizen' ? 'selected' : ''}`}
            onClick={() => { setMode('citizen'); setErrorMsg(''); }}
          >
            New rider account
          </button>
        </div>

        <form onSubmit={handleSubmit} className="stack">
          {mode === 'citizen' && (
            <>
              <div className="field">
                <label htmlFor="auth-name">Full name</label>
                <input
                  id="auth-name"
                  className="input"
                  required
                  minLength={2}
                  autoComplete="name"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="auth-phone">Phone (optional)</label>
                <input
                  id="auth-phone"
                  className="input mono"
                  type="tel"
                  autoComplete="tel"
                  placeholder="+91..."
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                />
              </div>
            </>
          )}

          <div className="field">
            <label htmlFor="auth-email">Email</label>
            <span id="auth-email-hint" className="field-hint">Example: you@example.com</span>
            <input
              id="auth-email"
              className="input"
              type="email"
              required
              autoComplete="email"
              aria-describedby="auth-email-hint"
              data-error="auth-email-error"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
            <div id="auth-email-error" className="field-error">
              Please enter a valid email address.
            </div>
          </div>

          <div className="field">
            <label htmlFor="auth-password">Password</label>
            {mode === 'citizen' && (
              <span id="auth-pw-hint" className="field-hint">At least 8 characters</span>
            )}
            <input
              id="auth-password"
              className="input"
              type="password"
              required
              minLength={mode === 'citizen' ? 8 : 1}
              autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
              aria-describedby={mode === 'citizen' ? 'auth-pw-hint' : undefined}
              data-error="auth-pw-error"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
            <div id="auth-pw-error" className="field-error">
              Please use at least 8 characters.
            </div>
          </div>

          {errorMsg && <div className="notice notice-red" role="alert">{errorMsg}</div>}

          <button type="submit" className="btn btn-ink btn-block" disabled={submitting}>
            {submitting ? 'Signing in...' : mode === 'login' ? 'Sign in' : 'Create account'}
          </button>
        </form>

        <p className="meta" style={{ fontSize: 13 }}>
          Hospital or blood bank? <Link to="/register-facility" style={{ textDecoration: 'underline' }}>Add your hospital</Link>.
        </p>
      </div>
    </div>
  );
}
