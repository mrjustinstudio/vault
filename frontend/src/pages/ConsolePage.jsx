import { Link, useParams } from 'react-router';
import { AREAS, formatDate, formatUnits, kindLabel, generationName } from '../format.js';
import { t } from '../i18n.js';
import { useApi } from '../useApi.js';
import { BackIcon, ForwardIcon } from '../icons.jsx';
import { Credited, OutLink, Waiting } from '../parts.jsx';
import GameList from './GameList.jsx';

function Fact({ label, children }) {
  return (
    <div className="flex gap-3 border-b border-line py-2 last:border-0">
      <dt className="w-32 shrink-0 text-sm text-muted">{label}</dt>
      <dd className="text-sm">{children}</dd>
    </div>
  );
}

function ended(c) {
  if (c.discontinued) return formatDate(c.discontinued);
  if (c.end_status === 'on_sale') return t('Still on sale');
  return t('Not known');
}

export default function ConsolePage() {
  const { slug } = useParams();
  const { data: c, error, status, details, reload } = useApi(`/consoles/${slug}`);
  if (!c) return <Waiting error={error} details={details} onRetry={reload} status={status} what="console" />;

  return (
    <article className="space-y-6">
      <div>
        <p className="shelfmark">
          {generationName(c.generation)} · {kindLabel(c.kind)}
        </p>
        <h1 className="mt-1 text-2xl font-semibold">{c.name}</h1>
      </div>

      <div className="grid gap-6 md:grid-cols-2">
        {c.picture ? (
          <Credited picture={c.picture} alt={t('The {name}', { name: c.name })} />
        ) : (
          <div className="flex h-48 items-center justify-center rounded-md bg-raised font-mono text-muted">
            {c.short_name}
          </div>
        )}
        <dl className="card py-1">
          <Fact label={t('Made by')}>
            {c.maker.slug ? (
              <Link to={`/companies/${c.maker.slug}`} className="text-copper underline underline-offset-2 hover:decoration-2">
                {c.maker.name}
              </Link>
            ) : (
              c.maker.name
            )}
          </Fact>
          {c.releases.length > 0 ? (
            c.releases.map((r) => (
              <Fact key={r.region} label={t('Launched in {place}', { place: AREAS[r.region] || r.name })}>
                {formatDate(r.date)}
              </Fact>
            ))
          ) : (
            <Fact label={t('First launched')}>{c.released ? formatDate(c.released) : t('Not known')}</Fact>
          )}
          {(c.not_sold || []).map((r) => (
            <Fact key={r.region} label={t('Launched in {place}', { place: AREAS[r.region] || r.name })}>
              {t('Never sold there')}
            </Fact>
          ))}
          <Fact label={t('Stopped')}>{ended(c)}</Fact>
          {c.media && <Fact label={t('Games on')}>{c.media}</Fact>}
          {c.units_sold && <Fact label={t('Units sold')}>{formatUnits(c.units_sold)}</Fact>}
        </dl>
      </div>

      {c.intro && (
        <section className="card space-y-2">
          <h2 className="font-medium">{t('History')}</h2>
          <p className="text-sm leading-relaxed">{c.intro}</p>
          {c.wikipedia_url && (
            <p className="text-xs text-muted">
              {t("From {wikipedia} (the article's first paragraph), under {license}.", {
                wikipedia: <OutLink href={c.wikipedia_url}>Wikipedia</OutLink>,
                license: <OutLink href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA 4.0</OutLink>,
              })}
            </p>
          )}
        </section>
      )}

      {(c.before || c.after) && (
        <nav className="flex flex-wrap justify-between gap-3" aria-label={t('Before and after')}>
          {c.before ? (
            <Link to={`/consoles/${c.before.slug}`} className="btn-quiet inline-flex items-center gap-2">
              <BackIcon />
              {t('Came before: {name}', { name: c.before.name })}
            </Link>
          ) : (
            <span />
          )}
          {c.after && (
            <Link to={`/consoles/${c.after.slug}`} className="btn-quiet inline-flex items-center gap-2">
              {t('Came after: {name}', { name: c.after.name })}
              <ForwardIcon />
            </Link>
          )}
        </nav>
      )}

      {c.same_maker.length > 0 && (
        <section>
          <h2 className="mb-2 text-sm uppercase tracking-wider text-muted">{t('More from {maker}', { maker: c.maker.name })}</h2>
          <ul className="flex flex-wrap gap-2">
            {c.same_maker.map((x) => (
              <li key={x.slug}>
                <Link to={`/consoles/${x.slug}`} className="tap inline-block rounded-md border border-line px-2 py-1 text-sm hover:border-copper">
                  {x.name}
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}

      {c.games &&
        (c.games.all + c.games.unlicensed > 0 ? (
          <>
            <nav aria-label={t('Lists')} className="flex flex-wrap gap-2">
              <Link to={`/lists?c=${c.slug}`} className="btn-quiet">
                {t('Best games')}
              </Link>
              {c.launch_day && (
                <Link to={`/lists?l=launch&c=${c.slug}`} className="btn-quiet">
                  {t('Launch games')}
                </Link>
              )}
              <Link to={`/lists?l=japan&c=${c.slug}`} className="btn-quiet">
                {t('Japan only')}
              </Link>
              <Link to={`/lists?l=four&c=${c.slug}`} className="btn-quiet">
                {t('Four players')}
              </Link>
            </nav>
            <GameList key={c.slug} slug={c.slug} counts={c.games} />
          </>
        ) : (
          <p className="card text-sm text-muted">{t('No game list for this console yet.')}</p>
        ))}
    </article>
  );
}
