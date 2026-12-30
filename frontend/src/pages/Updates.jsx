import { useCallback, useEffect, useState } from 'react';
import { formatDay } from '../format.js';
import When from '../when.jsx';
import { api } from '../api.js';
import ReleaseNotes from '../ReleaseNotes.jsx';
import { ErrorCard, Loading, NotSetUp } from '../states.jsx';
import { GUIDE, SOURCE } from '../system.js';
import { useToast } from '../toast.js';
import { t } from '../i18n.js';

// System > Updates: which version this server runs, whether a newer one is
// out, how to install it, and every release's notes. The Vault never updates
// itself: the container is updated the usual way.


function Release({ release }) {
  return (
    <li className="space-y-2 py-4">
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <h3 className="font-medium">The Vault {release.version.replace(/^v/, '')}</h3>
        {release.published_at && <span className="text-sm text-muted">{formatDay(release.published_at)}</span>}
        {release.running && (
          <span className="rounded-full bg-raised px-2 py-0.5 text-xs font-medium text-teal">{t("You're on this one")}</span>
        )}
        {release.newer && (
          <span className="rounded-full border border-copper px-2 py-0.5 text-xs font-medium text-copper">{t('New')}</span>
        )}
        {release.url && (
          <a href={release.url} target="_blank" rel="noopener noreferrer" className="tap ml-auto text-sm text-copper underline-offset-2 hover:underline">
            {t('On GitHub')}
          </a>
        )}
      </div>
      <ReleaseNotes markdown={release.notes} />
    </li>
  );
}

export default function Updates() {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const toast = useToast();

  const load = useCallback(
    () =>
      api('/system/updates')
        .then((d) => {
          setData(d);
          setError(null);
        })
        .catch((err) => setError(err.message)),
    [],
  );

  useEffect(() => {
    load();
  }, [load]);

  const act = async (work, done) => {
    setBusy(true);
    try {
      await work();
      await load();
      if (done) toast.show(done);
    } catch (err) {
      toast.show(err.message, { kind: 'error' });
    } finally {
      setBusy(false);
    }
  };
  const turn = (on) =>
    act(() => api('/settings', { method: 'PUT', body: { update_check: on ? 'on' : 'off' } }), on ? t('Checking for new versions is on.') : t('Checking for new versions is off.'));
  const checkNow = () => act(() => api('/system/update/check', { method: 'POST' }), t('Checked for new versions.'));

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
      <Loading shape="card" count={4} />
    );
  }

  const current = data.current.replace(/^v/, '');
  return (
    <div className="space-y-4">
      <section className="card space-y-3" aria-labelledby="version-title">
        <h2 id="version-title" className="font-medium">
          {t('This server runs The Vault {version}', { version: current })}
        </h2>
        {data.available && data.latest && (
          <div className="space-y-2 rounded-md border border-copper px-3 py-2 text-sm">
            <p className="font-medium">{t('The Vault {version} is out.', { version: data.latest.version.replace(/^v/, '') })}</p>
            <ol className="list-decimal space-y-1 pl-5">
              <li>
                {t('The Vault backs up its database by itself before an update changes it. Make a backup on Backup too if you like.')}
              </li>
              <li>
                {t('Pull the new image and recreate the container: in Container Manager or Portainer, or with {pull} then {up}.', {
                  pull: <code className="font-mono text-xs">docker compose pull</code>,
                  up: <code className="font-mono text-xs">docker compose up -d</code>,
                })}
              </li>
              <li>
                {t('Come back here: this page says which version runs. The {guide} has the details.', {
                  guide: (
                    <a href={`${GUIDE}/backups-and-updates`} target="_blank" rel="noopener noreferrer" className="text-copper underline underline-offset-2">
                      {t('updating guide')}
                    </a>
                  ),
                })}
              </li>
            </ol>
          </div>
        )}
        {data.enabled && (
          <p className="text-sm text-muted">
            {data.available ? '' : `${t('This is the newest version.')} `}
            {data.checked_at ? t('Last checked {when}.', { when: <When value={data.checked_at} /> }) : t('Not checked yet.')}
          </p>
        )}
        {data.enabled && data.problem && <p className="text-sm text-muted">{t('The last check: {problem}', { problem: data.problem })}</p>}
        {!data.enabled && <NotSetUp>{t('Checking for new versions is off, so there are no change notes here.')}</NotSetUp>}
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={data.enabled} disabled={busy} onChange={(e) => turn(e.target.checked)} />
          {t('Check GitHub once a day for a new version')}
        </label>
        <p className="text-xs text-muted">
          {t("One request to GitHub's list of releases, with nothing about this server but The Vault's version. Pre-releases are never offered.")}
        </p>
        {data.enabled && (
          <button type="button" className="btn-quiet" disabled={busy} onClick={checkNow}>
            {busy ? t('Checking…') : t('Check now')}
          </button>
        )}
      </section>

      <section className="card" aria-labelledby="history-title">
        <h2 id="history-title" className="font-medium">
          {t('What changed in each version')}
        </h2>
        {data.releases.length === 0 ? (
          <p className="mt-2 text-sm text-muted">
            {data.enabled ? `${t('No change notes yet.')} ` : ''}
            {t("Every version's notes are also on {link}.", {
              link: (
                <a href={`${SOURCE}/releases`} target="_blank" rel="noopener noreferrer" className="text-copper underline underline-offset-2">
                  GitHub
                </a>
              ),
            })}
          </p>
        ) : (
          <ul className="divide-y divide-line">
            {data.releases.map((r) => (
              <Release key={r.version} release={r} />
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
