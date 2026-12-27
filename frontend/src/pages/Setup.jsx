import { useState } from 'react';
import { api } from '../api.js';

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
      setError("The two passwords don't match.");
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
        This first profile is the admin. You'll make everyone else's profile after this.
      </p>
      <p className="text-sm text-muted">
        The setup code proves you run this server. It's in The Vault's log (in Docker:{' '}
        <code>docker logs vault</code>), and in <code>setup-code.txt</code> in its data folder.
      </p>
      <input className="field font-mono" placeholder="Setup code (XXXX-XXXX-XXXX)" aria-label="Setup code"
        autoComplete="one-time-code" autoCapitalize="characters" spellCheck={false}
        value={code} onChange={(e) => setCode(e.target.value)} />
      <input className="field" placeholder="User name" aria-label="User name" autoComplete="username"
        value={username} onChange={(e) => setUsername(e.target.value)} />
      <input className="field" type="password" placeholder="Password (8 or more characters)" aria-label="Password"
        autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} />
      <input className="field" type="password" placeholder="Same password again" aria-label="Same password again"
        autoComplete="new-password" value={again} onChange={(e) => setAgain(e.target.value)} />
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      <button className="btn w-full" disabled={busy || !code.trim() || !username || !password}>Make admin profile</button>
    </form>
  );
}
