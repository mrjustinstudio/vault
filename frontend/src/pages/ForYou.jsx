import { useCallback, useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router';
import { api } from '../api.js';
import { formatNumber } from '../format.js';
import { N, t, tp } from '../i18n.js';
import { pressed } from '../pressed.js';
import { Loading } from '../states.jsx';
import { ListCover, OwnTags } from './GameList.jsx';
import { WhoIsPlaying } from './Play.jsx';
import { reasonText } from '../suggestions.js';

// For you and Worth looking for: suggestions worked out on this server from
// the person's own ratings (services/suggesting.py), each saying why.
// Nothing about anyone's taste leaves the server.

const KINDS = [
  ['for_you', N('For you')],
  ['worth', N('Worth looking for')],
];
const PAGE = 24;

const where = (g) => `/consoles/${g.console.slug}/games/${g.slug}`;

function Card({ g, kind, onGone }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [wanted, setWanted] = useState(g.wanted);

  const run = async (work) => {
    setBusy(true);
    setError(null);
    try {
      await work();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };
  const notForMe = () =>
    run(async () => {
      await api(`${where(g)}/hide`, { method: 'PUT', body: { kind: 'not_for_me' } });
      onGone(g);
    });
  const want = () =>
    run(async () => {
      const r = await api(`${where(g)}/mark`, { method: 'PUT', body: { mark: wanted ? null : 'want' } });
      setWanted(r.wanted);
    });

  return (
    <li className="card flex gap-3">
      <ListCover src={g.cover} />
      <div className="min-w-0 flex-1 space-y-2">
        <div>
          <Link to={where(g)} className="tap font-medium break-words hover:text-copper">
            {g.title}
          </Link>
          <p className="text-xs text-muted">{[g.console.short_name || g.console.name, g.variant].filter(Boolean).join(' · ')}</p>
        </div>
        <p className="text-sm">{reasonText(g.reason)}</p>
        <div className="flex flex-wrap items-center gap-2">
          <OwnTags g={{ ...g, wanted }} console={g.console.slug} />
          {kind === 'worth' && (
            <button type="button" className={pressed(wanted)} aria-pressed={wanted} disabled={busy} onClick={want}>
              {t('I want this')}
            </button>
          )}
          <button type="button" className="btn-quiet" disabled={busy} onClick={notForMe}>
            {t('Not for me')}
          </button>
        </div>
        {error && (
          <p role="alert" className="text-sm text-danger">
            {error}
          </p>
        )}
      </div>
    </li>
  );
}

export default function ForYou() {
  const [params, setParams] = useSearchParams();
  const kind = params.get('k') === 'worth' ? 'worth' : 'for_you';
  const [who, setWho] = useState([]);
  const [people, setPeople] = useState(null);
  const ask = `${kind}|${who.join(',')}`;
  // Kept with what was asked, so a new ask starts afresh.
  const [got, setGot] = useState({ key: null, page: null, error: null });
  const [more, setMore] = useState(false);
  const page = got.key === ask ? got.page : null;
  const error = got.key === ask ? got.error : null;

  const load = useCallback(
    (offset) => {
      const q = new URLSearchParams({ kind, limit: String(PAGE), offset: String(offset) });
      for (const id of who) q.append('with', String(id));
      return api(`/suggestions?${q}`);
    },
    [kind, who],
  );

  useEffect(() => {
    let live = true;
    load(0)
      .then((d) => live && setGot({ key: ask, page: d, error: null }))
      .catch((err) => live && setGot({ key: ask, page: null, error: err.message }));
    return () => {
      live = false;
    };
  }, [load, ask]);

  useEffect(() => {
    api('/play/people')
      .then(setPeople)
      .catch(() => setPeople(null));
  }, []);

  const setPage = (update) => setGot((g) => ({ ...g, page: update(g.page) }));
  const gone = useCallback(
    (g) =>
      setGot((s) =>
        s.page
          ? {
              ...s,
              page: {
                ...s.page,
                total: s.page.total - 1,
                set_aside: s.page.set_aside + 1,
                games: s.page.games.filter((x) => x !== g),
              },
            }
          : s,
      ),
    [],
  );

  const showMore = async () => {
    setMore(true);
    try {
      const d = await load(page.games.length);
      setPage((p) => ({ ...d, games: [...p.games, ...d.games.filter((g) => !p.games.some((x) => where(x) === where(g)))] }));
    } catch (err) {
      setGot((s) => ({ ...s, error: err.message }));
    } finally {
      setMore(false);
    }
  };

  const bringBack = async () => {
    try {
      await api('/suggestions/not-for-me', { method: 'DELETE' });
      const d = await load(0);
      setGot({ key: ask, page: d, error: null });
    } catch (err) {
      setGot((s) => ({ ...s, error: err.message }));
    }
  };

  const notCounted = page ? page.with.filter((p) => !p.counted) : [];

  return (
    <div className="space-y-5">
      <div>
        <p className="shelfmark">{t('Yours')}</p>
        <h1 className="mt-1 text-2xl font-semibold">{t('For you')}</h1>
        <p className="mt-2 max-w-prose text-sm text-muted">
          {t('Suggestions from your own ratings, worked out on this server. Nothing about your taste leaves it, and no outside service is asked.')}
        </p>
      </div>

      <div role="group" aria-label={t('Which suggestions')} className="flex flex-wrap gap-2">
        {KINDS.map(([id, name]) => (
          <button key={id} type="button" aria-pressed={kind === id} className={pressed(kind === id)}
            onClick={() => setParams(id === 'worth' ? { k: 'worth' } : {}, { replace: true })}>
            {t(name)}
          </button>
        ))}
      </div>
      <p className="text-sm text-muted">
        {kind === 'for_you'
          ? t('Games someone here has, on a shelf or on the server, that you haven’t played.')
          : t('Games nobody here has yet.')}
      </p>

      <WhoIsPlaying people={people} chosen={who} onChange={setWho} />

      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
      {!page && !error && <Loading />}

      {page && !page.enough && (
        <div className="card space-y-2">
          <p className="text-sm">
            {tp(page.needed, 'Rate at least {n} game and these become yours.', 'Rate at least {n} games and these become yours.')}{' '}
            {t('You’ve rated {n}.', { n: page.rated })}{' '}
            {page.games.length > 0 && t('Until then, these are the games players rate best.')}
          </p>
          <Link to="/rate" className="btn">
            {t('Rate games you know')}
          </Link>
        </div>
      )}
      {notCounted.length > 0 && (
        <p className="text-sm text-muted">
          {t('Only the taste of people who share their ratings, with five or more, is counted. Not counted: {names}.', {
            names: notCounted.map((p) => p.name).join(', '),
          })}
        </p>
      )}

      {page && page.games.length === 0 && <p className="text-sm text-muted">{t('Nothing to suggest here yet.')}</p>}
      {page && page.games.length > 0 && (
        <>
          <p className="text-sm text-muted">{tp(page.total, '{n} suggestion', '{n} suggestions', { n: formatNumber(page.total) })}</p>
          <ul aria-label={t('Suggestions')} className="grid gap-3 lg:grid-cols-2">
            {page.games.map((g) => (
              <Card key={`${kind}/${where(g)}`} g={g} kind={kind} onGone={gone} />
            ))}
          </ul>
        </>
      )}
      {page && page.games.length < page.total && (
        <button type="button" className="btn-quiet" disabled={more} onClick={showMore}>
          {more ? t('Loading…') : t('More suggestions')}
        </button>
      )}
      {page && page.set_aside > 0 && (
        <button type="button" className="btn-quiet" onClick={bringBack}>
          {t('Bring back games I said weren’t for me ({n})', { n: formatNumber(page.set_aside) })}
        </button>
      )}
    </div>
  );
}
