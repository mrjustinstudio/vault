import { useCallback, useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router';
import { api } from '../api.js';
import { formatDate, formatNumber } from '../format.js';
import { N, t, tp } from '../i18n.js';
import { pressed } from '../pressed.js';
import { Loading } from '../states.jsx';
import { ListCover, OwnTags, Tag } from './GameList.jsx';

// Ready-made lists (services/lists.py): the best of each console, launch
// games, Japan only and four players. The choices live in the address, so
// a list can be linked to (the console pages link here).

const KINDS = [
  ['best', N('Best of each console')],
  ['launch', N('Launch games')],
  ['japan', N('Japan only')],
  ['four', N('Four players')],
];
const ABOUT = {
  best: N('Best score first, from critics and players on IGDB. Only games enough people have rated.'),
  launch: N('Out on the console’s first day in a region. Only when the day itself is known, for the game and the console.'),
  japan: N('Sold only in Japan: no North American or European version.'),
  four: N('Four or more players in the same room.'),
};
const REGIONS = [
  ['na', N('North America')],
  ['eu', N('Europe')],
  ['jp', N('Japan')],
];
const regionName = (id) => t(REGIONS.find(([r]) => r === id)?.[1] ?? id);
const PAGE = 50;

const where = (g) => `/consoles/${g.console.slug}/games/${g.slug}`;

function Row({ g, kind, n }) {
  return (
    <li className="card flex gap-3">
      {kind === 'best' && <span className="w-8 shrink-0 pt-1 text-right text-sm text-muted tabular-nums">{n}</span>}
      <ListCover src={g.cover} />
      <div className="min-w-0 flex-1 space-y-2">
        <div>
          <Link to={where(g)} className="tap font-medium break-words hover:text-copper">
            {g.title}
          </Link>
          <p className="text-xs text-muted">
            {[g.console.short_name || g.console.name, g.variant, g.year].filter(Boolean).join(' · ')}
          </p>
          {g.consoles?.length > 1 && (
            <p className="text-xs text-muted">
              {t('Also on')}{' '}
              {g.consoles
                .filter((c) => c.slug !== g.console.slug)
                .map((c, i) => (
                  <span key={c.slug}>
                    {i > 0 && ', '}
                    <Link to={`/consoles/${c.slug}/games/${c.game}`} className="tap underline underline-offset-2 hover:text-copper">
                      {c.short_name || c.name}
                    </Link>
                  </span>
                ))}
            </p>
          )}
        </div>
        {kind === 'launch' && g.launch?.length > 0 && (
          <p className="text-sm">
            {g.launch.map((l) => t('{region}: {day}', { region: regionName(l.region), day: formatDate(l.day) })).join(' · ')}
          </p>
        )}
        <div className="flex flex-wrap items-center gap-2">
          {g.score != null && <Tag tone="copper">{t('Score {n}', { n: g.score })}</Tag>}
          <OwnTags g={g} console={g.console.slug} />
        </div>
      </div>
    </li>
  );
}

export default function Lists() {
  const [params, setParams] = useSearchParams();
  const kind = KINDS.some(([k]) => k === params.get('l')) ? params.get('l') : 'best';
  const consoleSlug = params.get('c') || '';
  const region = params.get('r') || '';
  const minRatings = params.get('min') ?? '10';
  const have = params.get('have') === 'ours' ? 'ours' : 'all';
  const [choices, setChoices] = useState(null);

  const query = useCallback(
    (offset) => {
      const q = new URLSearchParams({ limit: String(PAGE), offset: String(offset), have });
      if (consoleSlug) q.set('console', consoleSlug);
      if (kind === 'launch' && region) q.set('region', region);
      if (kind === 'best') q.set('min_ratings', minRatings);
      return `/lists/${kind}?${q}`;
    },
    [kind, consoleSlug, region, minRatings, have],
  );
  const ask = query(0);
  // Kept with what was asked, so a new ask starts afresh.
  const [got, setGot] = useState({ key: null, page: null, error: null });
  const [more, setMore] = useState(false);
  const page = got.key === ask ? got.page : null;
  const error = got.key === ask ? got.error : null;

  useEffect(() => {
    let live = true;
    api(ask)
      .then((d) => live && setGot({ key: ask, page: d, error: null }))
      .catch((err) => live && setGot({ key: ask, page: null, error: err.message }));
    return () => {
      live = false;
    };
  }, [ask]);

  useEffect(() => {
    api('/lists')
      .then(setChoices)
      .catch(() => setChoices(null));
  }, []);

  const set = (change) => {
    const next = new URLSearchParams(params);
    for (const [k, v] of Object.entries(change)) {
      if (v === '' || v == null) next.delete(k);
      else next.set(k, v);
    }
    setParams(next, { replace: true });
  };

  const showMore = async () => {
    setMore(true);
    try {
      const d = await api(query(page.games.length));
      setGot((s) => ({ ...s, page: { ...d, games: [...s.page.games, ...d.games] } }));
    } catch (err) {
      setGot((s) => ({ ...s, error: err.message }));
    } finally {
      setMore(false);
    }
  };

  const chosen = choices?.consoles.find((c) => c.slug === consoleSlug);
  const launchDays = chosen
    ? REGIONS.filter(([r]) => chosen.launch[r]).map(([r]) => ({ region: r, day: chosen.launch[r] }))
    : [];

  return (
    <div className="space-y-5">
      <div>
        <p className="shelfmark">{t('Browse')}</p>
        <h1 className="mt-1 text-2xl font-semibold">{t('Lists')}</h1>
      </div>

      <div role="group" aria-label={t('Which list')} className="flex flex-wrap gap-2">
        {KINDS.map(([id, name]) => (
          <button key={id} type="button" aria-pressed={kind === id} className={pressed(kind === id)}
            onClick={() => set({ l: id === 'best' ? '' : id })}>
            {t(name)}
          </button>
        ))}
      </div>
      <p className="max-w-prose text-sm text-muted">{t(ABOUT[kind])}</p>

      <div className="flex flex-wrap items-end gap-4">
        <div>
          <label htmlFor="lists-console" className="block text-sm text-muted">
            {t('Console')}
          </label>
          <select id="lists-console" className="field w-auto" value={consoleSlug} onChange={(e) => set({ c: e.target.value })}>
            <option value="">{t('All consoles')}</option>
            {(choices?.consoles ?? []).map((c) => (
              <option key={c.slug} value={c.slug}>
                {c.name}
              </option>
            ))}
          </select>
        </div>
        {kind === 'best' && (
          <div>
            <label htmlFor="lists-min" className="block text-sm text-muted">
              {t('Rated by at least')}
            </label>
            <select id="lists-min" className="field w-auto" value={minRatings} onChange={(e) => set({ min: e.target.value === '10' ? '' : e.target.value })}>
              {(choices?.min_ratings ?? [0, 10, 25, 50, 100]).map((n) => (
                <option key={n} value={String(n)}>
                  {n === 0 ? t('Anyone') : tp(n, '{n} person', '{n} people', { n: formatNumber(n) })}
                </option>
              ))}
            </select>
          </div>
        )}
        {kind === 'launch' && (
          <div>
            <label htmlFor="lists-region" className="block text-sm text-muted">
              {t('Region')}
            </label>
            <select id="lists-region" className="field w-auto" value={region} onChange={(e) => set({ r: e.target.value })}>
              <option value="">{t('Any region')}</option>
              {REGIONS.map(([id, name]) => (
                <option key={id} value={id}>
                  {t(name)}
                </option>
              ))}
            </select>
          </div>
        )}
        <div>
          <label htmlFor="lists-have" className="block text-sm text-muted">
            {t('Games')}
          </label>
          <select id="lists-have" className="field w-auto" value={have} onChange={(e) => set({ have: e.target.value === 'all' ? '' : e.target.value })}>
            <option value="all">{t('Everything')}</option>
            <option value="ours">{t('What we have')}</option>
          </select>
        </div>
      </div>

      {kind === 'launch' && chosen && (
        <p className="text-sm text-muted">
          {launchDays.some((l) => l.day.length === 10)
            ? t('{console} came out: {days}.', {
                console: chosen.name,
                days: launchDays.map((l) => t('{region}: {day}', { region: regionName(l.region), day: formatDate(l.day) })).join(' · '),
              })
            : t('The day {console} came out isn’t known to the day, so there’s no launch list for it yet.', { console: chosen.name })}
        </p>
      )}

      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
      {!page && !error && <Loading />}
      {page && page.games.length === 0 && <p className="text-sm text-muted">{t('No games on this list.')}</p>}
      {page && page.games.length > 0 && (
        <>
          <p className="text-sm text-muted">{tp(page.total, '{n} game', '{n} games', { n: formatNumber(page.total) })}</p>
          <ol aria-label={t('Lists')} className="grid gap-3 lg:grid-cols-2">
            {page.games.map((g, i) => (
              <Row key={where(g)} g={g} kind={kind} n={i + 1} />
            ))}
          </ol>
        </>
      )}
      {page && page.games.length < page.total && (
        <button type="button" className="btn-quiet" disabled={more} onClick={showMore}>
          {more ? t('Loading…') : t('More games')}
        </button>
      )}
    </div>
  );
}
