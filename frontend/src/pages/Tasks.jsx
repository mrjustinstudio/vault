import { useCallback, useEffect, useState } from 'react';
import When from '../when.jsx';
import { Link } from 'react-router';
import { api } from '../api.js';
import { ErrorCard, Loading } from '../states.jsx';
import { useToast } from '../toast.js';
import { t } from '../i18n.js';

// System > Tasks: every job The Vault runs by itself, how often, when it last
// ran and runs next, with Run now. While one runs, the page checks on it.
// Data sources' names and how often they run come from the server; the
// backup and update rows are written here, translated when drawn.

const DAY_MS = 24 * 60 * 60 * 1000;

function tasksFrom(o) {
  const rows = o.data.map((d) => ({
    id: d.source,
    name: d.title,
    every: d.rule,
    setUp: d.configured,
    running: d.running,
    last: d.last_try ? { at: d.last_try.at, ok: d.last_try.ok, error: d.last_try.error } : null,
    next: d.next_at,
    run: `/data/${d.source}/refresh`,
    // The lists folder is a server setting; the rest are on Connections.
    setUpAt: d.source === 'games' ? '/settings/data' : '/settings/connections',
  }));
  const b = o.last_backup;
  rows.push({
    id: 'backup',
    name: t('Daily backup'),
    every: o.next_daily_backup ? t('Every day') : t('Off (turn it on in Backup)'),
    setUp: true,
    running: false,
    last: b ? { at: b.created_at, ok: true } : null,
    next: o.next_daily_backup,
    run: '/backups',
    done: t('Backup made.'),
  });
  const u = o.update;
  rows.push({
    id: 'update',
    name: t('Check for new versions'),
    every: u.enabled ? t('Every day') : t('Off (turn it on in Updates)'),
    setUp: true,
    off: !u.enabled,
    running: false,
    last: u.checked_at ? { at: u.checked_at, ok: !u.problem, error: u.problem } : null,
    next: u.enabled && u.checked_at ? new Date(new Date(u.checked_at).getTime() + DAY_MS).toISOString() : null,
    run: '/system/update/check',
    done: t('Checked for new versions.'),
  });
  return rows;
}

function LastRun({ last }) {
  if (!last || !last.at) return <span className="text-muted">{t('Never')}</span>;
  return (
    <span>
      <When value={last.at} />
      {last.ok === false && <span className="block text-danger">{t('Stopped: {reason}', { reason: last.error || t('no reason given') })}</span>}
    </span>
  );
}

export default function Tasks({ pollMs = 3000 }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [starting, setStarting] = useState(null);
  const toast = useToast();

  const load = useCallback(
    () =>
      api('/system/overview')
        .then((o) => {
          setData(o);
          setError(null);
        })
        .catch((err) => setError(err.message)),
    [],
  );

  useEffect(() => {
    load();
  }, [load]);

  const rows = data ? tasksFrom(data) : [];
  const anyRunning = rows.some((r) => r.running);
  useEffect(() => {
    if (!anyRunning) return undefined;
    const timer = setInterval(load, pollMs);
    return () => clearInterval(timer);
  }, [anyRunning, pollMs, load]);

  const run = async (row) => {
    setStarting(row.id);
    try {
      await api(row.run, { method: 'POST' });
      toast.show(row.done || t('{name}: started.', { name: row.name }));
      await load();
    } catch (err) {
      toast.show(err.message, { kind: 'error' });
    } finally {
      setStarting(null);
    }
  };

  if (!data) {
    return error ? (
      <ErrorCard
        message={error}
        onRetry={() => {
          setError(null);
          load();
        }}
      />
    ) : (
      <Loading shape="rows" count={6} />
    );
  }

  return (
    <section className="card" aria-labelledby="tasks-title">
      <h2 id="tasks-title" className="sr-only">
        {t('Scheduled tasks')}
      </h2>
      {/* On a phone each task is a block of lines; wider, a table. */}
      <table className="block w-full text-left text-sm md:table">
        <thead className="hidden text-muted md:table-header-group">
          <tr className="border-b border-line">
            <th scope="col" className="py-2 pr-3 font-medium">{t('Task')}</th>
            <th scope="col" className="py-2 pr-3 font-medium">{t('How often')}</th>
            <th scope="col" className="py-2 pr-3 font-medium">{t('Last run')}</th>
            <th scope="col" className="py-2 pr-3 font-medium">{t('Next run')}</th>
            <th scope="col" className="py-2 font-medium">
              <span className="sr-only">{t('Run')}</span>
            </th>
          </tr>
        </thead>
        <tbody className="block divide-y divide-line md:table-row-group">
          {rows.map((r) => (
            <tr key={r.id} className="block py-3 align-top md:table-row md:py-0">
              <th scope="row" className="block pr-3 font-medium md:table-cell md:py-3">
                {r.name}
              </th>
              <td className="block pr-3 text-muted md:table-cell md:py-3">{r.every}</td>
              <td className="block pr-3 md:table-cell md:py-3">
                <span className="text-muted md:hidden">{t('Last run:')} </span>
                {r.setUp ? <LastRun last={r.last} /> : <span className="text-muted">{t('Not set up')}</span>}</td>
              <td className="block pr-3 md:table-cell md:py-3">
                <span className="text-muted md:hidden">{t('Next run:')} </span>
                {r.running ? <span className="text-teal">{t('Running now')}</span> : <When value={r.next} fallback={<span className="text-muted">—</span>} />}
              </td>
              <td className="block pt-2 md:table-cell md:py-3 md:text-right">
                {r.setUp ? (
                  <button
                    type="button"
                    className="btn-quiet whitespace-nowrap"
                    disabled={r.running || r.off || starting !== null}
                    aria-label={t('Run {name} now', { name: r.name })}
                    onClick={() => run(r)}
                  >
                    {starting === r.id ? t('Starting…') : t('Run now')}
                  </button>
                ) : (
                  <Link to={r.setUpAt} className="btn-quiet whitespace-nowrap" aria-label={t('Set up {name}', { name: r.name })}>
                    {t('Set up')}
                  </Link>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
