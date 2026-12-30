import { useCallback, useEffect, useState } from 'react';
import When from '../when.jsx';
import { api } from '../api.js';
import { withBase } from '../base.js';
import { EmptyState, Loading } from '../states.jsx';
import { KeyIcon } from '../icons.jsx';
import { useConfirm } from '../useConfirm.jsx';
import { t } from '../i18n.js';

// Settings > API: keys for scripts and dashboards. A new key shows once.


function NewKey({ made, onDone }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(made.key);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  };
  return (
    <section className="space-y-2 rounded-md border border-copper p-4" aria-labelledby="new-key">
      <h3 id="new-key" className="font-medium">
        {t('The key for {name}', { name: made.name })}
      </h3>
      <p className="text-sm">{t('This is the only time The Vault shows it. Copy it now and keep it private.')}</p>
      <label htmlFor="new-key-value" className="sr-only">
        {t('The new key')}
      </label>
      <input id="new-key-value" readOnly value={made.key} className="field font-mono text-sm" onFocus={(e) => e.target.select()} />
      <div className="flex flex-wrap gap-2">
        <button type="button" className="btn-quiet" onClick={copy}>
          {copied ? t('Copied') : t('Copy')}
        </button>
        <button type="button" className="btn-quiet" onClick={onDone}>
          {t('Done')}
        </button>
      </div>
    </section>
  );
}

function KeyRow({ k, busy, onRevoke }) {
  const [confirm, dialog] = useConfirm();
  const askRevoke = async () => {
    const yes = await confirm({
      title: t('Revoke this key?'),
      text: t("Apps using “{name}” stop reaching The Vault until they get a new key. This can't be undone.", { name: k.name }),
      action: t('Revoke key'),
    });
    if (yes) onRevoke();
  };
  return (
    <li className="flex flex-wrap items-center justify-between gap-2 py-3">
      <span className="min-w-0 text-sm">
        <span className="font-medium">{k.name}</span>{' '}
        <span className="font-mono text-muted">{k.prefix}…</span>
        <span className="block text-muted">
          {t('Made by {name}, {made}. Last used: {used}.', {
            name: k.made_by,
            made: <When value={k.created_at} />,
            used: <When value={k.last_used_at} fallback={t('never')} />,
          })}
        </span>
      </span>
      <button type="button" className="btn-quiet" disabled={busy} onClick={askRevoke}>
        {t('Revoke…')}
      </button>
      {dialog}
    </li>
  );
}

export default function ApiKeys() {
  const [keys, setKeys] = useState(null);
  const [name, setName] = useState('');
  const [made, setMade] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    try {
      setKeys((await api('/api-keys')).keys);
    } catch (err) {
      setError(err.message);
    }
  }, []);

  useEffect(() => {
    let live = true;
    api('/api-keys')
      .then((d) => live && setKeys(d.keys))
      .catch((err) => live && setError(err.message));
    return () => {
      live = false;
    };
  }, []);

  const act = async (work) => {
    setBusy(true);
    setError(null);
    try {
      await work();
      await load();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const make = (e) => {
    e.preventDefault();
    act(async () => {
      setMade(await api('/api-keys', { method: 'POST', body: { name } }));
      setName('');
    });
  };

  return (
    <div className="space-y-4">
      <section className="card space-y-3" aria-labelledby="api-title">
        <h2 id="api-title" className="font-medium">
          {t('API keys')}
        </h2>
        <p className="text-sm text-muted">
          {t(
            "Scripts and dashboards can use The Vault's API with a key sent as the {header} header. A key acts as the admin who made it, but it can't make or revoke keys, change passwords, add, change or remove users, change the connections, or upload, restore or delete backups. {link}",
            {
              header: <code>X-Api-Key</code>,
              link: (
                <a href={withBase('/openapi.json')} target="_blank" rel="noopener" className="text-copper underline underline-offset-2">
                  {t('The API description (OpenAPI)')}
                </a>
              ),
            },
          )}
        </p>
        <form onSubmit={make} className="flex flex-wrap items-end gap-2">
          <div className="min-w-0 flex-1">
            <label htmlFor="key-name" className="text-sm">
              {t('What will use it')}
            </label>
            <input id="key-name" value={name} maxLength={64} required onChange={(e) => setName(e.target.value)}
              placeholder={t('For example: Homepage dashboard')} className="field mt-1" />
          </div>
          <button className="btn" disabled={busy || !name.trim()}>
            {t('Make a key')}
          </button>
        </form>
        {made && <NewKey made={made} onDone={() => setMade(null)} />}
        {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      </section>

      <section className="card" aria-labelledby="keys-title">
        <h2 id="keys-title" className="font-medium">
          {t('Keys in use')}
        </h2>
        {keys === null && !error && (
          <div className="mt-2">
            <Loading shape="rows" count={2} />
          </div>
        )}
        {keys && keys.length === 0 && (
          <div className="mt-2">
            <EmptyState icon={KeyIcon}>{t('No keys yet. Make one above for each app that reads The Vault.')}</EmptyState>
          </div>
        )}
        {keys && keys.length > 0 && (
          <ul className="divide-y divide-line">
            {keys.map((k) => (
              <KeyRow key={k.id} k={k} busy={busy} onRevoke={() => act(() => api(`/api-keys/${k.id}`, { method: 'DELETE' }))} />
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
