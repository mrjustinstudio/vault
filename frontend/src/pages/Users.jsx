import { useCallback, useEffect, useState } from 'react';
import { api } from '../api.js';
import { Loading } from '../states.jsx';
import { useConfirm } from '../useConfirm.jsx';
import { t } from '../i18n.js';

function NewUser({ onMade }) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [admin, setAdmin] = useState(false);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api('/users', {
        method: 'POST',
        body: { username, password, role: admin ? 'admin' : 'user' },
      });
      setUsername('');
      setPassword('');
      setAdmin(false);
      onMade();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="card space-y-3">
      <h2 className="font-medium">{t('New user')}</h2>
      <p className="text-sm text-muted">
        {t('Everyone gets their own user, so what they mark as owned or wanted stays theirs.')}
      </p>
      <div className="grid gap-3 sm:grid-cols-2">
        <input className="field" placeholder={t('User name')} aria-label={t('New user name')} value={username}
          onChange={(e) => setUsername(e.target.value)} />
        <input className="field" placeholder={t('First password (they change it)')} aria-label={t('First password')}
          value={password} onChange={(e) => setPassword(e.target.value)} />
      </div>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={admin} onChange={(e) => setAdmin(e.target.checked)} /> {t('Admin')}
      </label>
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      <button className="btn" disabled={busy || !username || !password}>{t('Add user')}</button>
    </form>
  );
}

// The Requestarr profile "I want this" asks as. Nobody is linked until an
// admin says so here; The Vault checks the name with Requestarr first.
function RequestarrName({ u, onSave }) {
  const [open, setOpen] = useState(false);
  const [name, setName] = useState(u.requestarr_name || u.username);
  if (!open) {
    return (
      <button type="button" className="btn-quiet" onClick={() => setOpen(true)}>
        {u.requestarr_name ? t('Change Requestarr link') : t('Link to Requestarr')}
      </button>
    );
  }
  return (
    <form
      className="flex w-full flex-wrap justify-end gap-2"
      onSubmit={async (e) => {
        e.preventDefault();
        if (await onSave({ requestarr_name: name.trim() })) setOpen(false);
      }}
    >
      <label className="min-w-[12rem] flex-1">
        <span className="sr-only">{t("{name}'s user name in Requestarr", { name: u.username })}</span>
        <input className="field" placeholder={t('Not linked')} value={name} onChange={(e) => setName(e.target.value)} />
      </label>
      <button type="submit" className="btn">
        {t('Save')}
      </button>
    </form>
  );
}

function Row({ u, me, onChange, onError }) {
  const [resetting, setResetting] = useState(false);
  const [confirm, dialog] = useConfirm();
  const [temp, setTemp] = useState('');

  const patch = async (body) => {
    try {
      await api(`/users/${u.id}`, { method: 'PATCH', body });
      onChange();
      return true;
    } catch (err) {
      onError(err.message);
      return false;
    }
  };
  const reset = async () => {
    try {
      await api(`/users/${u.id}/password`, { method: 'POST', body: { password: temp } });
      setResetting(false);
      setTemp('');
      onChange();
    } catch (err) {
      onError(err.message);
    }
  };
  const remove = async () => {
    const yes = await confirm({
      title: t('Remove {name}?', { name: u.username }),
      text: t("Their owned and wanted games, play notes and API keys go with it. This can't be undone."),
      action: t('Remove user'),
    });
    if (!yes) return;
    try {
      await api(`/users/${u.id}`, { method: 'DELETE' });
      onChange();
    } catch (err) {
      onError(err.message);
    }
  };

  return (
    <li className="py-3">
      <div className="flex flex-wrap items-start gap-2">
        <div className="mr-auto">
          <div className="font-medium">{u.username}</div>
          <div className="text-xs text-muted">
            {u.is_admin ? t('Admin') : t('User')}
            {!u.is_active && ` · ${t('turned off')}`}
            {u.must_change_password && ` · ${t('has to choose a password')}`}
            {u.requestarr_name ? ` · ${t('{name} in Requestarr', { name: u.requestarr_name })}` : ` · ${t('not linked to Requestarr')}`}
          </div>
        </div>
        <div className="flex flex-wrap justify-end gap-2">
          <button className="btn-quiet" onClick={() => patch({ role: u.is_admin ? 'user' : 'admin' })}>
            {u.is_admin ? t('Make user') : t('Make admin')}
          </button>
          {u.id !== me.id && (
            <button className="btn-quiet" onClick={() => patch({ is_active: !u.is_active })}>
              {u.is_active ? t('Turn off') : t('Turn on')}
            </button>
          )}
          <button className="btn-quiet" onClick={() => setResetting((v) => !v)}>{t('Reset password')}</button>
          {u.id !== me.id && <button className="btn-quiet" onClick={remove}>{t('Remove')}</button>}
          <RequestarrName u={u} onSave={patch} />
        </div>
      </div>
      {resetting && (
        <div className="mt-2 flex justify-end gap-2">
          <input className="field max-w-xs" placeholder={t('Temporary password')} aria-label={t('Temporary password for {name}', { name: u.username })}
            value={temp} onChange={(e) => setTemp(e.target.value)} />
          <button className="btn" disabled={!temp} onClick={reset}>{t('Save')}</button>
        </div>
      )}
      {dialog}
    </li>
  );
}

export default function Users({ me }) {
  const [users, setUsers] = useState(null);
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    try {
      setUsers(await api('/users'));
      setError(null);
    } catch (err) {
      setError(err.message);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">{t('Users')}</h1>
      <NewUser onMade={load} />
      <div className="card">
        <h2 className="mb-2 font-medium">{t('Everyone')}</h2>
        {error && <p role="alert" className="mb-2 text-sm text-danger">{error}</p>}
        {!users ? (
          <Loading shape="rows" />
        ) : (
          <ul className="divide-y divide-line">
            {users.map((u) => (
              <Row key={u.id} u={u} me={me} onChange={load} onError={setError} />
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
