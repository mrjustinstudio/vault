import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router';
import { api } from '../api.js';
import { AREAS, AREA_SHORT, formatNumber, kindLabel } from '../format.js';
import { t } from '../i18n.js';
import { Placeholders, RowPlaceholders, SearchBox } from '../searching.jsx';
import { useSearching } from '../useSearching.js';
import { OwnTags, Tag } from './GameList.jsx';

// One box that finds games (by any region's title), consoles (by any of
// their names), series and companies. The address keeps the search, so a
// result page can be shared or reopened.

const MIN = 2;
const NONE = { key: null, data: null, error: null };

function Section({ id, title, children }) {
  return (
    <section aria-labelledby={id} className="space-y-2">
      <h3 id={id} className="text-sm uppercase tracking-wider text-muted">
        {title}
      </h3>
      {children}
    </section>
  );
}

const rowLink = 'flex items-center justify-between gap-3 px-4 py-2.5 hover:bg-raised';
const listBox = 'divide-y divide-line rounded-lg border border-line bg-panel';

export default function Search() {
  const [params, setParams] = useSearchParams();
  const q = (params.get('q') || '').trim();
  const [typed, setTyped] = useState(q);
  // Pressing Search again with the same words searches again.
  const [again, setAgain] = useState(0);
  // The last answer, with the search it answers.
  const [answer, setAnswer] = useState(NONE);
  // The search this box last put in the address.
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

  // And the box follows the address when something else changes it (a menu
  // link, the back button), never while you type.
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
    api(`/search?${new URLSearchParams({ q })}`)
      .then((data) => live && setAnswer({ key, data, error: null }))
      .catch((err) => live && setAnswer({ key, data: null, error: err.message }));
    return () => {
      live = false;
    };
  }, [q, again]);

  // Searching from the first key until the answer to what's typed is here.
  // Nothing from the last search shows meanwhile.
  const key = `${again} ${want}`;
  const short = want.length < MIN;
  const { busy, waiting, slow } = useSearching(!short && answer.key !== key, key, !short);
  const { data: shown, error } = short || busy ? { data: null, error: null } : answer;
  const nothing =
    shown && !shown.games.length && !shown.consoles.length && !shown.series.length && !shown.companies.length;

  return (
    <div className="space-y-6">
      <div>
        <p className="shelfmark">{t('Search')}</p>
        <h1 className="mt-1 text-2xl font-semibold">{t('Find a game, console, series or company')}</h1>
      </div>
      <SearchBox
        label={t('Search The Vault')}
        busy={busy}
        onSearch={() => (want === q ? setAgain((n) => n + 1) : go())}
        placeholder={t('Try Zelda, Famicom or Square')}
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
          <RowPlaceholders />
        </Placeholders>
      )}
      {nothing && <p className="text-sm text-muted">{t('Nothing found for “{q}”.', { q: want })}</p>}

      {shown && shown.consoles.length > 0 && (
        <Section id="found-consoles" title={t('Consoles')}>
          <ul className={listBox}>
            {shown.consoles.map((c) => (
              <li key={c.slug}>
                <Link to={`/consoles/${c.slug}`} className={rowLink}>
                  <span>{c.name}</span>
                  <span className="text-xs text-muted">
                    {c.maker} · {kindLabel(c.kind)}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </Section>
      )}

      {shown && shown.games.length > 0 && (
        <Section id="found-games" title={t('Games ({n})', { n: formatNumber(shown.games_total) })}>
          <ul className={listBox}>
            {shown.games.map((g) => (
              <li key={`${g.console.slug}/${g.slug}`}>
                <Link to={`/consoles/${g.console.slug}/games/${g.slug}`} className={rowLink}>
                  <span>
                    {g.title}
                    {g.variant && <span className="ml-2 text-xs text-muted">{g.variant}</span>}
                  </span>
                  <span className="flex shrink-0 flex-wrap justify-end gap-1">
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
          {shown.games_total > shown.games.length && (
            <p className="text-xs text-muted">
              {t('The closest {n} of {total}. Add a word to narrow it down.', {
                n: formatNumber(shown.games.length),
                total: formatNumber(shown.games_total),
              })}
            </p>
          )}
        </Section>
      )}

      {shown && shown.series.length > 0 && (
        <Section id="found-series" title={t('Series')}>
          <ul className={listBox}>
            {shown.series.map((s) => (
              <li key={s.slug}>
                <Link to={`/series/${s.slug}`} className={rowLink}>
                  <span>{s.name}</span>
                  {s.started && <span className="font-mono text-xs text-muted">{s.started.slice(0, 4)}</span>}
                </Link>
              </li>
            ))}
          </ul>
        </Section>
      )}

      {shown && shown.companies.length > 0 && (
        <Section id="found-companies" title={t('Companies')}>
          <ul className={listBox}>
            {shown.companies.map((c) => (
              <li key={c.slug}>
                <Link to={`/companies/${c.slug}`} className={rowLink}>
                  <span>{c.name}</span>
                  {c.country && <span className="text-xs text-muted">{c.country}</span>}
                </Link>
              </li>
            ))}
          </ul>
        </Section>
      )}
    </div>
  );
}
