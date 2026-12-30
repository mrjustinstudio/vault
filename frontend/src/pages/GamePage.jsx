import { useCallback, useState } from 'react';
import { Link, useParams } from 'react-router';
import { api } from '../api.js';
import { AREAS, PLAY, formatNumber, formatSize } from '../format.js';
import { N, labels, t, tp } from '../i18n.js';
import { useApi } from '../useApi.js';
import { Waiting } from '../parts.jsx';
import { FORM_LABEL, formOf, savedForm, storeForm } from '../ownform.js';
import { pressed } from '../pressed.js';
import { REQUEST_TAG, requestLines } from '../requests.js';
import { Cover, IgdbAbout, IgdbFacts } from './GameDetails.jsx';
import { RatingPicker, RatingShown } from '../controllers.jsx';
import { styleFor } from '../controllerShapes.js';
import { useUser } from '../user.js';

// One game: its names around the world, what IGDB says about it, and every
// version the lists know.

function details(v) {
  return [
    v.regions.join(', '),
    v.languages.length > 0 && t('Languages: {list}', { list: v.languages.join(', ') }),
    v.revision,
    v.serial && t('Serial {serial}', { serial: v.serial }),
    v.discs > 1 && tp(v.discs, '{n} disc', '{n} discs'),
    formatSize(v.size),
    v.unlicensed && t('Unlicensed'),
  ].filter(Boolean);
}

// What the person looking has said about this game, and what the server has.
function serverLine(m, serverMine) {
  if (m.server === 'owned') {
    return serverMine ? t("It's in the server's library, which counts as yours.") : t("It's on the server, in Arcadarr's library.");
  }
  if (m.server === 'wanted') return t('Arcadarr is looking for it.');
  return null;
}

function Marks({ console: consoleSlug, game, initial, serverMine }) {
  const [m, setM] = useState(initial);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  // I own this asks how, the first time on this device.
  const [asking, setAsking] = useState(false);

  const set = async (body) => {
    setBusy(true);
    setError(null);
    try {
      setM(await api(`/consoles/${consoleSlug}/games/${game}/mark`, { method: 'PUT', body }));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };
  const own = m.mark === 'own';
  const want = m.mark === 'want';
  const line = serverLine(m, serverMine);
  const asked = want ? requestLines(m.request) : [];

  const pressOwn = () => {
    setAsking(false);
    if (own) return set({ mark: null });
    const last = savedForm();
    if (last === null) return setAsking(true);
    return set({ mark: 'own', form: formOf(last) });
  };
  const answer = (choice) => {
    storeForm(choice);
    setAsking(false);
    set({ mark: 'own', form: formOf(choice) });
  };
  // Changing it later is remembered as the last answer too.
  const change = (form) => {
    const next = m.form === form ? null : form;
    storeForm(next || 'none');
    set({ mark: 'own', form: next });
  };

  return (
    <section aria-label={t('Your collection')} className="card space-y-2">
      <div className="flex flex-wrap gap-2">
        <button type="button" aria-pressed={own} className={pressed(own)} disabled={busy} onClick={pressOwn}>
          {t('I own this')}
        </button>
        <button type="button" aria-pressed={want} className={pressed(want)} disabled={busy} onClick={() => { setAsking(false); set({ mark: want ? null : 'want' }); }}>
          {t('I want this')}
        </button>
      </div>
      {asking && (
        <div role="group" aria-label={t('How do you have it?')} className="space-y-2">
          <p className="text-sm">{t('How do you have it? The Vault remembers your answer for the next game.')}</p>
          <div className="flex flex-wrap gap-2">
            <button type="button" className="btn" disabled={busy} onClick={() => answer('shelf')}>{FORM_LABEL.shelf}</button>
            <button type="button" className="btn" disabled={busy} onClick={() => answer('file')}>{FORM_LABEL.file}</button>
            <button type="button" className="btn-quiet" disabled={busy} onClick={() => answer('none')}>{t("Don't say")}</button>
          </div>
        </div>
      )}
      {own && (
        <div role="group" aria-label={t('How you have it')} className="flex flex-wrap items-center gap-2">
          <span className="text-sm text-muted">{t('How you have it:')}</span>
          {['shelf', 'file'].map((form) => (
            <button key={form} type="button" aria-pressed={m.form === form} className={pressed(m.form === form)} disabled={busy} onClick={() => change(form)}>
              {FORM_LABEL[form]}
            </button>
          ))}
        </div>
      )}
      {line && <p className="text-sm text-muted">{line}</p>}
      {asked.map((text) => (
        <p key={text} role="status" className="text-sm text-teal">
          {text}
        </p>
      ))}
      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
    </section>
  );
}

// Which days go with each play status: none for the backlog, a start while
// playing, and a start and an end once finished or dropped.
const DAYS = {
  playing: ['started_on'],
  finished: ['started_on', 'finished_on'],
  dropped: ['started_on', 'finished_on'],
  backlog: [],
  played: [],
};
const DAY_LABEL = { started_on: N('Started'), finished_on: { finished: N('Finished'), dropped: N('Stopped') } };
const today = () => new Date().toLocaleDateString('en-CA');

function keepDays(status, days) {
  const out = { started_on: null, finished_on: null };
  for (const k of DAYS[status] || []) out[k] = days[k] || null;
  return out;
}

function PlayStatus({ console: consoleSlug, game, initial, house }) {
  const user = useUser();
  const [play, setPlay] = useState(initial);
  const [days, setDays] = useState({ started_on: initial?.started_on || '', finished_on: initial?.finished_on || '' });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [note, setNote] = useState(null);

  const save = async (status, nextDays) => {
    setBusy(true);
    setError(null);
    setNote(null);
    try {
      const body = { status, ...(status ? keepDays(status, nextDays) : { started_on: null, finished_on: null }) };
      const r = await api(`/consoles/${consoleSlug}/games/${game}/play`, { method: 'PUT', body });
      setPlay(r.play);
      setDays({ started_on: r.play?.started_on || '', finished_on: r.play?.finished_on || '' });
      // A rated game keeps a status: the server leaves it Played.
      if (!status && r.play) setNote(t('A rated game counts as played. Clear the rating to take it off.'));
      return true;
    } catch (err) {
      setError(err.message);
      return false;
    } finally {
      setBusy(false);
    }
  };

  const rate = useCallback(
    async (rating) => {
      setBusy(true);
      setError(null);
      setNote(null);
      try {
        const r = await api(`/consoles/${consoleSlug}/games/${game}/rating`, { method: 'PUT', body: { rating } });
        setPlay(r.play);
        setDays({ started_on: r.play?.started_on || '', finished_on: r.play?.finished_on || '' });
      } catch (err) {
        setError(err.message);
      } finally {
        setBusy(false);
      }
    },
    [consoleSlug, game],
  );

  const status = play?.status || null;
  const style = styleFor(user, consoleSlug);
  const shown = DAYS[status] || [];
  const label = (k) => t(k === 'finished_on' ? DAY_LABEL.finished_on[status] : DAY_LABEL[k]);
  const changed = shown.some((k) => (days[k] || null) !== (play?.[k] || null));

  return (
    <section aria-label={t('Your play status')} className="card space-y-3">
      <div role="group" aria-label={t('Play status')} className="flex flex-wrap gap-2">
        {PLAY.map(([id, name]) => (
          <button key={id} type="button" aria-pressed={status === id} className={pressed(status === id)} disabled={busy}
            onClick={() => save(status === id ? null : id, days)}>
            {t(name)}
          </button>
        ))}
      </div>
      {shown.length > 0 && (
        <form
          className="flex flex-wrap items-end gap-3"
          onSubmit={async (e) => {
            e.preventDefault();
            if (await save(status, days)) setNote(t('Saved.'));
          }}
        >
          {shown.map((k) => (
            <label key={k} className="text-sm">
              <span className="block text-muted">{label(k)}</span>
              <input type="date" value={days[k]} max={today()} min="1950-01-01" className="field mt-1 w-auto"
                onChange={(e) => setDays((d) => ({ ...d, [k]: e.target.value }))} />
            </label>
          ))}
          <button className="btn-quiet" disabled={busy || !changed}>
            {t('Save days')}
          </button>
        </form>
      )}
      <div className="space-y-2 border-t border-line pt-3">
        <h3 className="text-sm font-medium">{t('Your rating')}</h3>
        <RatingPicker value={play?.rating ?? null} style={style} busy={busy} onChange={rate} />
        {house && (
          <p className="flex flex-wrap items-center gap-2 text-sm text-muted">
            <span>{t('Our house:')}</span>
            <RatingShown rating={house.rating} style={style} />
            <span>{tp(house.people, 'from {n} person', 'from {n} people')}</span>
          </p>
        )}
      </div>
      {note && !changed && (
        <p role="status" className="text-sm text-ok">
          {note}
        </p>
      )}
      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
    </section>
  );
}

// What each group of related games is called, from IGDB's links.
const RELATED = labels({
  edition_of: N('Edition of'),
  parent: N('Main game'),
  remake_of: N('Remake of'),
  remaster_of: N('Remaster of'),
  port_of: N('Port of'),
  remakes: N('Remakes'),
  remasters: N('Remasters'),
  ports: N('Ports'),
  editions: N('Other editions'),
  dlc: N('DLC and expansions'),
  bundle_games: N('Games in this collection'),
  bundles: N('Also in these collections'),
  similar: N('Similar games'),
});

function RelatedCover({ src }) {
  const [failed, setFailed] = useState(false);
  const box = 'h-16 w-[45px] shrink-0 rounded-xs border border-line bg-raised';
  if (!src || failed) return <span aria-hidden="true" className={box} />;
  return (
    <img src={src} alt="" width={90} height={128} loading="lazy" decoding="async" className={`${box} object-cover`}
      onError={() => setFailed(true)} />
  );
}

function RelatedGames({ groups }) {
  if (!groups || groups.length === 0) return null;
  const covers = groups.some((grp) => grp.games.some((x) => x.cover));
  return (
    <section className="space-y-4" aria-labelledby="related-title">
      <h2 id="related-title" className="font-medium">
        {t('Related games')}
      </h2>
      {groups.map((grp) => (
        <div key={grp.kind} className="space-y-2">
          <h3 className="shelfmark">{RELATED[grp.kind] || grp.kind}</h3>
          <ul className="grid gap-2 sm:grid-cols-2" aria-label={RELATED[grp.kind] || grp.kind}>
            {grp.games.map((x) => (
              <li key={`${x.console.slug}/${x.slug}`}>
                <Link to={`/consoles/${x.console.slug}/games/${x.slug}`}
                  className="flex min-h-[44px] items-center gap-3 rounded-lg border border-line bg-panel px-3 py-2 hover:bg-raised">
                  {covers && <RelatedCover src={x.cover} />}
                  <span className="min-w-0">
                    <span className="block break-words">{x.title}</span>
                    <span className="block text-xs text-muted">
                      {[x.console.name, x.variant].filter(Boolean).join(' · ')}
                    </span>
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </div>
      ))}
      <p className="text-xs text-muted">{t('Links from IGDB, for games The Vault has.')}</p>
    </section>
  );
}

// The server says which part of the address it doesn't know, in the
// language the page asked for (its words match the website's: i18n.test).
function noConsole(error) {
  return error === 'No such console.' || error === t('No such console.');
}

export default function GamePage() {
  const { slug, game } = useParams();
  const { data: g, error, status, details: problem, reload } = useApi(`/consoles/${slug}/games/${game}`);
  if (!g) return <Waiting error={error} details={problem} onRetry={reload} status={status} what={noConsole(error) ? 'console' : 'game'} />;

  return (
    <article className="space-y-6">
      <div className="flex gap-4">
        <Cover igdb={g.igdb} title={g.title} />
        <div className="min-w-0">
          <p className="shelfmark">
            <Link to={`/consoles/${g.console.slug}`} className="tap hover:text-copper">
              {g.console.name}
            </Link>
          </p>
          <h1 className="mt-1 text-2xl font-semibold break-words">{g.title}</h1>
          {g.variant && <p className="text-sm text-muted">{g.variant}</p>}
          {g.other_names.length > 0 && (
            <ul className="mt-2 space-y-0.5 text-sm text-muted">
              {g.other_names.map((n) => (
                <li key={n.region}>
                  {t('Called {title} in {area}', { title: <span className="text-ink">{n.title}</span>, area: AREAS[n.region] })}
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>

      <Marks
        key={`${g.console.slug}/${g.slug}`}
        console={g.console.slug}
        game={g.slug}
        initial={{ mark: g.mark, server: g.server, owned: g.owned, wanted: g.wanted, request: g.request }}
        serverMine={g.server_games_mine}
      />

      <PlayStatus key={`play ${g.console.slug}/${g.slug}`} console={g.console.slug} game={g.slug} initial={g.play} house={g.house} />

      <dl className="card grid gap-x-8 gap-y-3 py-3 text-sm sm:grid-cols-2">
        <div>
          <dt className="text-muted">{t('Came out in')}</dt>
          <dd>{g.regions.length > 0 ? g.regions.map((r) => AREAS[r]).join(', ') : t('Other regions only')}</dd>
        </div>
        {g.unlicensed && (
          <div>
            <dt className="text-muted">{t('License')}</dt>
            <dd>{t("Sold without the console maker's license")}</dd>
          </div>
        )}
        <IgdbFacts igdb={g.igdb} />
        {g.also_on && g.also_on.length > 0 && (
          <div className="min-w-0 sm:col-span-2">
            <dt className="text-muted">{t('Also on')}</dt>
            <dd>
              <ul className="flex flex-wrap gap-x-4" aria-label={t('The same game on other consoles')}>
                {g.also_on.map((o) => (
                  <li key={`${o.console.slug}/${o.slug}`}>
                    <Link to={`/consoles/${o.console.slug}/games/${o.slug}`}
                      className="tap underline decoration-line underline-offset-2 hover:text-copper">
                      {o.console.name}
                    </Link>
                    {(o.title !== g.title || o.variant) && (
                      <span className="text-muted"> ({[o.title !== g.title && o.title, o.variant].filter(Boolean).join(', ')})</span>
                    )}
                  </li>
                ))}
              </ul>
            </dd>
          </div>
        )}
      </dl>

      <IgdbAbout igdb={g.igdb} title={g.title} />

      <RelatedGames groups={g.related} />

      {!g.listed && (
        <p className="card text-sm text-muted">
          {t("An older game list had this game, but the current one doesn't. It stays here so nothing marked on it is lost.")}
        </p>
      )}

      <section className="space-y-2" aria-labelledby="versions-title">
        <h2 id="versions-title" className="font-medium">
          {t('Versions ({n})', { n: formatNumber(g.versions.length) })}
        </h2>
        <ul className="divide-y divide-line rounded-lg border border-line bg-panel">
          {g.versions.map((v, i) => (
            <li key={i} className="space-y-1 px-4 py-3">
              <p className="break-words font-mono text-sm">{v.name}</p>
              <p className="text-xs text-muted">{details(v).join(' · ')}</p>
            </li>
          ))}
        </ul>
        <p className="text-xs text-muted">{t('From the {source} list.', { source: g.source })}</p>
      </section>
    </article>
  );
}
