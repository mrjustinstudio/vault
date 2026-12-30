import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router';
import { api } from '../api.js';
import { AREAS, AREA_SHORT, formatNumber } from '../format.js';
import { currentLanguage, t, tp } from '../i18n.js';
import { pressed } from '../pressed.js';
import { requestLines } from '../requests.js';
import { Placeholders, SearchBox } from '../searching.jsx';
import { useSearching } from '../useSearching.js';
import { Tag } from './GameList.jsx';

// Do we already own this? For someone in a shop with a cartridge in their
// hand: type its name, and each game found says at once whether it's on
// your shelf and, on a line of its own, whether it's on the server, with its
// versions and whether someone here wants it (api/own.py). Owning it as a
// file is never counted as the shelf. The address keeps the search.

const MIN = 2;
const NONE = { key: null, data: null, error: null };

// The big answer for the shelf, and the line under it.
function shelf(g) {
  if (g.mark !== 'own') return { word: t('No'), line: t('Not on your shelf.'), yes: false };
  if (g.form === 'shelf') return { word: t('Yes'), line: t("It's on your shelf."), yes: true };
  if (g.form === 'file') return { word: t('A file'), line: t('You have it as a file, not on the shelf.'), yes: false };
  return { word: t('Owned'), line: t("You own it, but didn't say on the shelf or as a file."), yes: false };
}

function server(g, serverMine) {
  if (g.server === 'owned') {
    return {
      word: t('Yes'),
      line: serverMine ? t("It's in the server's library, which counts as yours.") : t("It's on the server, in Arcadarr's library."),
      yes: true,
    };
  }
  if (g.server === 'wanted') return { word: t('Not yet'), line: t('Arcadarr is looking for it.'), yes: false };
  return { word: t('No'), line: t('Not on the server.'), yes: false };
}

function Answer({ label, answer }) {
  return (
    <div role="group" aria-label={label} className="min-w-0 rounded-md border border-line bg-base p-3">
      <p aria-hidden="true" className="shelfmark">
        {label}
      </p>
      <p className={`mt-1 text-3xl font-semibold ${answer.yes ? 'text-copper' : 'text-ink'}`}>{answer.word}</p>
      <p className="mt-1 text-sm text-muted">{answer.line}</p>
    </div>
  );
}

function names(list) {
  try {
    return new Intl.ListFormat(currentLanguage(), { type: 'conjunction' }).format(list);
  } catch {
    return list.join(', ');
  }
}

function versionText(v) {
  return [v.regions.join(', '), v.revision, v.discs > 1 && tp(v.discs, '{n} disc', '{n} discs')].filter(Boolean).join(' ');
}

function Card({ initial, serverMine }) {
  const [g, setG] = useState(initial);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const set = async (body) => {
    setBusy(true);
    setError(null);
    try {
      const m = await api(`/consoles/${g.console.slug}/games/${g.slug}/mark`, { method: 'PUT', body });
      setG((now) => ({ ...now, ...m }));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };
  const onShelf = g.mark === 'own' && g.form === 'shelf';
  const want = g.mark === 'want';
  const id = `own-${g.console.slug}-${g.slug}`;
  const more = g.versions_total - g.versions.length;
  return (
    <li>
      <article aria-labelledby={id} className="card space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <h2 id={id} className="text-lg font-semibold">
            <Link to={`/consoles/${g.console.slug}/games/${g.slug}`} className="hover:text-copper">
              {g.title}
            </Link>
            {g.variant && <span className="ml-2 text-sm font-normal text-muted">{g.variant}</span>}
          </h2>
          <span className="flex flex-wrap gap-1">
            <Tag title={g.console.name}>{g.console.short_name}</Tag>
            {g.regions.map((r) => (
              <Tag key={r} title={AREAS[r]}>
                {AREA_SHORT[r]}
              </Tag>
            ))}
          </span>
        </div>
        <div className="grid grid-cols-2 gap-2">
          <Answer label={t('On your shelf')} answer={shelf(g)} />
          <Answer label={t('On the server')} answer={server(g, serverMine)} />
        </div>
        {want && <p className="text-sm text-teal">{t('You want it.')}</p>}
        {want &&
          requestLines(g.request).map((text) => (
            <p key={text} role="status" className="text-sm text-teal">
              {text}
            </p>
          ))}
        {g.wanted_by && g.wanted_by.length > 0 && (
          <p className="text-sm">{tp(g.wanted_by.length, '{names} wants it.', '{names} want it.', { names: names(g.wanted_by) })}</p>
        )}
        {!g.wanted_by && g.others_want && <p className="text-sm">{t('Someone here wants it.')}</p>}
        {g.versions.length > 0 && (
          <p className="text-sm text-muted">
            <span className="text-ink">{tp(g.versions_total, '{n} version:', '{n} versions:', { n: formatNumber(g.versions_total) })}</span>{' '}
            {g.versions.map((v, i) => (
              <span key={i} title={v.serial ? t('Serial {serial}', { serial: v.serial }) : undefined}>
                {i > 0 && ' · '}
                {versionText(v) || t('No region given')}
              </span>
            ))}
            {more > 0 && ` · ${tp(more, 'and {n} more', 'and {n} more', { n: formatNumber(more) })}`}
          </p>
        )}
        <div role="group" aria-label={t('Your collection')} className="flex flex-wrap gap-2">
          <button
            type="button"
            aria-pressed={onShelf}
            className={pressed(onShelf)}
            disabled={busy}
            onClick={() => set(onShelf ? { mark: null } : { mark: 'own', form: 'shelf' })}
          >
            {t('I have it on the shelf')}
          </button>
          <button type="button" aria-pressed={want} className={pressed(want)} disabled={busy} onClick={() => set({ mark: want ? null : 'want' })}>
            {t('I want this')}
          </button>
        </div>
        {error && (
          <p role="alert" className="text-sm text-danger">
            {error}
          </p>
        )}
      </article>
    </li>
  );
}

function CardPlaceholders() {
  return [0, 1, 2].map((i) => (
    <div key={i} className="card space-y-3">
      <span className="block h-4 w-1/2 rounded-sm bg-line" />
      <div className="grid grid-cols-2 gap-2">
        <span className="block h-24 rounded-md bg-line" />
        <span className="block h-24 rounded-md bg-line" />
      </div>
      <span className="block h-3 w-2/3 rounded-sm bg-line" />
    </div>
  ));
}

export default function Own() {
  const [params, setParams] = useSearchParams();
  const q = (params.get('q') || '').trim();
  const [typed, setTyped] = useState(q);
  const [again, setAgain] = useState(0);
  const [answer, setAnswer] = useState(NONE);
  const ours = useRef(q);

  const want = typed.trim();
  const go = useCallback(() => {
    ours.current = want;
    setAnswer(NONE);
    setParams(want ? { q: want } : {}, { replace: true });
  }, [want, setParams]);

  // The address follows the box after a pause in typing.
  useEffect(() => {
    if (want === q) return undefined;
    const timer = setTimeout(go, 300);
    return () => clearTimeout(timer);
  }, [want, q, go]);

  // And the box follows the address when something else changes it.
  useEffect(() => {
    if (q !== ours.current) {
      ours.current = q;
      setTyped(q);
    }
  }, [q]);

  useEffect(() => {
    if (q.length < MIN) return undefined;
    let live = true;
    const key = `${again} ${q}`;
    api(`/own?${new URLSearchParams({ q })}`)
      .then((data) => live && setAnswer({ key, data, error: null }))
      .catch((err) => live && setAnswer({ key, data: null, error: err.message }));
    return () => {
      live = false;
    };
  }, [q, again]);

  const key = `${again} ${want}`;
  const short = want.length < MIN;
  const { busy, waiting, slow } = useSearching(!short && answer.key !== key, key, !short);
  const { data: shown, error } = short || busy ? { data: null, error: null } : answer;

  return (
    <div className="space-y-6">
      <div>
        <p className="shelfmark">{t('Do we already own this?')}</p>
        <h1 className="mt-1 text-2xl font-semibold">{t('Look a game up before you buy it')}</h1>
        <p className="mt-1 text-sm text-muted">
          {t("Type its name. Each game found says whether it's on your shelf, whether it's on the server, and whether someone here wants it.")}
        </p>
      </div>
      <SearchBox
        label={t('Game name')}
        busy={busy}
        onSearch={() => (want === q ? setAgain((n) => n + 1) : go())}
        placeholder={t('Try Mega Man 2')}
        value={typed}
        onChange={(e) => setTyped(e.target.value)}
        autoFocus
      />
      {short && <p className="text-sm text-muted">{t('Type at least two letters.')}</p>}
      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
      {busy && (
        <Placeholders words={want} waiting={waiting} slow={slow}>
          <CardPlaceholders />
        </Placeholders>
      )}
      {shown && shown.games.length === 0 && <p className="text-sm text-muted">{t('Nothing found for “{q}”.', { q: want })}</p>}
      {shown && shown.games.length > 0 && (
        <section aria-label={t('Games found')} className="space-y-2">
          <ul className="space-y-3">
            {shown.games.map((g) => (
              <Card key={`${shown.q} ${g.console.slug}/${g.slug}`} initial={g} serverMine={shown.server_games_mine} />
            ))}
          </ul>
          {shown.games_total > shown.games.length && (
            <p className="text-xs text-muted">
              {t('The closest {n} of {total}. Add a word to narrow it down.', {
                n: formatNumber(shown.games.length),
                total: formatNumber(shown.games_total),
              })}
            </p>
          )}
        </section>
      )}
    </div>
  );
}
