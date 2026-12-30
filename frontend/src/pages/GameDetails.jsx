import { useState } from 'react';
import { Link } from 'react-router';
import { playersLine, releaseLines, scoreLines } from '../igdb.js';
import { t, tp } from '../i18n.js';

// What IGDB says about a game: its cover, summary, makers, genres, players,
// series, scores, release dates, screenshots and trailers. Pictures only
// come while they're switched on (Settings > Game data); one that can't be
// fetched is simply left out.

// A picture from this server that quietly steps aside if it can't load.
function Picture({ src, alt, className, width, height }) {
  const [failed, setFailed] = useState(false);
  if (!src || failed) return null;
  return (
    <img src={src} alt={alt} width={width} height={height} loading="lazy" decoding="async" className={className}
      onError={() => setFailed(true)} />
  );
}

export function Cover({ igdb, title }) {
  if (!igdb || !igdb.cover) return null;
  return (
    <Picture src={igdb.cover.big} alt={t('Cover of {title}', { title })} width={264} height={374}
      className="h-auto w-28 shrink-0 self-start rounded-md border border-line bg-raised sm:w-40" />
  );
}

function Fact({ label, children }) {
  if (!children || (Array.isArray(children) && children.length === 0)) return null;
  return (
    <div className="min-w-0">
      <dt className="text-muted">{label}</dt>
      <dd className="break-words">{children}</dd>
    </div>
  );
}

const linkLook = 'tap underline decoration-line underline-offset-2 hover:text-copper';

// Names joined by commas, each linked to its page here when it has one.
function Names({ names, pages, base }) {
  if (names.length === 0) return null;
  return (
    <span>
      {names.map((n, i) => (
        <span key={n}>
          {pages && pages[n] ? (
            <Link to={`${base}/${pages[n]}`} className={linkLook}>
              {n}
            </Link>
          ) : (
            n
          )}
          {i < names.length - 1 && ', '}
        </span>
      ))}
    </span>
  );
}

export function IgdbFacts({ igdb }) {
  if (!igdb) return null;
  const links = igdb.links || {};
  const players = playersLine(igdb);
  const scores = scoreLines(igdb.scores);
  const releases = releaseLines(igdb.releases);
  return (
    <>
      <Fact label={t('Released')}>{releases.length > 0 ? releases.join(' · ') : null}</Fact>
      <Fact label={tp(igdb.developers.length, 'Developer', 'Developers')}>
        <Names names={igdb.developers} pages={links.companies} base="/companies" />
      </Fact>
      <Fact label={tp(igdb.publishers.length, 'Publisher', 'Publishers')}>
        <Names names={igdb.publishers} pages={links.companies} base="/companies" />
      </Fact>
      <Fact label={t('Genre')}>{igdb.genres.join(', ')}</Fact>
      <Fact label={t('Players')}>{players}</Fact>
      <Fact label={t('Series')}>
        {igdb.series.length > 0 ? (
          <span className="flex flex-wrap gap-x-4">
            {igdb.series.map((s) => (
              <Link key={s} to={links.series && links.series[s] ? `/series/${links.series[s]}` : `/search?q=${encodeURIComponent(s)}`}
                className={linkLook}>
                {s}
              </Link>
            ))}
          </span>
        ) : null}
      </Fact>
      <Fact label={t('Scores on IGDB')}>{scores.join(' · ')}</Fact>
    </>
  );
}

export function IgdbAbout({ igdb, title }) {
  if (!igdb) return null;
  const shots = igdb.screenshots || [];
  return (
    <>
      {(igdb.summary || igdb.storyline) && (
        <section className="card space-y-2" aria-labelledby="about-title">
          <h2 id="about-title" className="font-medium">
            {t('About the game')}
          </h2>
          {igdb.summary && <p className="whitespace-pre-line text-sm leading-relaxed">{igdb.summary}</p>}
          {igdb.storyline && (
            <details className="text-sm">
              <summary className="cursor-pointer py-3">{t('The story')}</summary>
              <p className="mt-2 whitespace-pre-line leading-relaxed">{igdb.storyline}</p>
            </details>
          )}
          {igdb.themes.length > 0 && <p className="text-xs text-muted">{t('Themes: {list}', { list: igdb.themes.join(', ') })}</p>}
        </section>
      )}

      {shots.length > 0 && (
        <section className="space-y-2" aria-labelledby="shots-title">
          <h2 id="shots-title" className="font-medium">
            {t('Screenshots')}
          </h2>
          <ul className="grid grid-cols-2 gap-2 sm:grid-cols-3">
            {shots.map((s, i) => (
              <li key={s.med}>
                <a href={s.big} target="_blank" rel="noopener" className="block" aria-label={t('Screenshot {n} of {title}, larger', { n: i + 1, title })}>
                  <Picture src={s.med} alt={t('Screenshot {n} of {title}', { n: i + 1, title })} width={569} height={320}
                    className="aspect-video h-auto w-full rounded-md border border-line bg-raised object-cover" />
                </a>
              </li>
            ))}
          </ul>
        </section>
      )}

      {igdb.videos.length > 0 && (
        <section className="space-y-2" aria-labelledby="videos-title">
          <h2 id="videos-title" className="font-medium">
            {t('Trailers and videos')}
          </h2>
          <ul className="flex flex-wrap gap-2">
            {igdb.videos.map((v) => (
              <li key={v.url}>
                <a href={v.url} target="_blank" rel="noopener noreferrer" className="btn-quiet">
                  {v.name} <span className="text-xs text-muted">(YouTube)</span>
                </a>
              </li>
            ))}
          </ul>
        </section>
      )}

      <p className="text-xs text-muted">
        <FromIgdb igdb={igdb} title={title} pictures={shots.length > 0 || Boolean(igdb.cover)} />
      </p>
    </>
  );
}

// "Details (and pictures) from IGDB.com", and how the game was matched
// there, as one sentence for each case.
function FromIgdb({ igdb, title, pictures }) {
  const vars = {
    site: /^https:\/\/www\.igdb\.com\//.test(igdb.url || '') ? (
      <a href={igdb.url} target="_blank" rel="noopener noreferrer" className="underline underline-offset-2 hover:text-copper">
        IGDB.com
      </a>
    ) : (
      'IGDB.com'
    ),
    name: igdb.name,
  };
  if (igdb.how === 'other' && igdb.name !== title) {
    return pictures
      ? t("Details and pictures from {site}, where it's called {name}.", vars)
      : t("Details from {site}, where it's called {name}.", vars);
  }
  if (igdb.how === 'near') {
    return pictures
      ? t('Details and pictures from {site}, matched by a similar name: {name}.', vars)
      : t('Details from {site}, matched by a similar name: {name}.', vars);
  }
  return pictures ? t('Details and pictures from {site}.', vars) : t('Details from {site}.', vars);
}
