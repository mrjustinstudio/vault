import { useCallback, useEffect, useState } from 'react';
import When from '../when.jsx';
import { api, apiUpload } from '../api.js';
import { formatMoment, formatSize } from '../format.js';
import { t, tp } from '../i18n.js';
import { withBase } from '../base.js';
import { ErrorCard, Loading } from '../states.jsx';
import { useToast } from '../toast.js';
import SaveBar from '../SaveBar.jsx';
import { useUnsaved } from '../useUnsaved.jsx';
import { useConfirm } from '../useConfirm.jsx';

// System > Backup: make, download, delete and restore backups, and the
// daily backup. A restore always makes a backup of how things are first.

// In questions and messages a backup is named by when it was made, in full.
const when = (iso) => formatMoment(iso) || t('Unknown date');
const size = (n) => (n ? formatSize(n) : t('0 bytes'));

function Counts({ counts }) {
  if (!counts) return null;
  const parts = [
    tp(counts.profiles, '{n} user', '{n} users'),
    tp(counts.marks, '{n} mark', '{n} marks'),
    counts.plays > 0 && tp(counts.plays, '{n} play status', '{n} play statuses'),
    tp(counts.games, '{n} game', '{n} games'),
  ].filter(Boolean);
  return <span>{parts.join(' · ')}</span>;
}

function RestoreAsk({ backup, busy, onRestore, onCancel }) {
  return (
    <div role="group" aria-labelledby="restore-ask" className="mt-3 space-y-3 rounded-md border border-danger p-4">
      <h4 id="restore-ask" className="font-medium">
        {t('Restore the backup from {when}?', { when: when(backup.created_at) })}
      </h4>
      <ol className="list-decimal space-y-1 pl-5 text-sm">
        <li>{t('The Vault first makes a backup of how everything is now.')}</li>
        <li>{t('Then every user, mark, setting and key goes back to how the backup has them.')}</li>
        <li>{t('Afterwards it reads the game lists and IGDB again, for the details backups leave out.')}</li>
        <li>{t('You may need to sign in again.')}</li>
      </ol>
      <div className="flex flex-wrap gap-2">
        <button type="button" className="btn-danger" disabled={busy} onClick={onRestore}>
          {busy ? t('Restoring…') : t('Restore this backup')}
        </button>
        <button type="button" className="btn-quiet" disabled={busy} onClick={onCancel}>
          {t('Cancel')}
        </button>
      </div>
    </div>
  );
}

function BackupRow({ backup, kinds, asking, busy, onAsk, onRestore, onCancel, onDelete }) {
  const [confirm, dialog] = useConfirm();
  const askDelete = async () => {
    const yes = await confirm({
      title: t('Delete this backup?'),
      text: t('The backup from {when} is deleted from the server for good. Download it first if you might need it.', {
        when: when(backup.created_at),
      }),
      action: t('Delete backup'),
    });
    if (yes) onDelete();
  };
  return (
    <li className="card space-y-2 p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <span className="font-medium">
          <When value={backup.created_at} fallback={t('Unknown date')} />
        </span>
        <span className="text-sm text-muted">{kinds[backup.kind] || backup.kind}</span>
      </div>
      {backup.problem ? (
        <p className="text-sm text-danger">{backup.problem}</p>
      ) : (
        <p className="flex flex-wrap gap-x-4 text-sm text-muted">
          {/* A backup made before upgrading a 0.9.0 database can't name its version. */}
          <span>{backup.version ? `The Vault ${backup.version}` : t('Database schema {schema}', { schema: backup.schema })}</span>
          <span>{size(backup.size)}</span>
          <Counts counts={backup.counts} />
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <a className="btn-quiet" href={withBase(`/api/backups/${encodeURIComponent(backup.name)}`)} download={backup.name}>
          {t('Download')}
        </a>
        {!backup.problem && (
          <button type="button" className="btn-quiet" disabled={busy} onClick={onAsk}>
            {t('Restore…')}
          </button>
        )}
        <button type="button" className="btn-quiet" disabled={busy} onClick={askDelete}>
          {t('Delete…')}
        </button>
      </div>
      {asking && <RestoreAsk backup={backup} busy={busy} onRestore={onRestore} onCancel={onCancel} />}
      {dialog}
    </li>
  );
}

function DailyForm({ data, onSaved }) {
  const [daily, setDaily] = useState(data.daily);
  const [keep, setKeep] = useState(String(data.keep));
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const [error, setError] = useState(null);
  const dirty = daily !== data.daily || keep !== String(data.keep);
  const leaving = useUnsaved(dirty);
  const save = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api('/settings', { method: 'PUT', body: { backup_daily: daily ? 'on' : 'off', backup_keep: Number(keep) } });
      toast.show(t('Saved.'));
      onSaved();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <form id="daily-backups-form" onSubmit={save} className="card space-y-3" aria-labelledby="daily-backups">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 id="daily-backups" className="font-medium">
          {t('Daily backups')}
        </h3>
        <SaveBar form="daily-backups-form" dirty={dirty} busy={busy} />
      </div>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={daily} onChange={(e) => setDaily(e.target.checked)} />
        {t('Make a backup every day')}
      </label>
      <label className="flex flex-wrap items-center gap-2 text-sm">
        {t('Keep the last {count} daily backups', {
          count: (
            <input type="number" min="1" max="30" inputMode="numeric" value={keep} onChange={(e) => setKeep(e.target.value)}
              className="field w-20" aria-label={t('How many daily backups to keep')} />
          ),
        })}
      </label>
      {data.daily && data.next_daily && (
        <p className="text-sm text-muted">{t('The next daily backup: {when}.', { when: <When value={data.next_daily} /> })}</p>
      )}
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      {leaving}
    </form>
  );
}

export default function Backups() {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [asking, setAsking] = useState(null);
  const [message, setMessage] = useState(null);
  const [restored, setRestored] = useState(false);

  const load = useCallback(async () => {
    try {
      setData(await api('/backups'));
      setError(null);
    } catch (err) {
      setError(err.message);
    }
  }, []);

  useEffect(() => {
    let live = true;
    api('/backups')
      .then((d) => live && setData(d))
      .catch((err) => live && setError(err.message));
    return () => {
      live = false;
    };
  }, []);

  const act = async (work, done) => {
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const result = await work();
      if (done) done(result);
      await load();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const backUp = () => act(() => api('/backups', { method: 'POST' }), (b) => setMessage(t('Backup made: {size}.', { size: size(b.size) })));

  const restore = (b) =>
    act(
      () => api(`/backups/${encodeURIComponent(b.name)}/restore`, { method: 'POST', body: { confirm: true } }),
      (r) => {
        setAsking(null);
        setRestored(true);
        const from = when(r.restored.created_at);
        setMessage(
          r.reading_again.length
            ? t('Restored the backup from {when}. How things were just before is saved as the newest backup. The Vault is reading the game lists and IGDB again.', { when: from })
            : t('Restored the backup from {when}. How things were just before is saved as the newest backup.', { when: from }),
        );
      },
    );

  const remove = (b) => act(() => api(`/backups/${encodeURIComponent(b.name)}`, { method: 'DELETE' }));

  const upload = (e) => {
    const file = e.target.files && e.target.files[0];
    e.target.value = '';
    if (!file) return;
    act(
      () => apiUpload('/backups/upload', file),
      (b) => {
        setMessage(t('The file is a backup The Vault can restore. It is now in the list.'));
        setAsking(b.name);
      },
    );
  };

  if (!data) {
    return error ? <ErrorCard message={error} onRetry={load} /> : <Loading shape="rows" />;
  }

  return (
    <div className="space-y-4">
      <section className="card space-y-3" aria-labelledby="backups-title">
        <h3 id="backups-title" className="font-medium">
          {t('Backups')}
        </h3>
        <p className="text-sm text-muted">
          {t(
            "A backup holds every user, mark, request link, setting and key, and the catalog of games. It leaves out each game's versions and the details and pictures from IGDB: after a restore, The Vault reads those again.",
          )}
        </p>
        <p className="rounded-md border border-copper px-3 py-2 text-sm">
          {t('{warning} They contain your keys and password hashes.', {
            warning: <strong className="font-medium">{t('Keep backups private.')}</strong>,
          })}
        </p>
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" className="btn" disabled={busy} onClick={backUp}>
            {busy ? t('Working…') : t('Back up now')}
          </button>
          <label className="btn-quiet inline-flex min-h-[44px] cursor-pointer items-center focus-within:outline-2 focus-within:outline-copper md:min-h-0">
            {t('Restore from a file…')}
            <input type="file" accept=".zip,application/zip" className="sr-only" disabled={busy} onChange={upload} />
          </label>
        </div>
        {data.problem && (
          <p role="alert" className="text-sm text-danger">
            {t('The last daily backup failed ({when}): {error}', { when: <When value={data.problem.at} />, error: data.problem.error })}
          </p>
        )}
        {error && <p role="alert" className="text-sm text-danger">{error}</p>}
        {message && (
          <p role="status" className="text-sm text-ok">
            {message}
          </p>
        )}
        {restored && (
          <button type="button" className="btn-quiet" onClick={() => window.location.reload()}>
            {t('Reload The Vault')}
          </button>
        )}
        <p className="text-xs text-muted">{t('Kept in {folder} on the server.', { folder: data.folder })}</p>
      </section>

      {data.backups.length === 0 ? (
        <p className="card text-sm text-muted">{t('No backups yet. Make one now, or wait for the daily one.')}</p>
      ) : (
        <ul className="space-y-2" aria-label={t('Backups, newest first')}>
          {data.backups.map((b) => (
            <BackupRow key={b.name} backup={b} kinds={data.kinds} busy={busy} asking={asking === b.name}
              onAsk={() => setAsking(b.name)} onCancel={() => setAsking(null)}
              onRestore={() => restore(b)} onDelete={() => remove(b)} />
          ))}
        </ul>
      )}

      <DailyForm key={`${data.daily}-${data.keep}`} data={data} onSaved={load} />
    </div>
  );
}
