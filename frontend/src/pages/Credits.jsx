import { Link } from 'react-router';
import { useApi } from '../useApi.js';
import { OutLink, Waiting } from '../parts.jsx';

const REPO = 'https://github.com/mrjustinstudio/vault';

const count = (n, one, many) => `${n.toLocaleString()} ${n === 1 ? one : many}`;

// Every source The Vault reads, what it gives, and on what terms. Nothing
// here ships with the app: each server reads these sources itself.
function sources(c) {
  return [
    {
      name: 'No-Intro and Redump',
      links: [
        ['no-intro.org', 'https://no-intro.org'],
        ['redump.org', 'http://redump.org'],
      ],
      gives: 'Every game, version and region on each console. The admin puts the groups’ lists in the lists folder; The Vault reads them and never changes them.',
      terms: 'The lists belong to the groups and are fetched from them by whoever runs this server.',
      here: c.games ? count(c.games, 'game', 'games') : null,
    },
    {
      name: 'IGDB.com',
      links: [
        ['igdb.com', 'https://www.igdb.com'],
        ['Twitch Developer Services Agreement', 'https://www.twitch.tv/p/legal/developer-agreement/'],
      ],
      gives: 'Game details, scores, release dates, covers and screenshots, read with this server’s own Twitch app keys. Each game page says when its details come from IGDB.',
      terms: 'Used under the Twitch Developer Services Agreement. Covers and screenshots belong to their publishers and are kept only on this server.',
      here: c.igdb_games ? `${count(c.igdb_games, 'game', 'games')} matched` : null,
    },
    {
      name: 'Wikidata',
      links: [
        ['wikidata.org', 'https://www.wikidata.org'],
        ['CC0 1.0', 'https://creativecommons.org/publicdomain/zero/1.0/'],
      ],
      gives: 'Console launch dates by region, end dates, units sold, makers, and which console came before and after.',
      terms: 'Public domain (CC0).',
      here: c.wikidata_consoles ? count(c.wikidata_consoles, 'console', 'consoles') : null,
    },
    {
      name: 'Wikipedia',
      links: [
        ['wikipedia.org', 'https://en.wikipedia.org'],
        ['CC BY-SA 4.0', 'https://creativecommons.org/licenses/by-sa/4.0/'],
      ],
      gives: 'The short history at the top of each console page, with a link to the full article.',
      terms: 'Text under the Creative Commons Attribution-ShareAlike 4.0 license, by Wikipedia’s editors.',
      here: c.wikipedia_intros ? count(c.wikipedia_intros, 'history', 'histories') : null,
    },
    {
      name: 'Wikimedia Commons',
      links: [['commons.wikimedia.org', 'https://commons.wikimedia.org']],
      gives: 'Console photos and company logos.',
      terms: 'Each picture has its own license and author, shown under it and listed below.',
      here: c.photos ? count(c.photos, 'picture', 'pictures') : null,
    },
    {
      name: 'Arcadarr and Requestarr',
      links: [],
      gives: 'Optional. Which games are on this server (Arcadarr), and passing on “I want this” (Requestarr).',
      terms: 'Both are run by whoever runs this server. The Vault reads Arcadarr and never changes it.',
      here: null,
    },
  ];
}

export default function Credits() {
  const { data, error } = useApi('/credits');
  if (!data) return <Waiting error={error} />;

  return (
    <div className="space-y-6">
      <div>
        <p className="shelfmark">About</p>
        <h2 className="mt-1 text-2xl font-semibold">Sources and credits</h2>
        <p className="mt-2 max-w-2xl text-sm text-muted">
          The Vault comes with no game data. This server reads everything below for itself, and each page says where its
          facts came from.
        </p>
      </div>

      <section aria-labelledby="sources" className="space-y-3">
        <h3 id="sources" className="text-sm uppercase tracking-wider text-muted">
          Where the facts come from
        </h3>
        <ul className="grid gap-3 md:grid-cols-2">
          {sources(data.counts).map((s) => (
            <li key={s.name} className="card space-y-2">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <h4 className="font-medium">{s.name}</h4>
                {s.here && <span className="text-xs text-muted">On this server: {s.here}</span>}
              </div>
              <p className="text-sm">{s.gives}</p>
              <p className="text-sm text-muted">{s.terms}</p>
              {s.links.length > 0 && (
                <p className="flex flex-wrap gap-x-3 gap-y-1 text-sm">
                  {s.links.map(([label, href]) => (
                    <OutLink key={href} href={href}>
                      {label}
                    </OutLink>
                  ))}
                </p>
              )}
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="photos" className="card">
        <h3 id="photos" className="mb-3 font-medium">
          Photo and logo credits
        </h3>
        {data.photos.length === 0 ? (
          <p className="text-sm text-muted">No photos or logos have been saved on this server yet.</p>
        ) : (
          <ul className="divide-y divide-line">
            {data.photos.map((p) => (
              <li key={`${p.what}-${p.link}`} className="py-2 text-sm">
                <Link to={p.link} className="text-ink hover:text-copper">
                  {p.name}
                </Link>
                <span className="text-muted"> · {p.what.toLowerCase()}</span>
                <span className="block text-xs text-muted">
                  {p.artist || 'Author not given'}
                  {' · '}
                  {p.license_url ? <OutLink href={p.license_url}>{p.license || 'License'}</OutLink> : p.license || 'License not given'}
                  {p.page_url && (
                    <>
                      {' · '}
                      <OutLink href={p.page_url}>Wikimedia Commons</OutLink>
                    </>
                  )}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section aria-labelledby="software" className="card space-y-2">
        <h3 id="software" className="font-medium">
          The Vault itself
        </h3>
        <p className="text-sm">
          Free software under the GNU General Public License, version 3 or later. The source code, the license and the
          notices for the libraries it uses are at <OutLink href={REPO}>github.com/mrjustinstudio/vault</OutLink>.
        </p>
        <p className="text-sm text-muted">
          Console and company names are trademarks of their owners, used here only to name them. The Vault isn’t made by
          or connected with any of them, or with the sources above.
        </p>
      </section>
    </div>
  );
}
