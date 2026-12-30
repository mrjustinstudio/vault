import { useEffect, useState } from 'react';
import { Link } from 'react-router';
import { api } from '../api.js';
import { AREAS, AREA_SHORT, PLAY, PLAY_LABEL, formatNumber } from '../format.js';
import { N, t, tp } from '../i18n.js';
import { OwnTags, Tag } from './GameList.jsx';
import { pressed } from '../pressed.js';
import { PosterGrid, ViewSwitch } from '../posters.jsx';
import { useGameView } from '../useGameView.js';
import { EmptyState, Loading } from '../states.jsx';
import { MyGamesIcon } from '../icons.jsx';
import { RatingShown } from '../controllers.jsx';
import { styleFor } from '../controllerShapes.js';
import { useUser } from '../user.js';

// Your collection, your wishlist and where you are with games, console by
// console.

const LISTS = [['own', N('Owned')], ['want', N('Wanted')], ...PLAY, ['rated', N('Rated')]];

function path(which, consoleSlug, offset) {
  const params = new URLSearchParams({ list: which });
  if (consoleSlug) params.set('console', consoleSlug);
  if (offset) params.set('offset', String(offset));
  return `/me/games?${params}`;
}

// How many games are on a list: Owned and Wanted, then the play lists.
const listCount = (page, id) =>
  id === 'rated' ? (page.rated_count ?? 0) : (page.mark_counts?.[id] ?? page.play_counts?.[id] ?? 0);

export default function MyGames() {
  const user = useUser();
  const [view, setView] = useGameView();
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
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="shelfmark">{t('Yours')}</p>
          <h1 className="mt-1 text-2xl font-semibold">{t('My games')}</h1>
        </div>
        <Link to="/rate" className="btn-quiet">
          {t('Rate games you know')}
        </Link>
      </div>

      <div role="group" aria-label={t('Which list')} className="flex flex-wrap gap-2">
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
            {t(name)}
            {loaded && listCount(page, id) > 0 && (
              <span className="ml-1 text-muted">{formatNumber(listCount(page, id))}</span>
            )}
          </button>
        ))}
      </div>

      {loaded && which === 'own' && page.server_games_mine && (
        <p className="text-sm text-muted">
          {t("Games in the server's library count as yours. You can change that on {page}.", {
            page: (
              <Link to="/account" className="text-copper underline underline-offset-2 hover:decoration-2">
                {t('My account')}
              </Link>
            ),
          })}
        </p>
      )}

      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
      {!loaded && !error && <Loading shape="rows" />}

      {loaded && page.consoles.length > 1 && (
        <div role="group" aria-label={t('Console')} className="flex flex-wrap gap-2">
          <button type="button" aria-pressed={!consoleSlug} className={pressed(!consoleSlug)} onClick={() => setConsole(null)}>
            {t('All')} <span className="text-muted">{formatNumber(all)}</span>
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
              {c.short_name} <span className="text-muted">{formatNumber(c.count)}</span>
            </button>
          ))}
        </div>
      )}

      {loaded && page.total === 0 && which === 'rated' && (
        <EmptyState
          icon={MyGamesIcon}
          action={
            <Link to="/rate" className="btn">
              {t('Rate games you know')}
            </Link>
          }
        >
          {t('Nothing rated yet. Rate a game on its page, or rate a few you know in a minute.')}
        </EmptyState>
      )}
      {loaded && page.total === 0 && which !== 'rated' && (
        <EmptyState
          icon={MyGamesIcon}
          action={
            <Link to="/consoles" className="btn">
              {t('Browse consoles')}
            </Link>
          }
        >
          {t('Nothing here yet. Open a game and press “{button}”.', {
            button: which === 'own' ? t('I own this') : which === 'want' ? t('I want this') : PLAY_LABEL[which],
          })}
        </EmptyState>
      )}
      {loaded && page.total > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p aria-live="polite" className="text-sm text-muted">
            {tp(page.total, '{n} game', '{n} games')}
          </p>
          <ViewSwitch view={view} onChange={setView} />
        </div>
      )}

      {loaded && page.games.length > 0 && view === 'posters' && (
        <PosterGrid
          games={page.games}
          linkFor={(g) => `/consoles/${g.console.slug}/games/${g.slug}`}
          under={(g) =>
            [g.console.short_name, g.variant, g.play?.rating != null && t('{n} out of 100', { n: g.play.rating })]
              .filter(Boolean)
              .join(' · ')
          }
        />
      )}
      {loaded && page.games.length > 0 && view === 'list' && (
        <ul className="divide-y divide-line rounded-lg border border-line bg-panel">
          {page.games.map((g) => (
            <li key={`${g.console.slug}/${g.slug}`}>
              <Link
                to={`/consoles/${g.console.slug}/games/${g.slug}`}
                className="flex items-center justify-between gap-3 px-4 py-2.5 hover:bg-raised"
              >
                <span className="min-w-0">
                  {g.title}
                  {g.variant && <span className="ml-2 text-xs text-muted">{g.variant}</span>}
                  {g.play?.rating != null && (
                    <RatingShown rating={g.play.rating} style={styleFor(user, g.console.slug)} size={14} className="ml-2 align-middle" />
                  )}
                </span>
                <span className="flex shrink-0 flex-wrap justify-end gap-1">
                  <OwnTags g={g} rating={false} />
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
          {t('Show more ({n} left)', { n: formatNumber(left) })}
        </button>
      )}
    </div>
  );
}
