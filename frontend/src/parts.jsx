import { Link } from 'react-router';
import { kindLabel, runText } from './format.js';
import { N, t, tp } from './i18n.js';
import NotFound from './pages/NotFound.jsx';
import { ErrorCard, Loading, NotSetUp } from './states.jsx';
import { useUser } from './user.js';

// Pieces several pages share.

// Placeholders while loading, or what went wrong with Try again. A 404 is
// the "not found" page for ``what`` (console, game, series, company or
// year). ``shape`` is the placeholders' form (states.jsx).
export function Waiting({ error, status, what, details, onRetry, shape = 'page' }) {
  if (status === 404) return <NotFound what={what} />;
  if (error) return <ErrorCard message={error} details={details} onRetry={onRetry} />;
  return <Loading shape={shape} />;
}

// What isn't loaded, as whole sentences: for admins, and for everyone else.
const NOT_LOADED = {
  'game data': [N("The game data isn't loaded yet."), N("The game data isn't loaded yet. An admin loads it from Settings.")],
  'list of consoles': [
    N("The list of consoles isn't loaded yet."),
    N("The list of consoles isn't loaded yet. An admin loads it from Settings."),
  ],
  'list of consoles and their launch dates': [
    N("The list of consoles and their launch dates isn't loaded yet."),
    N("The list of consoles and their launch dates isn't loaded yet. An admin loads it from Settings."),
  ],
};

// The catalog is empty because no one has loaded the game data: grey, with
// the button to load it for admins. ``what`` is one of NOT_LOADED's keys.
export function NoGameData({ what = 'game data' }) {
  const user = useUser();
  const [forAdmin, forOthers] = NOT_LOADED[what] || NOT_LOADED['game data'];
  if (user && user.is_admin) {
    return (
      <NotSetUp to="/settings/data" action={t('Load game data')}>
        {t(forAdmin)}
      </NotSetUp>
    );
  }
  return <NotSetUp>{t(forOthers)}</NotSetUp>;
}

// Only web links become links; anything else is shown as plain words.
export function OutLink({ href, children }) {
  if (!/^https?:\/\//i.test(href || '')) return <span>{children}</span>;
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" className="text-copper underline underline-offset-2 hover:decoration-2">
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
        {!artist && !license && t('Credit not given')}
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
      {c.games > 0 && <span className="text-xs text-muted">{tp(c.games, '{n} game', '{n} games')}</span>}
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
