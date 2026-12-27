import { useEffect, useState } from 'react';
import { Link } from 'react-router';
import { api } from '../api.js';
import { AREAS, AREA_SHORT } from '../format.js';
import { OwnTags, Tag, pressed } from './GameList.jsx';
import { REQUEST_TAG, requestLines } from './GamePage.jsx';

// Your collection and your wishlist, console by console.

const LISTS = [
  ['own', 'Owned'],
  ['want', 'Wanted'],
];

function path(which, consoleSlug, offset) {
  const params = new URLSearchParams({ list: which });
  if (consoleSlug) params.set('console', consoleSlug);
  if (offset) params.set('offset', String(offset));
  return `/me/games?${params}`;
}

export default function MyGames() {
  const [which, setWhich] = useState('own');
  const [consoleSlug, setConsole] = useState(null);
  const [page, setPage] = useState(null);
  const [error, setError] = useState(null);
  const [more, setMore] = useState(false);
  const key = path(which, consoleSlug, 0);

  useEffect(() => {
    let live = true;
    setError(null);
    api(key)
      .then((d) => live && setPage({ ...d, key }))
      .catch((err) => live && setError(err.message));
    return () => {
      live = false;
    };
  }, [key]);

  const showMore = async () => {
    setMore(true);
    try {
      const d = await api(path(which, consoleSlug, page.games.length));
      setPage((p) => ({ ...p, games: [...p.games, ...d.games] }));
    } catch (err) {
      setError(err.message);
    } finally {
      setMore(false);
    }
  };

  const loaded = page && page.key === key;
  const all = loaded ? page.consoles.reduce((n, c) => n + c.count, 0) : 0;
  const left = loaded ? page.total - page.games.length : 0;

  return (
    <div className="space-y-5">
      <div>
        <p className="shelfmark">Yours</p>
        <h2 className="mt-1 text-2xl font-semibold">My games</h2>
      </div>

      <div role="group" aria-label="Which list" className="flex flex-wrap gap-2">
        {LISTS.map(([id, name]) => (
          <button
            key={id}
            type="button"
            aria-pressed={which === id}
            className={pressed(which === id)}
            onClick={() => {
              setWhich(id);
              setConsole(null);
            }}
          >
            {name}
          </button>
        ))}
      </div>

      {loaded && which === 'own' && page.server_games_mine && (
        <p className="text-sm text-muted">
          Games in the server&apos;s library count as yours. You can change that on{' '}
          <Link to="/account" className="text-copper hover:underline">
            My account
          </Link>
          .
        </p>
      )}

      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
      {!loaded && !error && <p className="text-sm text-muted">Loading…</p>}

      {loaded && page.consoles.length > 1 && (
        <div role="group" aria-label="Console" className="flex flex-wrap gap-2">
          <button type="button" aria-pressed={!consoleSlug} className={pressed(!consoleSlug)} onClick={() => setConsole(null)}>
            All <span className="text-muted">{all.toLocaleString()}</span>
          </button>
          {page.consoles.map((c) => (
            <button
              key={c.slug}
              type="button"
              aria-pressed={consoleSlug === c.slug}
              className={pressed(consoleSlug === c.slug)}
              title={c.name}
              onClick={() => setConsole(c.slug)}
            >
              {c.short_name} <span className="text-muted">{c.count.toLocaleString()}</span>
            </button>
          ))}
        </div>
      )}

      {loaded && page.total === 0 && (
        <p className="text-sm text-muted">
          Nothing here yet. Open a game and press “{which === 'own' ? 'I own this' : 'I want this'}”.
        </p>
      )}
      {loaded && page.total > 0 && (
        <p aria-live="polite" className="text-sm text-muted">
          {page.total.toLocaleString()} {page.total === 1 ? 'game' : 'games'}
        </p>
      )}

      {loaded && page.games.length > 0 && (
        <ul className="divide-y divide-line rounded-lg border border-line bg-panel">
          {page.games.map((g) => (
            <li key={`${g.console.slug}/${g.slug}`}>
              <Link
                to={`/consoles/${g.console.slug}/games/${g.slug}`}
                className="flex items-center justify-between gap-3 px-4 py-2.5 hover:bg-raised"
              >
                <span>
                  {g.title}
                  {g.variant && <span className="ml-2 text-xs text-muted">{g.variant}</span>}
                </span>
                <span className="flex shrink-0 flex-wrap justify-end gap-1">
                  {g.request && REQUEST_TAG[g.request.status] && (
                    <Tag tone="teal" title={requestLines(g.request).join(' ')}>
                      {REQUEST_TAG[g.request.status]}
                    </Tag>
                  )}
                  <OwnTags g={g} />
                  <Tag title={g.console.name}>{g.console.short_name}</Tag>
                  {g.regions.map((r) => (
                    <Tag key={r} title={AREAS[r]}>
                      {AREA_SHORT[r]}
                    </Tag>
                  ))}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}

      {loaded && left > 0 && (
        <button type="button" className="btn-quiet" onClick={showMore} disabled={more}>
          Show more ({left.toLocaleString()} left)
        </button>
      )}
    </div>
  );
}
