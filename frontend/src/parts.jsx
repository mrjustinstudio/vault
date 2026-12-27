import { Link } from 'react-router';
import { kindLabel, runText } from './format.js';

// Pieces several pages share.

export function Waiting({ error }) {
  if (error) {
    return (
      <p role="alert" className="card text-sm text-danger">
        {error}
      </p>
    );
  }
  return <p className="text-sm text-muted">Loading…</p>;
}

// Only web links become links; anything else is shown as plain words.
export function OutLink({ href, children }) {
  if (!/^https?:\/\//i.test(href || '')) return <span>{children}</span>;
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" className="text-copper underline-offset-2 hover:underline">
      {children}
    </a>
  );
}

// A photo or logo with its credit, as its Commons page gives it, and a link
// to the license when there is one.
export function Credited({ picture, alt, className = '' }) {
  const { artist, license, license_url: licenseUrl } = picture;
  return (
    <figure className={className}>
      <img src={picture.url} alt={alt} className="max-h-72 w-full rounded-md bg-raised object-contain p-2" />
      <figcaption className="mt-1 text-xs text-muted">
        {!artist && !license && 'Credit not given'}
        {artist}
        {artist && license && ' · '}
        {license && (licenseUrl ? <OutLink href={licenseUrl}>{license}</OutLink> : license)}
        {picture.page_url && (
          <>
            {' · '}
            <OutLink href={picture.page_url}>Wikimedia Commons</OutLink>
          </>
        )}
      </figcaption>
    </figure>
  );
}

export function ConsoleCard({ item: c }) {
  return (
    <Link to={`/consoles/${c.slug}`} className="card flex flex-col gap-2 p-3 hover:border-copper">
      {c.picture ? (
        <img src={c.picture} alt="" loading="lazy" className="h-28 w-full rounded-sm bg-raised object-contain p-1" />
      ) : (
        <div className="flex h-28 items-center justify-center rounded-sm bg-raised font-mono text-sm text-muted">
          {c.short_name}
        </div>
      )}
      <span className="font-medium leading-tight">{c.name}</span>
      <span className="text-xs text-muted">
        {c.maker} · {kindLabel(c.kind)} · {runText(c)}
      </span>
      {c.games > 0 && <span className="text-xs text-muted">{c.games.toLocaleString()} games</span>}
    </Link>
  );
}

export function ConsoleChips({ consoles }) {
  return (
    <ul className="flex flex-wrap gap-2">
      {consoles.map((c) => (
        <li key={c.slug}>
          <Link to={`/consoles/${c.slug}`} className="tap inline-block rounded-md border border-line px-2 py-1 text-sm hover:border-copper">
            {c.name}
          </Link>
        </li>
      ))}
    </ul>
  );
}
