import { useCallback, useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router';
import { api } from '../api.js';
import { formatNumber } from '../format.js';
import { t, tp } from '../i18n.js';
import { pressed } from '../pressed.js';
import { RatingPicker } from '../controllers.jsx';
import { styleFor } from '../controllerShapes.js';
import { useUser } from '../user.js';
import { Loading } from '../states.jsx';
import { ListCover } from './GameList.jsx';

// Rate games you know: well-known games from the consoles picked (the
// address keeps them), to rate a few quickly. Rated and skipped games don't
// come again (api/rate.py). Ratings are private unless the person shares
// them on My account.

function Card({ g, style, onDone }) {
  const [rating, setRating] = useState(g.play?.rating ?? null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const where = `/consoles/${g.console.slug}/games/${g.slug}`;

  const rate = useCallback(
    async (value) => {
      setBusy(true);
      setError(null);
      try {
        const r = await api(`${where}/rating`, { method: 'PUT', body: { rating: value } });
        setRating(r.play?.rating ?? null);
        onDone(g, r.play?.rating != null ? 'rated' : null);
      } catch (err) {
        setError(err.message);
      } finally {
        setBusy(false);
      }
    },
    [where, g, onDone],
  );

  const skip = async () => {
    setBusy(true);
    setError(null);
    try {
      await api(`${where}/hide`, { method: 'PUT', body: { kind: 'skip' } });
      onDone(g, 'skipped');
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  };

  return (
    <li className="card space-y-2">
      <div className="flex items-center gap-3">
        <ListCover src={g.cover} />
        <div className="min-w-0">
          <Link to={where} className="tap font-medium break-words hover:text-copper">
            {g.title}
          </Link>
          <p className="text-xs text-muted">{[g.console.name, g.variant].filter(Boolean).join(' · ')}</p>
        </div>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <RatingPicker value={rating} style={style} busy={busy} exact={false} onChange={rate} label={t('Your rating for {game}', { game: g.title })} />
        {rating == null && (
          <button type="button" className="btn-quiet" disabled={busy} onClick={skip}>
            {t("I haven't played it")}
          </button>
        )}
      </div>
      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
    </li>
  );
}

function ConsolePicker({ all, picked, onChange }) {
  const [open, setOpen] = useState(false);
  const on = new Set(picked);
  const toggle = (slug) => onChange(on.has(slug) ? picked.filter((s) => s !== slug) : [...picked, slug]);
  return (
    <div className="space-y-2">
      <button type="button" className="btn-quiet" aria-expanded={open} onClick={() => setOpen((v) => !v)}>
        {open ? t('Done picking consoles') : t('Pick consoles')}
      </button>
      {open && (
        <div role="group" aria-label={t('Consoles')} className="flex flex-wrap gap-2">
          {all.map((c) => (
            <button key={c.slug} type="button" aria-pressed={on.has(c.slug)} className={pressed(on.has(c.slug))} title={c.name}
              onClick={() => toggle(c.slug)}>
              {c.short_name || c.name}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

export default function Rate() {
  const user = useUser();
  const [params, setParams] = useSearchParams();
  const asked = params.get('c') || '';
  // Each kept with the consoles asked for, so a new pick starts afresh.
  const [got, setGot] = useState({ key: null, page: null, error: null });
  const [more, setMore] = useState(false);
  // What happened to each card shown: rated, skipped, or nothing yet.
  const [marks, setMarks] = useState({ key: asked, done: {} });
  const [all, setAll] = useState([]);
  const page = got.key === asked ? got.page : null;
  const error = got.key === asked ? got.error : null;
  const done = marks.key === asked ? marks.done : {};
  const setPage = (update) => setGot((g) => ({ ...g, page: typeof update === 'function' ? update(g.page) : update }));
  const setError = (message) => setGot((g) => ({ ...g, error: message }));
  const setDone = (update) =>
    setMarks((m) => {
      const now = m.key === asked ? m.done : {};
      return { key: asked, done: typeof update === 'function' ? update(now) : update };
    });

  const load = useCallback(
    (offset) => {
      const query = new URLSearchParams({ ...(asked ? { consoles: asked } : {}), ...(offset ? { offset: String(offset) } : {}) });
      return api(`/rate/known${query.size ? `?${query}` : ''}`);
    },
    [asked],
  );

  useEffect(() => {
    let live = true;
    load(0)
      .then((d) => live && setGot({ key: asked, page: d, error: null }))
      .catch((err) => live && setGot({ key: asked, page: null, error: err.message }));
    return () => {
      live = false;
    };
  }, [load, asked]);

  useEffect(() => {
    api('/consoles')
      .then((d) => setAll(d.consoles))
      .catch(() => setAll([]));
  }, []);

  const keyOf = (g) => `${g.console.slug}/${g.slug}`;
  const onDone = useCallback(
    (g, what) =>
      setMarks((m) => ({ key: asked, done: { ...(m.key === asked ? m.done : {}), [keyOf(g)]: what } })),
    [asked],
  );

  const picked = page ? page.consoles.map((c) => c.slug) : asked.split(',').filter(Boolean);
  const choose = (slugs) => setParams(slugs.length ? { c: slugs.join(',') } : {}, { replace: true });
  const shown = page ? page.games.filter((g) => done[keyOf(g)] !== 'skipped') : [];
  const rated = Object.values(done).filter((v) => v === 'rated').length;

  const showMore = async () => {
    setMore(true);
    try {
      // Rated and skipped games are left out on the server: the next ones
      // start after the cards left alone.
      const untouched = page.games.filter((g) => !done[keyOf(g)]).length;
      const d = await load(untouched);
      setPage((p) => ({ ...p, games: [...p.games, ...d.games.filter((g) => !p.games.some((x) => keyOf(x) === keyOf(g)))] }));
    } catch (err) {
      setError(err.message);
    } finally {
      setMore(false);
    }
  };

  const bringBack = async () => {
    try {
      await api('/rate/skipped', { method: 'DELETE' });
      const d = await load(0);
      setDone({});
      setPage(d);
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div className="space-y-5">
      <div>
        <p className="shelfmark">{t('Yours')}</p>
        <h1 className="mt-1 text-2xl font-semibold">{t('Rate games you know')}</h1>
        <p className="mt-2 max-w-prose text-sm text-muted">
          {t('Rate the games you’ve played, and skip the rest. Tap a controller, and tap it again for a half. Your ratings are yours alone unless you share them on My account.')}
        </p>
      </div>

      {page && (
        <p className="text-sm">
          {page.consoles.length > 0
            ? t('Games from {consoles}.', { consoles: page.consoles.map((c) => c.short_name || c.name).join(', ') })
            : t('Pick the consoles you’ve played games on.')}
        </p>
      )}
      <ConsolePicker all={all} picked={picked} onChange={choose} />

      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
      {!page && !error && <Loading shape="rows" />}

      {rated > 0 && (
        <p role="status" className="text-sm text-ok">
          {tp(rated, 'You rated {n} game here.', 'You rated {n} games here.')}{' '}
          <Link to="/mine" className="underline underline-offset-2">
            {t('See them on My games')}
          </Link>
        </p>
      )}

      {page && shown.length > 0 && (
        <ul className="grid gap-3 md:grid-cols-2" aria-label={t('Games to rate')}>
          {shown.map((g) => (
            <Card key={keyOf(g)} g={g} style={styleFor(user, g.console.slug)} onDone={onDone} />
          ))}
        </ul>
      )}
      {page && page.consoles.length > 0 && shown.length === 0 && (
        <p className="text-sm text-muted">{t('No more games to rate here. Pick more consoles.')}</p>
      )}

      <div className="flex flex-wrap gap-2">
        {page && page.games.length > 0 && page.games.length % 20 === 0 && (
          <button type="button" className="btn-quiet" onClick={showMore} disabled={more}>
            {t('More games')}
          </button>
        )}
        {page && page.skipped > 0 && (
          <button type="button" className="btn-quiet" onClick={bringBack}>
            {t('Show skipped games again ({n})', { n: formatNumber(page.skipped) })}
          </button>
        )}
      </div>
    </div>
  );
}
