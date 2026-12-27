import { useState } from 'react';
import { Link } from 'react-router';
import { playersLine, releaseLines, scoreLines } from '../igdb.js';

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
    <Picture src={igdb.cover.big} alt={`Cover of ${title}`} width={264} height={374}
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

export function IgdbFacts({ igdb }) {
  if (!igdb) return null;
  const players = playersLine(igdb);
  const scores = scoreLines(igdb.scores);
  const releases = releaseLines(igdb.releases);
  return (
    <>
      <Fact label="Released">{releases.length > 0 ? releases.join(' · ') : null}</Fact>
      <Fact label={igdb.developers.length === 1 ? 'Developer' : 'Developers'}>{igdb.developers.join(', ')}</Fact>
      <Fact label={igdb.publishers.length === 1 ? 'Publisher' : 'Publishers'}>{igdb.publishers.join(', ')}</Fact>
      <Fact label="Genre">{igdb.genres.join(', ')}</Fact>
      <Fact label="Players">{players}</Fact>
      <Fact label="Series">
        {igdb.series.length > 0 ? (
          <span className="flex flex-wrap gap-x-4">
            {igdb.series.map((s) => (
              <Link key={s} to={`/search?q=${encodeURIComponent(s)}`}
                className="tap underline decoration-line underline-offset-2 hover:text-copper">
                {s}
              </Link>
            ))}
          </span>
        ) : null}
      </Fact>
      <Fact label="Scores on IGDB">{scores.join(' · ')}</Fact>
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
          <h3 id="about-title" className="font-medium">
            About the game
          </h3>
          {igdb.summary && <p className="whitespace-pre-line text-sm leading-relaxed">{igdb.summary}</p>}
          {igdb.storyline && (
            <details className="text-sm">
              <summary className="cursor-pointer py-3">The story</summary>
              <p className="mt-2 whitespace-pre-line leading-relaxed">{igdb.storyline}</p>
            </details>
          )}
          {igdb.themes.length > 0 && <p className="text-xs text-muted">Themes: {igdb.themes.join(', ')}</p>}
        </section>
      )}

      {shots.length > 0 && (
        <section className="space-y-2" aria-labelledby="shots-title">
          <h3 id="shots-title" className="font-medium">
            Screenshots
          </h3>
          <ul className="grid grid-cols-2 gap-2 sm:grid-cols-3">
            {shots.map((s, i) => (
              <li key={s.med}>
                <a href={s.big} target="_blank" rel="noopener" className="block" aria-label={`Screenshot ${i + 1} of ${title}, larger`}>
                  <Picture src={s.med} alt={`Screenshot ${i + 1} of ${title}`} width={569} height={320}
                    className="aspect-video h-auto w-full rounded-md border border-line bg-raised object-cover" />
                </a>
              </li>
            ))}
          </ul>
        </section>
      )}

      {igdb.videos.length > 0 && (
        <section className="space-y-2" aria-labelledby="videos-title">
          <h3 id="videos-title" className="font-medium">
            Trailers and videos
          </h3>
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
        Details{shots.length > 0 || igdb.cover ? ' and pictures' : ''} from{' '}
        {igdb.url ? (
          <a href={igdb.url} target="_blank" rel="noopener noreferrer" className="underline underline-offset-2 hover:text-copper">
            IGDB.com
          </a>
        ) : (
          'IGDB.com'
        )}
        {igdb.how === 'other' && igdb.name !== title && <>, where it&apos;s called {igdb.name}</>}
        {igdb.how === 'near' && <>, matched by a similar name: {igdb.name}</>}.
      </p>
    </>
  );
}
