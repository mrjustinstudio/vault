import { useState } from 'react';
import { api } from '../api.js';
import ChangePassword from './ChangePassword.jsx';

// Your own settings: your password, and whether the server's games are yours.

function ServerGames({ user, onDone }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const change = async (mine) => {
    setBusy(true);
    setError(null);
    try {
      await api('/me/server-games', { method: 'PUT', body: { mine } });
      await onDone();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="card max-w-sm space-y-2" aria-labelledby="server-games">
      <h2 id="server-games" className="text-lg font-medium">
        Games on the server
      </h2>
      <label className="flex items-start gap-2 text-sm">
        <input
          type="checkbox"
          className="mt-1"
          checked={Boolean(user.server_games_mine)}
          disabled={busy}
          onChange={(e) => change(e.target.checked)}
        />
        <span>Count the games in the server&apos;s library as mine</span>
      </label>
      <p className="text-xs text-muted">When this is off, they show as “Server” instead of “Owned”.</p>
      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
    </section>
  );
}

export default function Account({ user, onDone }) {
  return (
    <div className="space-y-4">
      <div className="card max-w-sm">
        <h2 className="mb-4 text-lg font-medium">Change my password</h2>
        <ChangePassword onDone={onDone} />
      </div>
      <ServerGames user={user} onDone={onDone} />
    </div>
  );
}
