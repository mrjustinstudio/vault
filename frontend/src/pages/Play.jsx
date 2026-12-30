import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router';
import { ApiError, api } from '../api.js';
import { formatNumber } from '../format.js';
import { N, t, tp } from '../i18n.js';
import { OwnTags, Tag } from './GameList.jsx';
import { pressed } from '../pressed.js';
import { Poster, PosterGrid, ViewSwitch } from '../posters.jsx';
import { useGameView } from '../useGameView.js';
import { EmptyState, Loading } from '../states.jsx';
import { PlayIcon } from '../icons.jsx';

// What should we play? Choose how many are playing, a mood or a genre, and
// what to pick from; then "Pick for me" draws one game at a time, or the
// list below shows every match, best score first. Your own marks and play
// status are used, and those of anyone picked under Who's playing: only
// people who turned on picking together on My account can be (api/play.py).

const PLAYERS = [
  ['any', N('Any')],
  ['one', N('Just me')],
  ['two', N('2 or more')],
  ['four', N('4 or more')],
];
const MOODS = [
  ['', N('Any mood')],
  ['relaxed', N('Relaxed')],
  ['quick', N('Quick fun')],
  ['funny', N('Funny')],
  ['scary', N('Scary')],
  ['story', N('A good story')],
  ['brainy', N('Brainy')],
];
const HAVE = [
  ['ours', N('What we have')],
  ['server', N('On the server')],
  ['mine', N('On my shelf')],
  ['all', N('Everything')],
];
const HAVE_TOGETHER = HAVE.map(([id, name]) => [id, id === 'mine' ? N('On our shelves') : name]);

function playQuery(ask, extra = {}) {
  const p = new URLSearchParams();
  if (ask.players !== 'any') p.set('players', ask.players);
  if (ask.coop) p.set('coop', 'true');
  if (ask.mood) p.set('mood', ask.mood);
  if (ask.genre) p.append('genre', ask.genre);
  if (ask.have !== 'ours') p.set('have', ask.have);
  if (!ask.hideFinished) p.set('finished', 'show');
  for (const id of ask.with) p.append('with', String(id));
  for (const [k, v] of Object.entries(extra)) {
    for (const one of [].concat(v)) p.append(k, String(one));
  }
  const s = p.toString();
  return s ? `?${s}` : '';
}

// Why some games are left out: IGDB doesn't say for them.
function Unknown({ unknown }) {
  const lines = [];
  if (unknown?.players) {
    lines.push(tp(unknown.players, "IGDB doesn't say how many can play {n} game, so it's left out.", "IGDB doesn't say how many can play {n} games, so they're left out."));
  }
  if (unknown?.mood) {
    lines.push(tp(unknown.mood, '{n} game has no genre or theme to judge a mood by, so it is left out.', '{n} games have no genre or theme to judge a mood by, so they are left out.'));
  }
  if (!lines.length) return null;
  return (
    <ul className="space-y-1 text-sm text-muted">
      {lines.map((l) => (
        <li key={l}>{l}</li>
      ))}
    </ul>
  );
}

function Choice({ label, options, value, onChange }) {
  return (
    <div role="group" aria-label={label} className="space-y-1.5">
      <p className="text-sm text-muted">{label}</p>
      <div className="flex flex-wrap gap-2">
        {options.map(([id, name]) => (
          <button key={id} type="button" aria-pressed={value === id} className={pressed(value === id)} onClick={() => onChange(id)}>
            {t(name)}
          </button>
        ))}
      </div>
    </div>
  );
}

// The server takes at most this many others (MAX_WITH in api/play.py).
const MAX_WITH = 10;

// Who's playing: you, and anyone here who turned on picking together.
export function WhoIsPlaying({ people, chosen, onChange }) {
  if (!people) return null;
  if (people.people.length === 0) {
    return (
      <div className="space-y-1.5">
        <p className="text-sm text-muted">{t("Who's playing")}</p>
        <p className="text-sm text-muted">
          {t('Nobody else here has turned on picking together yet. Each person turns it on in')}{' '}
          <Link to="/account" className="underline underline-offset-2 hover:decoration-2">
            {t('My account')}
          </Link>
          {t(', under Picking games together.')}
        </p>
      </div>
    );
  }
  if (people.own_switch_needed && !people.pick_together) {
    // The server is set to need your own switch on too (models.py).
    return (
      <div className="space-y-1.5">
        <p className="text-sm text-muted">{t("Who's playing")}</p>
        <p className="text-sm text-muted">{t('To pick with others, turn on picking games together on My account first.')}</p>
        <Link to="/account" className="text-sm underline underline-offset-2 hover:decoration-2">
          {t('My account')}
        </Link>
      </div>
    );
  }
  const full = chosen.length >= MAX_WITH;
  const toggle = (id) => onChange(chosen.includes(id) ? chosen.filter((c) => c !== id) : [...chosen, id]);
  return (
    <div role="group" aria-label={t("Who's playing")} className="space-y-1.5">
      <p className="text-sm text-muted">{t("Who's playing")}</p>
      <div className="flex flex-wrap gap-2">
        <button type="button" aria-pressed={chosen.length === 0} className={pressed(chosen.length === 0)} onClick={() => onChange([])}>
          {t('Only me')}
        </button>
        {people.people.map((person) => (
          <button
            key={person.id}
            type="button"
            aria-pressed={chosen.includes(person.id)}
            className={pressed(chosen.includes(person.id))}
            disabled={full && !chosen.includes(person.id)}
            onClick={() => toggle(person.id)}
          >
            {person.name}
          </button>
        ))}
      </div>
      {chosen.length > 0 && (
        <p className="text-xs text-muted">
          {t("Their shelves count too, and so do the games they've finished. “Owned” means you own it; “Theirs” means one of them does.")}
        </p>
      )}
      {full && <p className="text-xs text-muted">{t('Up to {n} people can pick with you at once.', { n: MAX_WITH })}</p>}
    </div>
  );
}

const linkFor = (g) => `/consoles/${g.console.slug}/games/${g.slug}`;

function scoreText(g) {
  return g.score == null ? null : t('Score {n}', { n: g.score });
}

// What picking together adds to a game's tags: "Theirs" when one of the
// others owns it ("Owned" is always your own).
function TheirTag({ g }) {
  if (!g.theirs || g.owned) return null;
  return <Tag title={t('One of the others playing owns it')}>{t('Theirs')}</Tag>;
}

// The game "Pick for me" drew, with Another and Open.
function Picked({ pick, busy, onAnother, together }) {
  // The heading takes the focus when a game is drawn, so a screen reader
  // reads it out and the keyboard carries on from there.
  const heading = useRef(null);
  useEffect(() => {
    heading.current?.focus();
  }, [pick]);
  if (!pick) return null;
  const g = pick.game;
  if (!g) {
    return (
      <p role="status" className="card text-sm text-muted">
        {t('Nothing matches those choices. Try fewer of them.')}
      </p>
    );
  }
  return (
    <section aria-label={together ? t('Picked for all of you') : t('Picked for you')} className="card flex flex-col gap-4 sm:flex-row">
      <div className="w-32 shrink-0">
        <Poster src={g.poster} title={g.title} />
      </div>
      <div className="min-w-0 flex-1 space-y-2">
        <p className="shelfmark">{together ? t('Picked for all of you') : t('Picked for you')}</p>
        <h2 ref={heading} tabIndex={-1} className="text-xl font-semibold focus:outline-none">
          {g.title}
        </h2>
        <p className="flex flex-wrap gap-1">
          <Tag title={g.console.name}>{g.console.short_name}</Tag>
          {g.year && <Tag>{g.year}</Tag>}
          {g.score != null && <Tag tone="copper">{scoreText(g)}</Tag>}
          <OwnTags g={g} />
          <TheirTag g={g} />
        </p>
        {g.genres.length > 0 && <p className="text-sm text-muted">{g.genres.join(' · ')}</p>}
        {pick.again && <p className="text-sm text-muted">{t("That's every match: starting over.")}</p>}
        <div className="flex flex-wrap gap-2 pt-1">
          <Link to={linkFor(g)} className="btn">
            {t('Open')}
          </Link>
          <button type="button" className="btn-quiet" onClick={onAnother} disabled={busy}>
            {t('Another')}
          </button>
        </div>
      </div>
    </section>
  );
}

export default function Play() {
  const [view, setView] = useGameView();
  const [ask, setAsk] = useState({ players: 'any', coop: false, mood: '', genre: '', have: 'ours', hideFinished: true, with: [] });
  const [people, setPeople] = useState(null);
  const [notice, setNotice] = useState(null);
  const [genres, setGenres] = useState([]);
  const [page, setPage] = useState(null);
  const [error, setError] = useState(null);
  const [more, setMore] = useState(false);
  const [pick, setPick] = useState(null);
  const [seen, setSeen] = useState([]);
  const [picking, setPicking] = useState(false);
  const key = playQuery(ask);
  const set = (change) => {
    setAsk((a) => ({ ...a, ...change }));
    setPick(null);
    setSeen([]);
    setError(null);
    setNotice(null);
  };

  // Who can be picked with. Asked again when a pick says someone isn't
  // there any more (they turned picking together off): they are taken off.
  const loadPeople = (problem = null) =>
    api('/play/people')
      .then((d) => {
        setPeople(d);
        if (!problem) return;
        const still = new Set(d.people.map((p) => p.id));
        const left = ask.with.filter((id) => still.has(id));
        if (left.length === ask.with.length) {
          // Everyone is still there: show the answer rather than wait.
          setError(problem.message);
          return;
        }
        set({ with: left });
        setNotice(t('Someone stopped picking together, so they were taken off.'));
      })
      .catch(() => {
        setPeople(null);
        if (problem) setError(problem.message);
      });
  const gone = (err) => err instanceof ApiError && err.status === 404 && ask.with.length > 0;

  useEffect(() => {
    loadPeople();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    let live = true;
    const who = ask.with.map((id) => `&with=${id}`).join('');
    api(`/play/choices?have=${ask.have}${who}`)
      .then((d) => live && setGenres(d.genres))
      .catch(() => live && setGenres([]));
    return () => {
      live = false;
    };
  }, [ask.have, ask.with]);

  useEffect(() => {
    let live = true;
    api(`/play${key}`)
      .then((d) => live && setPage({ ...d, key }))
      .catch((err) => {
        if (!live) return;
        if (gone(err)) loadPeople(err);
        else setError(err.message);
      });
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  const pickOne = async () => {
    setPicking(true);
    setError(null);
    try {
      // The last 50 shown are left out, so Another doesn't repeat them.
      const d = await api(`/play/pick${playQuery(ask, { seen: seen.slice(-50) })}`);
      setPick(d);
      if (d.game) {
        const id = `${d.game.console.slug}/${d.game.slug}`;
        setSeen((s) => (d.again ? [id] : [...s, id]));
      }
    } catch (err) {
      if (gone(err)) loadPeople(err);
      else setError(err.message);
    } finally {
      setPicking(false);
    }
  };

  const showMore = async () => {
    setMore(true);
    try {
      const d = await api(`/play${playQuery(ask, { offset: page.games.length })}`);
      setPage((p) => ({ ...p, games: [...p.games, ...d.games] }));
    } catch (err) {
      if (gone(err)) loadPeople(err);
      else setError(err.message);
    } finally {
      setMore(false);
    }
  };

  const loaded = page && page.key === key;
  const left = loaded ? page.total - page.games.length : 0;

  return (
    <div className="space-y-5">
      <div>
        <p className="shelfmark">{t('Yours')}</p>
        <h1 className="mt-1 text-2xl font-semibold">{t('What should we play?')}</h1>
      </div>

      <div className="card space-y-4">
        <WhoIsPlaying people={people} chosen={ask.with} onChange={(who) => set({ with: who, genre: '' })} />
        <Choice label={t('How many are playing')} options={PLAYERS} value={ask.players} onChange={(players) => set({ players })} />
        {ask.players !== 'one' && (
          <label className="flex min-h-11 items-center gap-2 text-sm">
            <input type="checkbox" className="size-5" checked={ask.coop} onChange={(e) => set({ coop: e.target.checked })} />
            {t('Playing together (co-op)')}
          </label>
        )}
        {ask.players === 'four' && (
          <p className="text-sm text-muted">{t('Only games with an exact player count from IGDB can answer “4 or more”.')}</p>
        )}
        <Choice label={t('Mood')} options={MOODS} value={ask.mood} onChange={(mood) => set({ mood })} />
        <div className="space-y-1.5">
          <label htmlFor="play-genre" className="block text-sm text-muted">
            {t('Genre')}
          </label>
          <select id="play-genre" className="field w-auto" value={ask.genre} onChange={(e) => set({ genre: e.target.value })}>
            <option value="">{t('Any genre')}</option>
            {genres.map((g) => (
              <option key={g.name} value={g.name}>
                {g.name} ({formatNumber(g.games)})
              </option>
            ))}
          </select>
        </div>
        <Choice label={t('Pick from')} options={ask.with.length ? HAVE_TOGETHER : HAVE} value={ask.have} onChange={(have) => set({ have, genre: '' })} />
        <label className="flex min-h-11 items-center gap-2 text-sm">
          <input type="checkbox" className="size-5" checked={ask.hideFinished} onChange={(e) => set({ hideFinished: e.target.checked })} />
          {ask.with.length ? t('Leave out games any of us finished') : t('Leave out games I finished')}
        </label>
        <button type="button" className="btn" onClick={pickOne} disabled={picking || (loaded && page.total === 0)}>
          {t('Pick for me')}
        </button>
      </div>

      {notice && (
        <p role="status" className="text-sm text-muted">
          {notice}
        </p>
      )}
      <Picked pick={pick} busy={picking} onAnother={pickOne} together={ask.with.length > 0} />

      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
      {!loaded && !error && <Loading shape="rows" />}
      {loaded && <Unknown unknown={page.unknown} />}

      {loaded && page.total === 0 && (
        <EmptyState icon={PlayIcon}>
          {ask.have === 'all'
            ? t('Nothing matches those choices. Try fewer of them.')
            : t('Nothing you have matches those choices. Try fewer of them, or pick from everything.')}
        </EmptyState>
      )}
      {loaded && page.total > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p aria-live="polite" className="text-sm text-muted">
            {tp(page.total, '{n} game matches, best first', '{n} games match, best first')}
          </p>
          <ViewSwitch view={view} onChange={setView} />
        </div>
      )}

      {loaded && page.games.length > 0 && view === 'posters' && (
        <PosterGrid
          games={page.games}
          linkFor={linkFor}
          under={(g) => [g.console.short_name, g.year, scoreText(g), g.theirs && !g.owned && t('Theirs')].filter(Boolean).join(' · ')}
        />
      )}
      {loaded && page.games.length > 0 && view === 'list' && (
        <ul className="divide-y divide-line rounded-lg border border-line bg-panel">
          {page.games.map((g) => (
            <li key={linkFor(g)}>
              <Link to={linkFor(g)} className="flex items-center justify-between gap-3 px-4 py-2.5 hover:bg-raised">
                <span>
                  {g.title}
                  {g.variant && <span className="ml-2 text-xs text-muted">{g.variant}</span>}
                </span>
                <span className="flex shrink-0 flex-wrap justify-end gap-1">
                  {g.score != null && (
                    <Tag tone="copper" title={scoreText(g)}>
                      {g.score}
                    </Tag>
                  )}
                  <OwnTags g={g} />
                  <TheirTag g={g} />
                  <Tag title={g.console.name}>{g.console.short_name}</Tag>
                  {g.year && <Tag>{g.year}</Tag>}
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
