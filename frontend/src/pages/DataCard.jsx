import { useCallback, useEffect, useState } from 'react';
import When from '../when.jsx';
import { api } from '../api.js';
import { formatNumber, formatSize } from '../format.js';
import { t, tp } from '../i18n.js';
import { ErrorCard, Loading, NotSetUp } from '../states.jsx';
import { useConfirm } from '../useConfirm.jsx';

// Where the data stands, with a button for each loader: the console,
// company and series facts, the game lists, Arcadarr's library and IGDB's
// game details. Admins only (Settings > Game data).


export function totalsLine(totals) {
  return [
    tp(totals.consoles, '{n} console', '{n} consoles'),
    tp(totals.companies, '{n} company', '{n} companies'),
    tp(totals.series, '{n} series', '{n} series'),
    tp(totals.pictures, '{n} photo or logo', '{n} photos and logos'),
  ].join(' · ');
}

export function gamesLine(totals) {
  return [tp(totals.games || 0, '{n} game', '{n} games'), tp(totals.versions || 0, '{n} version', '{n} versions')].join(' · ');
}

// One loader: what it last did, its notes, and its button.
function Loader({ source, state, title, children, totals, blocked, blockedAt, read }) {
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState(null);
  const running = state.running;
  const { last, last_ok: lastOk } = state;
  const problems = (!running && last && last.problems) || [];

  const start = async () => {
    setStarting(true);
    setError(null);
    try {
      await api(`/data/${source}/refresh`, { method: 'POST' });
      await read();
    } catch (err) {
      setError(err.message);
    } finally {
      setStarting(false);
    }
  };

  return (
    <section className="card space-y-3" aria-labelledby={`data-${source}`}>
      <h2 id={`data-${source}`} className="font-medium">
        {title}
      </h2>
      {children}
      <p className="text-sm">{totals}</p>
      {running && (
        <p role="status" className="text-sm text-teal">
          {t('Loading now: {stage}…', { stage: (last && last.stage) || t('Starting') })}
        </p>
      )}
      {!running && lastOk && (
        <p className="text-sm text-muted">
          {t('Last loaded {when}.', { when: <When value={lastOk.finished_at} /> })}
        </p>
      )}
      {!running && last && last.ok === false && (
        <p role="alert" className="text-sm text-danger">
          {t('The last try stopped: {error}', { error: last.error })}
        </p>
      )}
      {problems.length > 0 && (
        <details className="text-sm">
          <summary className="cursor-pointer py-3">
            {t('Notes from the last load ({count})', { count: formatNumber(problems.length) })}
          </summary>
          <ul className="mt-2 list-disc space-y-1 break-words pl-5 text-muted">
            {problems.map((p, i) => (
              <li key={i}>{p}</li>
            ))}
          </ul>
        </details>
      )}
      {blocked && <NotSetUp to={blockedAt}>{blocked}</NotSetUp>}
      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
      {/* Every source has the same button: Load now, the first time and after. */}
      <button type="button" className="btn" onClick={start} disabled={running || starting || Boolean(blocked)}>
        {t('Load now')}
      </button>
    </section>
  );
}

// Matches per console from IGDB's last good reading.
function IgdbMatches({ counts }) {
  const rows = (counts && counts.per_console) || [];
  if (rows.length === 0) return null;
  return (
    <details className="text-sm">
      <summary className="cursor-pointer py-3">{t('Matches per console ({count})', { count: formatNumber(rows.length) })}</summary>
      <ul className="mt-2 space-y-1 text-muted">
        {rows.map((c) => (
          <li key={c.name}>
            <span className="text-ink">{c.name}</span>: {t('{matched} of {games}', { matched: formatNumber(c.matched), games: formatNumber(c.games) })}
            {c.near > 0 && <>, {t('{count} by a similar name', { count: formatNumber(c.near) })}</>}
            {c.platforms.length > 0 && <> (IGDB: {c.platforms.join(', ')})</>}
          </li>
        ))}
      </ul>
    </details>
  );
}

// IGDB's pictures: off until switched on; each one is saved here the first
// time a page shows it.
function IgdbPictures({ state, onChange }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const on = Boolean(state.pictures);
  const cache = state.cache || { files: 0, bytes: 0 };
  const [confirm, dialog] = useConfirm();

  const send = async (method, body) => {
    setBusy(true);
    setError(null);
    try {
      await api('/data/igdb/pictures', { method, body });
      await onChange();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };
  const empty = async () => {
    const yes = await confirm({
      title: t('Delete the saved IGDB pictures?'),
      text: t('They are downloaded from IGDB again as pages show them.'),
      action: t('Delete pictures'),
    });
    if (yes) send('DELETE');
  };

  return (
    <section className="card space-y-3" aria-labelledby="data-igdb-pictures">
      <h2 id="data-igdb-pictures" className="font-medium">
        {t('Pictures from IGDB')}
      </h2>
      <p className="text-sm text-muted">
        {t(
          "Covers (90×128 in lists, 264×374 on a game's page) and up to 6 screenshots per game (569×320, or 889×500 when one is opened). Each is downloaded from IGDB the first time a page shows it, then kept here. Trailers are links to YouTube.",
        )}
      </p>
      <p className="text-sm">
        {t('Saved here: {count}', { count: tp(cache.files, '{n} picture', '{n} pictures') })}
        {cache.files > 0 && <>, {formatSize(cache.bytes)}</>}
      </p>
      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <button type="button" className="btn" aria-pressed={on} disabled={busy} onClick={() => send('PUT', { on: !on })}>
          {on ? t('Turn pictures off') : t('Turn pictures on')}
        </button>
        {cache.files > 0 && (
          <button type="button" className="btn-quiet" disabled={busy} onClick={empty}>
            {t('Empty the picture cache')}
          </button>
        )}
      </div>
      <p className="text-xs text-muted">{on ? t('Pictures are on.') : t('Pictures are off.')}</p>
      {dialog}
    </section>
  );
}

// Requestarr takes the "I want this" requests; this checks it answers.
export function RequestarrCard({ set }) {
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const check = async () => {
    setBusy(true);
    try {
      setResult(await api('/data/requestarr/check', { method: 'POST' }));
    } catch (err) {
      setResult({ ok: false, detail: err.message });
    } finally {
      setBusy(false);
    }
  };
  return (
    <section className="card space-y-3" aria-labelledby="data-requestarr">
      <h2 id="data-requestarr" className="font-medium">
        {t('Requests')}
      </h2>
      <p className="text-sm text-muted">
        {t(
          "“I want this” asks Requestarr for the game as that person, so Requestarr's approvals and limits apply. Link each user to their Requestarr profile on Users; until then they only keep a wishlist.",
        )}
      </p>
      {!set && (
        <NotSetUp>{t("Save Requestarr's address and a service key above. Until then “I want this” only keeps a wishlist.")}</NotSetUp>
      )}
      {result && (
        <p role={result.ok ? 'status' : 'alert'} className={`text-sm ${result.ok ? 'text-teal' : 'text-danger'}`}>
          {result.detail}
        </p>
      )}
      <button type="button" className="btn" onClick={check} disabled={!set || busy} aria-label={t('Test Requestarr')}>
        {busy ? t('Testing…') : t('Test')}
      </button>
    </section>
  );
}

export default function DataCard({ pollMs = 2000 }) {
  const [status, setStatus] = useState(null);
  const [error, setError] = useState(null);

  const read = useCallback(() => api('/data/status').then(setStatus), []);

  const retry = useCallback(() => {
    setError(null);
    read().catch((err) => setError(err.message));
  }, [read]);

  useEffect(() => {
    read().catch((err) => setError(err.message));
  }, [read]);

  const running = Boolean(
    status &&
      (status.reference.running ||
        (status.games && status.games.running) ||
        (status.library && status.library.running) ||
        (status.igdb && status.igdb.running)),
  );

  // While a loader runs, check on it every couple of seconds.
  useEffect(() => {
    if (!running) return undefined;
    const timer = setInterval(() => {
      read().catch(() => {});
    }, pollMs);
    return () => clearInterval(timer);
  }, [running, pollMs, read]);

  if (!status) {
    return error ? <ErrorCard message={error} onRetry={retry} /> : <Loading shape="card" count={4} />;
  }

  return (
    <div className="space-y-4">
      <Loader
        source="reference"
        state={status.reference}
        title={t('Consoles, companies and series')}
        totals={totalsLine(status.totals)}
        blocked={
          status.contact_set === false
            ? t('Wikimedia asks for a way to reach whoever runs this copy. Add an email address or website under Settings > Connections.')
            : null
        }
        blockedAt="/settings/connections"
        read={read}
      >
        <p className="text-sm text-muted">
          {t(
            'Facts come from Wikidata, photos from Wikimedia Commons and short histories from Wikipedia. Nothing is downloaded until you load it; after that it refreshes every {days} days.',
            { days: status.refresh_days },
          )}
        </p>
      </Loader>
      {status.games && (
        <Loader
          source="games"
          state={status.games}
          title={t('Game lists')}
          totals={gamesLine(status.totals)}
          blocked={
            status.games.lists_dir_set
              ? null
              : t('Set {setting} to the folder that holds the No-Intro and Redump lists, restart The Vault, and come back here.', {
                  setting: 'THEVAULT_LISTS_DIR',
                })
          }
          read={read}
        >
          <p className="text-sm text-muted">
            {t(
              'Every game on every console comes from the No-Intro and Redump lists in the lists folder. They are only read, never changed, and read again by themselves whenever they change.',
            )}
          </p>
        </Loader>
      )}
      {status.library && (
        <Loader
          source="library"
          state={status.library}
          title={t("Arcadarr's library")}
          totals={tp(status.totals.on_server || 0, '{n} game on the server', '{n} games on the server')}
          blocked={
            status.library.arcadarr_set
              ? null
              : t("Add Arcadarr's address and API key under Settings > Connections.")
          }
          blockedAt="/settings/connections"
          read={read}
        >
          <p className="text-sm text-muted">
            {t('Which games are on the server comes from Arcadarr, every hour. The Vault only reads it and never changes anything there.')}
          </p>
        </Loader>
      )}
      {status.igdb && (
        <Loader
          source="igdb"
          state={status.igdb}
          title={t('Game details from IGDB')}
          totals={tp(status.totals.games || 0, '{done} of {n} game has details', '{done} of {n} games have details', {
            done: formatNumber(status.totals.with_details || 0),
          })}
          blocked={
            status.igdb.igdb_set
              ? null
              : t("Add your Twitch app's Client ID and secret under Settings > Connections > IGDB (Twitch).")
          }
          blockedAt="/settings/connections"
          read={read}
        >
          <p className="text-sm text-muted">
            {t(
              'Summaries, genres, companies, series, scores, release dates, screenshots and trailers come from IGDB, matched to the games above by name. It starts when the key is saved, then refreshes every {days} days.',
              { days: status.refresh_days },
            )}
          </p>
          <IgdbMatches counts={status.igdb.last_ok && status.igdb.last_ok.counts} />
        </Loader>
      )}
      {status.igdb && <IgdbPictures state={status.igdb} onChange={read} />}
    </div>
  );
}
