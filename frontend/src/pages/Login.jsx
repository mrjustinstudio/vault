import { useState } from 'react';
import { api } from '../api.js';
import { t } from '../i18n.js';

export default function Login({ onDone }) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api('/auth/login', { method: 'POST', body: { username, password } });
      onDone();
    } catch (err) {
      setError(err.message);
      setPassword('');
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="space-y-3">
      <input className="field" placeholder={t('User name')} aria-label={t('User name')} autoComplete="username"
        value={username} onChange={(e) => setUsername(e.target.value)} />
      <input className="field" type="password" placeholder={t('Password')} aria-label={t('Password')}
        autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      <button className="btn w-full" disabled={busy || !username || !password}>{t('Sign in')}</button>
      <p className="text-xs text-muted">{t('Forgot your password? Ask whoever runs this server to reset it.')}</p>
    </form>
  );
}
