import { useCallback, useEffect, useState } from 'react';
import { api } from '../api.js';
import { formatSize } from '../format.js';

// Where the data stands, with a button for each loader: the console,
// company and series facts, the game lists, Arcadarr's library and IGDB's
// game details. Admins only (Settings > Game data).

const when = (iso) => (iso ? new Date(iso).toLocaleString() : '');

const count = (n, one, many) => `${n.toLocaleString()} ${n === 1 ? one : many}`;

export function totalsLine(t) {
  return [
    count(t.consoles, 'console', 'consoles'),
    count(t.companies, 'company', 'companies'),
    count(t.series, 'series', 'series'),
    count(t.pictures, 'photo or logo', 'photos and logos'),
  ].join(' · ');
}

export function gamesLine(t) {
  return [count(t.games || 0, 'game', 'games'), count(t.versions || 0, 'version', 'versions')].join(' · ');
}

// One loader: what it last did, its notes, and its button.
function Loader({ source, state, title, children, totals, blocked, labels, read }) {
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
      <h3 id={`data-${source}`} className="font-medium">
        {title}
      </h3>
      {children}
      <p className="text-sm">{totals}</p>
      {running && (
        <p role="status" className="text-sm text-teal">
          {labels.running}: {(last && last.stage) || 'Starting'}…
        </p>
      )}
      {!running && lastOk && (
        <p className="text-sm text-muted">
          {labels.done} {when(lastOk.finished_at)}.
        </p>
      )}
      {!running && last && last.ok === false && (
        <p role="alert" className="text-sm text-danger">
          The last try stopped: {last.error}
        </p>
      )}
      {problems.length > 0 && (
        <details className="text-sm">
          <summary className="cursor-pointer py-3">
            Notes from the last {labels.noun} ({problems.length})
          </summary>
          <ul className="mt-2 list-disc space-y-1 break-words pl-5 text-muted">
            {problems.map((p, i) => (
              <li key={i}>{p}</li>
            ))}
          </ul>
        </details>
      )}
      {blocked && <p className="text-sm text-danger">{blocked}</p>}
      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
      <button type="button" className="btn" onClick={start} disabled={running || starting || Boolean(blocked)}>
        {lastOk ? labels.again : labels.first}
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
      <summary className="cursor-pointer py-3">Matches per console ({rows.length})</summary>
      <ul className="mt-2 space-y-1 text-muted">
        {rows.map((c) => (
          <li key={c.name}>
            <span className="text-ink">{c.name}</span>: {c.matched.toLocaleString()} of {c.games.toLocaleString()}
            {c.near > 0 && <>, {c.near.toLocaleString()} by a similar name</>}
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
  const empty = () => {
    if (!window.confirm('Delete the saved IGDB pictures? Pages fetch them again as they are opened.')) return;
    send('DELETE');
  };

  return (
    <section className="card space-y-3" aria-labelledby="data-igdb-pictures">
      <h3 id="data-igdb-pictures" className="font-medium">
        Pictures from IGDB
      </h3>
      <p className="text-sm text-muted">
        Covers (90×128 in lists, 264×374 on a game&apos;s page) and up to 6 screenshots per game (569×320, or 889×500
        when one is opened). Each is downloaded from IGDB the first time a page shows it, then kept here. Trailers are
        links to YouTube.
      </p>
      <p className="text-sm">
        Saved here: {count(cache.files, 'picture', 'pictures')}
        {cache.files > 0 && <>, {formatSize(cache.bytes)}</>}
      </p>
      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <button type="button" className="btn" aria-pressed={on} disabled={busy} onClick={() => send('PUT', { on: !on })}>
          {on ? 'Turn pictures off' : 'Turn pictures on'}
        </button>
        {cache.files > 0 && (
          <button type="button" className="btn-quiet" disabled={busy} onClick={empty}>
            Empty the picture cache
          </button>
        )}
      </div>
      <p className="text-xs text-muted">Pictures are {on ? 'on' : 'off'}.</p>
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
      <h3 id="data-requestarr" className="font-medium">
        Requests
      </h3>
      <p className="text-sm text-muted">
        “I want this” asks Requestarr for the game as that person, so Requestarr&apos;s approvals and limits apply.
        Link each profile to its Requestarr profile on Profiles; until then it only keeps a wishlist.
      </p>
      {!set && (
        <p className="text-sm text-danger">
          Save Requestarr&apos;s address and a service key above. Until then “I want this” only keeps a wishlist.
        </p>
      )}
      {result && (
        <p role={result.ok ? 'status' : 'alert'} className={`text-sm ${result.ok ? 'text-teal' : 'text-danger'}`}>
          {result.detail}
        </p>
      )}
      <button type="button" className="btn" onClick={check} disabled={!set || busy}>
        Check the connection
      </button>
    </section>
  );
}

export default function DataCard({ pollMs = 2000 }) {
  const [status, setStatus] = useState(null);
  const [error, setError] = useState(null);

  const read = useCallback(() => api('/data/status').then(setStatus), []);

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
    return error ? (
      <p role="alert" className="card text-sm text-danger">
        {error}
      </p>
    ) : (
      <p className="text-sm text-muted">Checking…</p>
    );
  }

  return (
    <div className="space-y-4">
      <Loader
        source="reference"
        state={status.reference}
        title="Consoles, companies and series"
        totals={totalsLine(status.totals)}
        blocked={
          status.contact_set === false
            ? 'Wikimedia asks for a way to reach whoever runs this copy. Add an email address or website under Settings > Connections.'
            : null
        }
        labels={{ running: 'Loading now', done: 'Last loaded', noun: 'load', first: 'Load now', again: 'Refresh now' }}
        read={read}
      >
        <p className="text-sm text-muted">
          Facts come from Wikidata, photos from Wikimedia Commons and short histories from Wikipedia.
          Nothing is downloaded until you load it; after that it refreshes every {status.refresh_days} days.
        </p>
      </Loader>
      {status.games && (
        <Loader
          source="games"
          state={status.games}
          title="Game lists"
          totals={gamesLine(status.totals)}
          blocked={
            status.games.lists_dir_set
              ? null
              : 'Set THEVAULT_LISTS_DIR to the folder that holds the No-Intro and Redump lists, restart The Vault, and come back here.'
          }
          labels={{
            running: 'Reading now',
            done: 'Last read',
            noun: 'reading',
            first: 'Read the lists now',
            again: 'Read them again now',
          }}
          read={read}
        >
          <p className="text-sm text-muted">
            Every game on every console comes from the No-Intro and Redump lists in the lists folder. They are only
            read, never changed, and read again by themselves whenever they change.
          </p>
        </Loader>
      )}
      {status.library && (
        <Loader
          source="library"
          state={status.library}
          title="Arcadarr's library"
          totals={count(status.totals.on_server || 0, 'game on the server', 'games on the server')}
          blocked={
            status.library.arcadarr_set
              ? null
              : "Add Arcadarr's address and API key under Settings > Connections."
          }
          labels={{
            running: 'Reading now',
            done: 'Last read',
            noun: 'reading',
            first: 'Read it now',
            again: 'Read it again now',
          }}
          read={read}
        >
          <p className="text-sm text-muted">
            Which games are on the server comes from Arcadarr, every hour. The Vault only reads it and never changes
            anything there.
          </p>
        </Loader>
      )}
      {status.igdb && (
        <Loader
          source="igdb"
          state={status.igdb}
          title="Game details from IGDB"
          totals={`${(status.totals.with_details || 0).toLocaleString()} of ${(status.totals.games || 0).toLocaleString()} games have details`}
          blocked={
            status.igdb.igdb_set
              ? null
              : "Add your Twitch app's Client ID and secret under Settings > Connections > IGDB (Twitch)."
          }
          labels={{
            running: 'Reading now',
            done: 'Last read',
            noun: 'reading',
            first: 'Read IGDB now',
            again: 'Read it again now',
          }}
          read={read}
        >
          <p className="text-sm text-muted">
            Summaries, genres, companies, series, scores, release dates, screenshots and trailers come from IGDB,
            matched to the games above by name. It starts when the key is saved, then refreshes every{' '}
            {status.refresh_days} days.
          </p>
          <IgdbMatches counts={status.igdb.last_ok && status.igdb.last_ok.counts} />
        </Loader>
      )}
      {status.igdb && <IgdbPictures state={status.igdb} onChange={read} />}
    </div>
  );
}
