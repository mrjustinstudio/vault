import { useState } from 'react';
import { Link, useParams } from 'react-router';
import { api } from '../api.js';
import { AREAS, formatSize } from '../format.js';
import { useApi } from '../useApi.js';
import { Waiting } from '../parts.jsx';
import { pressed } from './GameList.jsx';
import { Cover, IgdbAbout, IgdbFacts } from './GameDetails.jsx';

// One game: its names around the world, what IGDB says about it, and every
// version the lists know.

function details(v) {
  return [
    v.regions.join(', '),
    v.languages.length > 0 && `Languages: ${v.languages.join(', ')}`,
    v.revision,
    v.serial && `Serial ${v.serial}`,
    v.discs > 1 && `${v.discs} discs`,
    formatSize(v.size),
    v.unlicensed && 'Unlicensed',
  ].filter(Boolean);
}

// How a request made through Requestarr stands, in a word for lists and in
// full for the game page.
export const REQUEST_TAG = {
  pending: 'Asked',
  approved: 'Approved',
  downloading: 'Downloading',
  available: 'Arrived',
  declined: 'Declined',
  failed: 'Failed',
};

export function requestLines(req) {
  if (!req) return [];
  const { status, note } = req;
  const said = {
    pending: 'Asked for in Requestarr. Waiting for approval.',
    approved: 'Requestarr approved it. Arcadarr will look for it.',
    downloading: 'Downloading now.',
    available: "It's on the server now.",
    declined: note ? `Requestarr declined it: ${note}` : 'Requestarr declined it.',
    failed: note
      ? `Approved, but Requestarr couldn't pass it to Arcadarr: ${note}`
      : "Approved, but Requestarr couldn't pass it to Arcadarr.",
  }[status];
  const lines = said ? [said] : [];
  if (note && status !== 'declined' && status !== 'failed') lines.push(note);
  return lines;
}

// What the person looking has said about this game, and what the server has.
function serverLine(m, serverMine) {
  if (m.server === 'owned') {
    return serverMine ? "It's in the server's library, which counts as yours." : "It's on the server, in Arcadarr's library.";
  }
  if (m.server === 'wanted') return 'Arcadarr is looking for it.';
  return null;
}

function Marks({ console: consoleSlug, game, initial, serverMine }) {
  const [m, setM] = useState(initial);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const set = async (mark) => {
    setBusy(true);
    setError(null);
    try {
      setM(await api(`/consoles/${consoleSlug}/games/${game}/mark`, { method: 'PUT', body: { mark } }));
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

  return (
    <section aria-label="Your collection" className="card space-y-2">
      <div className="flex flex-wrap gap-2">
        <button type="button" aria-pressed={own} className={pressed(own)} disabled={busy} onClick={() => set(own ? null : 'own')}>
          I own this
        </button>
        <button type="button" aria-pressed={want} className={pressed(want)} disabled={busy} onClick={() => set(want ? null : 'want')}>
          I want this
        </button>
      </div>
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

export default function GamePage() {
  const { slug, game } = useParams();
  const { data: g, error } = useApi(`/consoles/${slug}/games/${game}`);
  if (!g) return <Waiting error={error} />;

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
          <h2 className="mt-1 text-2xl font-semibold break-words">{g.title}</h2>
          {g.variant && <p className="text-sm text-muted">{g.variant}</p>}
          {g.other_names.length > 0 && (
            <ul className="mt-2 space-y-0.5 text-sm text-muted">
              {g.other_names.map((n) => (
                <li key={n.region}>
                  Called <span className="text-ink">{n.title}</span> in {AREAS[n.region]}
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

      <dl className="card grid gap-x-8 gap-y-3 py-3 text-sm sm:grid-cols-2">
        <div>
          <dt className="text-muted">Came out in</dt>
          <dd>{g.regions.length > 0 ? g.regions.map((r) => AREAS[r]).join(', ') : 'Other regions only'}</dd>
        </div>
        {g.unlicensed && (
          <div>
            <dt className="text-muted">License</dt>
            <dd>Sold without the console maker&apos;s license</dd>
          </div>
        )}
        <IgdbFacts igdb={g.igdb} />
      </dl>

      <IgdbAbout igdb={g.igdb} title={g.title} />

      {!g.listed && (
        <p className="card text-sm text-muted">
          An older game list had this game, but the current one doesn&apos;t. It stays here so nothing marked on it is
          lost.
        </p>
      )}

      <section className="space-y-2" aria-labelledby="versions-title">
        <h3 id="versions-title" className="font-medium">
          Versions ({g.versions.length})
        </h3>
        <ul className="divide-y divide-line rounded-lg border border-line bg-panel">
          {g.versions.map((v, i) => (
            <li key={i} className="space-y-1 px-4 py-3">
              <p className="break-words font-mono text-sm">{v.name}</p>
              <p className="text-xs text-muted">{details(v).join(' · ')}</p>
            </li>
          ))}
        </ul>
        <p className="text-xs text-muted">From the {g.source} list.</p>
      </section>
    </article>
  );
}
