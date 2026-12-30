import { useState } from 'react';
import { api } from '../api.js';
import { t } from '../i18n.js';

export default function Setup({ onDone }) {
  const [code, setCode] = useState('');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [again, setAgain] = useState('');
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    if (password !== again) {
      setError(t("The two passwords don't match."));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api('/auth/setup', { method: 'POST', body: { username, password, setup_code: code } });
      onDone();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="space-y-3">
      <p className="text-sm text-muted">
        {t("This first account is the admin. You'll add everyone else on Users after this.")}
      </p>
      <p className="text-sm text-muted">
        {t("The setup code proves you run this server. It's in The Vault's log (in Docker: {command}), and in {file} in its data folder.", {
          command: <code>docker logs vault</code>,
          file: <code>setup-code.txt</code>,
        })}
      </p>
      <input className="field font-mono" placeholder={t('Setup code (XXXX-XXXX-XXXX)')} aria-label={t('Setup code')}
        autoComplete="one-time-code" autoCapitalize="characters" spellCheck={false}
        value={code} onChange={(e) => setCode(e.target.value)} />
      <input className="field" placeholder={t('User name')} aria-label={t('User name')} autoComplete="username"
        value={username} onChange={(e) => setUsername(e.target.value)} />
      <input className="field" type="password" placeholder={t('Password (8 or more characters)')} aria-label={t('Password')}
        autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} />
      <input className="field" type="password" placeholder={t('Same password again')} aria-label={t('Same password again')}
        autoComplete="new-password" value={again} onChange={(e) => setAgain(e.target.value)} />
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      <button className="btn w-full" disabled={busy || !code.trim() || !username || !password}>{t('Make admin account')}</button>
    </form>
  );
}
