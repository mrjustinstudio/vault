import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router';
import { api } from '../api.js';
import { AREAS, AREA_SHORT } from '../format.js';
import { Placeholders, RowPlaceholders, SearchBox } from '../searching.jsx';
import { useSearching } from '../useSearching.js';

// A console's games from the No-Intro and Redump lists: by region, A to Z,
// or by a search, a page at a time. Each row says whether you own it, want
// it, or it's on the server, and the list can show just those.

const TABS = [['all', 'All'], ...Object.entries(AREAS)];
const SHOW = [
  ['all', 'Everything'],
  ['mine', 'Mine'],
  ['missing', 'Missing'],
  ['wanted', 'Wanted'],
];

function query({ region, unlicensed, show, letter, q, offset }) {
  const params = new URLSearchParams({ region });
  if (unlicensed) params.set('unlicensed', 'true');
  if (show && show !== 'all') params.set('show', show);
  if (letter) params.set('letter', letter);
  if (q) params.set('q', q);
  if (offset) params.set('offset', String(offset));
  return `?${params}`;
}

export function Tag({ children, title, tone }) {
  const colors = tone === 'copper' ? 'border-copper text-copper' : tone === 'teal' ? 'border-teal text-teal' : 'border-line text-muted';
  return (
    <span title={title} className={`rounded-sm border px-1.5 py-0.5 font-mono text-[11px] ${colors}`}>
      {children}
    </span>
  );
}

// Owned, wanted, or on the server, for a game in any list.
export function OwnTags({ g }) {
  return (
    <>
      {g.owned && (
        <Tag tone="copper" title={g.mark === 'own' ? 'You marked it as yours' : "In the server's library, counted as yours"}>
          Owned
        </Tag>
      )}
      {g.wanted && (
        <Tag tone="teal" title="On your wishlist">
          Wanted
        </Tag>
      )}
      {!g.owned && g.server === 'owned' && <Tag title="In Arcadarr's library on the server">Server</Tag>}
    </>
  );
}

// A small cover beside a game's name, or an empty space of the same size
// so names line up when some games have no cover.
function ListCover({ src }) {
  const [failed, setFailed] = useState(false);
  const box = 'h-12 w-[34px] shrink-0 rounded-xs border border-line bg-raised';
  if (!src || failed) return <span aria-hidden="true" className={box} />;
  return (
    <img src={src} alt="" width={90} height={128} loading="lazy" decoding="async" className={`${box} object-cover`}
      onError={() => setFailed(true)} />
  );
}

export const pressed = (on) =>
  `rounded-md border px-3 py-1.5 text-sm ${on ? 'border-copper bg-raised text-ink' : 'border-line text-muted hover:text-ink'}`;

export default function GameList({ slug, counts }) {
  const [region, setRegion] = useState('all');
  const [letter, setLetter] = useState(null);
  const [typed, setTyped] = useState('');
  const [q, setQ] = useState('');
  // Counts the searches, so one with the same words is still a new one, and
  // how often Search was pressed, so each press shows.
  const [searches, setSearches] = useState(0);
  const [presses, setPresses] = useState(0);
  const [unlicensed, setUnlicensed] = useState(false);
  const [show, setShow] = useState('all');
  const [page, setPage] = useState({ key: null, games: [], total: 0, letters: {}, mine: null });
  // What went wrong, with the list it was for.
  const [failed, setFailed] = useState({ key: null, message: null });
  const [more, setMore] = useState(false);

  // A new search starts from the whole alphabet.
  const want = typed.trim();
  const go = useCallback(() => {
    setQ(want);
    setLetter(null);
    setSearches((n) => n + 1);
  }, [want]);

  // Search after a short pause in typing, not on every key.
  useEffect(() => {
    if (want === q) return undefined;
    const timer = setTimeout(go, 300);
    return () => clearTimeout(timer);
  }, [want, q, go]);

  const filters = { region, unlicensed, show, letter, q };
  const first = query({ ...filters, offset: 0 });
  const key = `${searches} ${first}`;

  useEffect(() => {
    let live = true;
    setFailed({ key: null, message: null });
    api(`/consoles/${slug}/games${first}`)
      .then((d) => live && setPage({ key, games: d.games, total: d.total, letters: d.letters, mine: d.mine }))
      .catch((err) => live && setFailed({ key, message: err.message }));
    return () => {
      live = false;
    };
  }, [slug, first, key]);

  const showMore = async () => {
    setMore(true);
    try {
      const d = await api(`/consoles/${slug}/games${query({ ...filters, offset: page.games.length })}`);
      // Not onto another list, when a new search started meanwhile.
      setPage((p) => (p.key === key ? { ...p, games: [...p.games, ...d.games] } : p));
    } catch (err) {
      setFailed({ key, message: err.message });
    } finally {
      setMore(false);
    }
  };

  const pick = (setter) => (value) => {
    setter(value);
    setLetter(null);
  };
  // Working from the first key typed until that list is here. A search
  // clears the last list at once; a region or a letter leaves it until the
  // placeholders take its place.
  const failure = want === q && failed.key === key ? failed.message : null;
  const here = want === q && page.key === key;
  const { busy, waiting, slow } = useSearching(!here && !failure, `${presses} ${want}`, want !== '');
  const error = busy ? null : failure;
  const loaded = here && !busy;
  const searching = busy && want !== '';
  const games = loaded || (busy && !searching && !waiting) ? page.games : [];
  const left = page.total - page.games.length;
  // Pictures are on when any game on the page has a cover.
  const withCovers = page.games.some((g) => g.cover);

  return (
    <section className="space-y-3" aria-labelledby="games-title">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 id="games-title" className="text-lg font-semibold">
          Games
        </h3>
        <p className="text-sm text-muted">
          {counts.all.toLocaleString()} released
          {counts.unlicensed > 0 && `, plus ${counts.unlicensed.toLocaleString()} unlicensed`}
        </p>
      </div>

      <div role="group" aria-label="Where it came out" className="flex flex-wrap gap-2">
        {TABS.map(([id, name]) => (
          <button key={id} type="button" aria-pressed={region === id} className={pressed(region === id)} onClick={() => pick(setRegion)(id)}>
            {name} <span className="text-muted">{(counts[id] || 0).toLocaleString()}</span>
          </button>
        ))}
      </div>

      <div role="group" aria-label="Which games" className="flex flex-wrap gap-2">
        {SHOW.map(([id, name]) => (
          <button key={id} type="button" aria-pressed={show === id} className={pressed(show === id)} onClick={() => pick(setShow)(id)}>
            {name}
          </button>
        ))}
      </div>
      {page.mine && page.mine.all > 0 && (
        <p className="text-sm">
          You have <span className="font-semibold text-copper">{(page.mine[region] || 0).toLocaleString()}</span> of{' '}
          {(counts[region] || 0).toLocaleString()}
          {region !== 'all' && ` from ${AREAS[region]}`}.
        </p>
      )}

      <div className="flex flex-wrap items-center gap-3">
        <SearchBox
          label="Search this console's games"
          busy={searching}
          onSearch={() => {
            go();
            setPresses((n) => n + 1);
          }}
          className="min-w-[16rem] flex-1"
          placeholder="Search games"
          value={typed}
          onChange={(e) => setTyped(e.target.value)}
        />
        {counts.unlicensed > 0 && (
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={unlicensed} onChange={(e) => pick(setUnlicensed)(e.target.checked)} />
            Show unlicensed games
          </label>
        )}
      </div>

      {Object.keys(page.letters).length > 1 && (
        <nav aria-label="Jump to a letter" className="flex flex-wrap gap-1">
          <button type="button" aria-pressed={!letter} className={pressed(!letter)} onClick={() => setLetter(null)}>
            All
          </button>
          {Object.entries(page.letters).map(([l, n]) => (
            <button
              key={l}
              type="button"
              aria-pressed={letter === l}
              aria-label={l === '#' ? `Numbers and symbols, ${n}` : `${l}, ${n}`}
              className={`${pressed(letter === l)} min-w-[2.25rem] px-2`}
              onClick={() => setLetter(l)}
            >
              {l}
            </button>
          ))}
        </nav>
      )}

      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
      {busy && (
        <Placeholders words={want} waiting={waiting} slow={slow}>
          <RowPlaceholders covers={withCovers} />
        </Placeholders>
      )}
      {loaded && (
        <p aria-live="polite" className="text-sm text-muted">
          {page.total === 0 ? (q ? `Nothing found for “${q}”.` : 'No games match.') : `${page.total.toLocaleString()} ${page.total === 1 ? 'game' : 'games'}`}
        </p>
      )}

      {games.length > 0 && (
        <ul className="divide-y divide-line rounded-lg border border-line bg-panel">
          {games.map((g) => (
            <li key={g.slug}>
              <Link to={`/consoles/${slug}/games/${g.slug}`} className="flex items-center justify-between gap-3 px-4 py-2.5 hover:bg-raised">
                <span className="flex min-w-0 items-center gap-3">
                  {withCovers && <ListCover src={g.cover} />}
                  <span className="min-w-0">
                    {g.title}
                    {g.variant && <span className="ml-2 text-xs text-muted">{g.variant}</span>}
                  </span>
                </span>
                <span className="flex shrink-0 flex-wrap justify-end gap-1">
                  <OwnTags g={g} />
                  {g.unlicensed && <Tag>Unl</Tag>}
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
    </section>
  );
}
