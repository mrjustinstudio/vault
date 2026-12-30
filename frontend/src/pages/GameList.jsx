import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router';
import { api } from '../api.js';
import { AREAS, AREA_SHORT, PLAY, PLAY_LABEL, formatNumber } from '../format.js';
import { N, t, tp } from '../i18n.js';
import { Placeholders, RowPlaceholders, SearchBox } from '../searching.jsx';
import { useSearching } from '../useSearching.js';
import { REQUEST_TAG, requestLines } from '../requests.js';
import { pressed } from '../pressed.js';
import { PosterGrid, PosterPlaceholders, ViewSwitch } from '../posters.jsx';
import { useGameView } from '../useGameView.js';
import { Controller } from '../controllers.jsx';
import { styleFor } from '../controllerShapes.js';
import { useUser } from '../user.js';

// A console's games from the No-Intro and Redump lists: by region, A to Z,
// or by a search, a page at a time. Each row says whether you own it, want
// it, or it's on the server, and the list can show just those.

// The region tabs; each one's name is read where it's drawn.
const TABS = ['all', ...Object.keys(AREAS)];
const SHOW = [
  ['all', N('Everything')],
  ['mine', N('Mine')],
  ['missing', N('Missing')],
  ['wanted', N('Wanted')],
];

function query({ region, unlicensed, show, play, letter, q, offset }) {
  const params = new URLSearchParams({ region });
  if (unlicensed) params.set('unlicensed', 'true');
  if (show && show !== 'all') params.set('show', show);
  if (play) params.set('play', play);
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

// Owned, wanted, or on the server, and how a request stands, for a game in
// any list (DESIGN-RULES.md C: the same tags everywhere).
export function OwnTags({ g, console: consoleSlug, rating = true }) {
  const user = useUser();
  const rated = rating && g.play?.rating != null;
  return (
    <>
      {g.request && REQUEST_TAG[g.request.status] && (
        <Tag tone="teal" title={requestLines(g.request).join(' ')}>
          {REQUEST_TAG[g.request.status]}
        </Tag>
      )}
      {g.owned && (
        <Tag tone="copper" title={g.mark === 'own' ? t('You marked it as yours') : t("In the server's library, counted as yours")}>
          {t('Owned')}
        </Tag>
      )}
      {g.wanted && (
        <Tag tone="teal" title={t('On your wishlist')}>
          {t('Wanted')}
        </Tag>
      )}
      {!g.owned && g.server === 'owned' && <Tag title={t("In Arcadarr's library on the server")}>{t('Server')}</Tag>}
      {g.play && PLAY_LABEL[g.play.status] && <Tag title={t('Your play status')}>{PLAY_LABEL[g.play.status]}</Tag>}
      {rated && (
        <Tag title={t('Your rating: {n} out of 100', { n: g.play.rating })}>
          <span className="inline-flex items-center gap-1">
            <Controller style={styleFor(user, g.console?.slug ?? consoleSlug)} size={11} />
            {g.play.rating}
          </span>
        </Tag>
      )}
    </>
  );
}

// A small cover beside a game's name, or an empty space of the same size
// so names line up when some games have no cover.
export function ListCover({ src }) {
  const [failed, setFailed] = useState(false);
  const box = 'h-12 w-[34px] shrink-0 rounded-xs border border-line bg-raised';
  if (!src || failed) return <span aria-hidden="true" className={box} />;
  return (
    <img src={src} alt="" width={90} height={128} loading="lazy" decoding="async" className={`${box} object-cover`}
      onError={() => setFailed(true)} />
  );
}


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
  const [play, setPlay] = useState('');
  const [page, setPage] = useState({ key: null, games: [], total: 0, letters: {}, mine: null });
  // What went wrong, with the list it was for.
  const [failed, setFailed] = useState({ key: null, message: null });
  const [more, setMore] = useState(false);
  const [view, setView] = useGameView();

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

  const filters = { region, unlicensed, show, play, letter, q };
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
        <h2 id="games-title" className="text-lg font-semibold">
          {t('Games')}
        </h2>
        <p className="text-sm text-muted">
          {counts.unlicensed > 0
            ? t('{n} released, plus {unlicensed} unlicensed', { n: formatNumber(counts.all), unlicensed: formatNumber(counts.unlicensed) })
            : t('{n} released', { n: formatNumber(counts.all) })}
        </p>
      </div>

      <div role="group" aria-label={t('Where it came out')} className="flex flex-wrap gap-2">
        {TABS.map((id) => (
          <button key={id} type="button" aria-pressed={region === id} className={pressed(region === id)} onClick={() => pick(setRegion)(id)}>
            {id === 'all' ? t('All') : AREAS[id]} <span className="text-muted">{formatNumber(counts[id] || 0)}</span>
          </button>
        ))}
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <div role="group" aria-label={t('Which games')} className="flex flex-wrap gap-2">
          {SHOW.map(([id, name]) => (
            <button key={id} type="button" aria-pressed={show === id} className={pressed(show === id)} onClick={() => pick(setShow)(id)}>
              {t(name)}
            </button>
          ))}
        </div>
        <label className="flex items-center gap-2 text-sm text-muted">
          {t('Play status')}
          <select value={play} onChange={(e) => pick(setPlay)(e.target.value)} className="field w-auto py-1.5 text-sm text-ink">
            <option value="">{t('Any')}</option>
            {PLAY.map(([id, name]) => (
              <option key={id} value={id}>
                {t(name)}
              </option>
            ))}
          </select>
        </label>
      </div>
      {page.mine && page.mine.all > 0 && (
        <p className="text-sm">
          {region === 'all'
            ? t('You have {mine} of {total}.', {
                mine: <span className="font-semibold text-copper">{formatNumber(page.mine[region] || 0)}</span>,
                total: formatNumber(counts[region] || 0),
              })
            : t('You have {mine} of {total} from {area}.', {
                mine: <span className="font-semibold text-copper">{formatNumber(page.mine[region] || 0)}</span>,
                total: formatNumber(counts[region] || 0),
                area: AREAS[region],
              })}
        </p>
      )}

      <div className="flex flex-wrap items-center gap-3">
        <SearchBox
          label={t("Search this console's games")}
          busy={searching}
          onSearch={() => {
            go();
            setPresses((n) => n + 1);
          }}
          className="min-w-[16rem] flex-1"
          placeholder={t('Search games')}
          value={typed}
          onChange={(e) => setTyped(e.target.value)}
        />
        {counts.unlicensed > 0 && (
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={unlicensed} onChange={(e) => pick(setUnlicensed)(e.target.checked)} />
            {t('Show unlicensed games')}
          </label>
        )}
      </div>

      {Object.keys(page.letters).length > 1 && (
        <nav aria-label={t('Jump to a letter')} className="flex flex-wrap gap-1">
          <button type="button" aria-pressed={!letter} className={pressed(!letter)} onClick={() => setLetter(null)}>
            {t('All')}
          </button>
          {Object.entries(page.letters).map(([l, n]) => (
            <button
              key={l}
              type="button"
              aria-pressed={letter === l}
              aria-label={l === '#' ? t('Numbers and symbols, {n}', { n }) : `${l}, ${n}`}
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
          {view === 'posters' ? <PosterPlaceholders /> : <RowPlaceholders covers={withCovers} />}
        </Placeholders>
      )}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p aria-live="polite" className="text-sm text-muted">
          {loaded &&
            (page.total === 0 ? (q ? t('Nothing found for “{q}”.', { q }) : t('No games match.')) : tp(page.total, '{n} game', '{n} games'))}
        </p>
        <ViewSwitch view={view} onChange={setView} />
      </div>

      {games.length > 0 && view === 'posters' && (
        <PosterGrid
          games={games}
          linkFor={(g) => `/consoles/${slug}/games/${g.slug}`}
          under={(g) => [g.variant, g.regions.map((r) => AREA_SHORT[r]).join(' ')].filter(Boolean).join(' · ')}
        />
      )}
      {games.length > 0 && view === 'list' && (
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
                  <OwnTags g={g} console={slug} />
                  {g.unlicensed && <Tag>{t('Unl')}</Tag>}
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
          {t('Show more ({n} left)', { n: formatNumber(left) })}
        </button>
      )}
    </section>
  );
}
