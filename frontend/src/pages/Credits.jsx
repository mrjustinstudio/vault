import { Link } from 'react-router';
import { useApi } from '../useApi.js';
import { OutLink, Waiting } from '../parts.jsx';
import { N, labels, t, tp } from '../i18n.js';

import { WEBSITE } from '../system.js';

const REPO = 'https://github.com/mrjustinstudio/vault';

// What each credited picture is, as the server names it.
const WHAT = labels({ Photo: N('photo'), Logo: N('logo') });

// Every source The Vault reads, what it gives, and on what terms. Nothing
// here ships with the app: each server reads these sources itself. Called
// while the page is drawn, so the words are in the language in use.
function sources(c) {
  return [
    {
      name: t('{a} and {b}', { a: 'No-Intro', b: 'Redump' }),
      links: [
        ['no-intro.org', 'https://no-intro.org'],
        ['redump.org', 'http://redump.org'],
      ],
      gives: t('Every game, version and region on each console. The admin puts the groups’ lists in the lists folder; The Vault reads them and never changes them.'),
      terms: t('The lists belong to the groups and are fetched from them by whoever runs this server.'),
      here: c.games ? tp(c.games, '{n} game', '{n} games') : null,
    },
    {
      name: 'IGDB.com',
      links: [
        ['igdb.com', 'https://www.igdb.com'],
        ['Twitch Developer Services Agreement', 'https://www.twitch.tv/p/legal/developer-agreement/'],
      ],
      gives: t('Game details, scores, release dates, covers and screenshots, read with this server’s own Twitch app keys. Each game page says when its details come from IGDB.'),
      terms: t('Used under the Twitch Developer Services Agreement. Covers and screenshots belong to their publishers and are kept only on this server.'),
      here: c.igdb_games ? tp(c.igdb_games, '{n} game matched', '{n} games matched') : null,
    },
    {
      name: 'Wikidata',
      links: [
        ['wikidata.org', 'https://www.wikidata.org'],
        ['CC0 1.0', 'https://creativecommons.org/publicdomain/zero/1.0/'],
      ],
      gives: t('Console launch dates by region, end dates, units sold, makers, and which console came before and after.'),
      terms: t('Public domain (CC0).'),
      here: c.wikidata_consoles ? tp(c.wikidata_consoles, '{n} console', '{n} consoles') : null,
    },
    {
      name: 'Wikipedia',
      links: [
        ['wikipedia.org', 'https://en.wikipedia.org'],
        ['CC BY-SA 4.0', 'https://creativecommons.org/licenses/by-sa/4.0/'],
      ],
      gives: t('The short history at the top of each console page, with a link to the full article.'),
      terms: t('Text under the Creative Commons Attribution-ShareAlike 4.0 license, by Wikipedia’s editors.'),
      here: c.wikipedia_intros ? tp(c.wikipedia_intros, '{n} history', '{n} histories') : null,
    },
    {
      name: 'Wikimedia Commons',
      links: [['commons.wikimedia.org', 'https://commons.wikimedia.org']],
      gives: t('Console photos and company logos.'),
      terms: t('Each picture has its own license and author, shown under it and listed below.'),
      here: c.photos ? tp(c.photos, '{n} picture', '{n} pictures') : null,
    },
    {
      name: t('{a} and {b}', { a: 'Arcadarr', b: 'Requestarr' }),
      links: [],
      gives: t('Optional. Which games are on this server (Arcadarr), and passing on “I want this” (Requestarr).'),
      terms: t('Both are run by whoever runs this server. The Vault reads Arcadarr and never changes it.'),
      here: null,
    },
  ];
}

export default function Credits() {
  const { data, error, details, reload } = useApi('/credits');
  if (!data) return <Waiting error={error} details={details} onRetry={reload} shape="card" />;

  return (
    <div className="space-y-6">
      <div>
        <p className="shelfmark">{t('About')}</p>
        <h1 className="mt-1 text-2xl font-semibold">{t('Sources and credits')}</h1>
        <p className="mt-2 max-w-2xl text-sm text-muted">
          {t('The Vault comes with no game data. This server reads everything below for itself, and each page says where its facts came from.')}
        </p>
      </div>

      <section aria-labelledby="sources" className="space-y-3">
        <h2 id="sources" className="text-sm uppercase tracking-wider text-muted">
          {t('Where the facts come from')}
        </h2>
        <ul className="grid gap-3 md:grid-cols-2">
          {sources(data.counts).map((s) => (
            <li key={s.name} className="card space-y-2">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <h3 className="font-medium">{s.name}</h3>
                {s.here && <span className="text-xs text-muted">{t('On this server: {count}', { count: s.here })}</span>}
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
        <h2 id="photos" className="mb-3 font-medium">
          {t('Photo and logo credits')}
        </h2>
        {data.photos.length === 0 ? (
          <p className="text-sm text-muted">{t('No photos or logos have been saved on this server yet.')}</p>
        ) : (
          <ul className="divide-y divide-line">
            {data.photos.map((p) => (
              <li key={`${p.what}-${p.link}`} className="py-2 text-sm">
                <Link to={p.link} className="text-ink hover:text-copper">
                  {p.name}
                </Link>
                <span className="text-muted"> · {WHAT[p.what] || p.what.toLowerCase()}</span>
                <span className="block text-xs text-muted">
                  {p.artist || t('Author not given')}
                  {' · '}
                  {p.license_url ? <OutLink href={p.license_url}>{p.license || t('License')}</OutLink> : p.license || t('License not given')}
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
        <h2 id="software" className="font-medium">
          {t('The Vault itself')}
        </h2>
        <p className="text-sm">
          {t('Free software under the GNU General Public License, version 3 or later. The source code, the license and the notices for the libraries it uses are at {repo}.', {
            repo: <OutLink href={REPO}>github.com/mrjustinstudio/vault</OutLink>,
          })}
        </p>
        <p className="text-sm">
          {t('Its website: {site}.', { site: <OutLink href={WEBSITE}>thevaultdb.app</OutLink> })}
        </p>
        <p className="text-sm text-muted">
          {t('Console and company names are trademarks of their owners, used here only to name them. The Vault isn’t made by or connected with any of them, or with the sources above.')}
        </p>
        <p className="text-sm">
          {t('What this server keeps about people, and who it asks: {page}.', {
            page: (
              <Link to="/privacy" className="text-copper underline underline-offset-2 hover:decoration-2">
                {t('Your data')}
              </Link>
            ),
          })}
        </p>
      </section>
    </div>
  );
}
