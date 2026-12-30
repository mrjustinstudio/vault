import { Link, useParams } from 'react-router';
import { AREAS, AREA_SHORT, formatDate, formatNumber } from '../format.js';
import { t, tp } from '../i18n.js';
import { useApi } from '../useApi.js';
import { OutLink, Waiting } from '../parts.jsx';
import { OwnTags, Tag } from './GameList.jsx';

// A game series: who makes it, when it started, and its games console by
// console. Until fuller game data arrives, "its games" are the ones with
// the series' name in their title, and the page says so.

function CompanyLink({ company }) {
  if (!company) return t('Not known');
  return (
    <Link to={`/companies/${company.slug}`} className="text-copper underline underline-offset-2 hover:decoration-2">
      {company.name}
    </Link>
  );
}

export default function SeriesPage() {
  const { slug } = useParams();
  const { data: s, error, status, details, reload } = useApi(`/series/${slug}`);
  if (!s) return <Waiting error={error} details={details} onRetry={reload} status={status} what="series" />;

  return (
    <article className="space-y-6">
      <div>
        <p className="shelfmark">{t('Game series')}</p>
        <h1 className="mt-1 text-2xl font-semibold">{s.name}</h1>
      </div>

      <dl className="card flex flex-wrap gap-x-8 gap-y-2 py-3 text-sm">
        <div>
          <dt className="text-muted">{t('Started')}</dt>
          <dd>{s.started ? formatDate(s.started) : t('Not known')}</dd>
        </div>
        <div>
          <dt className="text-muted">{t('Made by')}</dt>
          <dd>
            <CompanyLink company={s.developer} />
          </dd>
        </div>
        <div>
          <dt className="text-muted">{t('Published by')}</dt>
          <dd>
            <CompanyLink company={s.publisher} />
          </dd>
        </div>
        {s.wikipedia_url && (
          <div>
            <dt className="text-muted">{t('Read more')}</dt>
            <dd>
              <OutLink href={s.wikipedia_url}>Wikipedia</OutLink>
            </dd>
          </div>
        )}
      </dl>

      <section className="space-y-3" aria-labelledby="series-games">
        <h2 id="series-games" className="text-lg font-semibold">
          {t('Games')}
        </h2>
        <p className="text-sm text-muted">
          {s.games_total === 0
            ? t('No game has “{name}” in its title yet.', { name: s.name })
            : tp(
                s.games_total,
                '{n} game has “{name}” in the title, oldest console first.',
                '{n} games have “{name}” in the title, oldest console first.',
                { name: s.name },
              )}
          {s.games_total > s.games_shown && ` ${t('The first {n} are shown.', { n: formatNumber(s.games_shown) })}`}
        </p>
        {s.consoles.map((group) => (
          <div key={group.console.slug} className="space-y-1">
            <h3 className="text-sm font-medium">
              <Link to={`/consoles/${group.console.slug}`} className="tap hover:text-copper">
                {group.console.name}
              </Link>
            </h3>
            <ul className="divide-y divide-line rounded-lg border border-line bg-panel">
              {group.games.map((g) => (
                <li key={g.slug}>
                  <Link
                    to={`/consoles/${group.console.slug}/games/${g.slug}`}
                    className="flex items-center justify-between gap-3 px-4 py-2 hover:bg-raised"
                  >
                    <span>
                      {g.title}
                      {g.variant && <span className="ml-2 text-xs text-muted">{g.variant}</span>}
                    </span>
                    <span className="flex shrink-0 flex-wrap justify-end gap-1">
                      <OwnTags g={g} />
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
          </div>
        ))}
      </section>
    </article>
  );
}
