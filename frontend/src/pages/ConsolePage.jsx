import { Link, useParams } from 'react-router';
import { formatDate, formatUnits, kindLabel, ordinal } from '../format.js';
import { useApi } from '../useApi.js';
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
  if (c.end_status === 'on_sale') return 'Still on sale';
  return 'Not known';
}

export default function ConsolePage() {
  const { slug } = useParams();
  const { data: c, error } = useApi(`/consoles/${slug}`);
  if (!c) return <Waiting error={error} />;

  return (
    <article className="space-y-6">
      <div>
        <p className="shelfmark">
          {ordinal(c.generation)} generation · {kindLabel(c.kind)}
        </p>
        <h2 className="mt-1 text-2xl font-semibold">{c.name}</h2>
      </div>

      <div className="grid gap-6 md:grid-cols-2">
        {c.picture ? (
          <Credited picture={c.picture} alt={`The ${c.name}`} />
        ) : (
          <div className="flex h-48 items-center justify-center rounded-md bg-raised font-mono text-muted">
            {c.short_name}
          </div>
        )}
        <dl className="card py-1">
          <Fact label="Made by">
            {c.maker.slug ? (
              <Link to={`/companies/${c.maker.slug}`} className="text-copper hover:underline">
                {c.maker.name}
              </Link>
            ) : (
              c.maker.name
            )}
          </Fact>
          {c.releases.length > 0 ? (
            c.releases.map((r) => (
              <Fact key={r.region} label={`Launched in ${r.name}`}>
                {formatDate(r.date)}
              </Fact>
            ))
          ) : (
            <Fact label="First launched">{c.released ? formatDate(c.released) : 'Not known'}</Fact>
          )}
          <Fact label="Stopped">{ended(c)}</Fact>
          {c.media && <Fact label="Games on">{c.media}</Fact>}
          {c.units_sold && <Fact label="Units sold">{formatUnits(c.units_sold)}</Fact>}
        </dl>
      </div>

      {c.intro && (
        <section className="card space-y-2">
          <h3 className="font-medium">History</h3>
          <p className="text-sm leading-relaxed">{c.intro}</p>
          {c.wikipedia_url && (
            <p className="text-xs text-muted">
              From <OutLink href={c.wikipedia_url}>Wikipedia</OutLink> (the article's first paragraph), under{' '}
              <OutLink href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA 4.0</OutLink>.
            </p>
          )}
        </section>
      )}

      {(c.before || c.after) && (
        <nav className="flex flex-wrap justify-between gap-3" aria-label="Before and after">
          {c.before ? (
            <Link to={`/consoles/${c.before.slug}`} className="btn-quiet">
              ← Came before: {c.before.name}
            </Link>
          ) : (
            <span />
          )}
          {c.after && (
            <Link to={`/consoles/${c.after.slug}`} className="btn-quiet">
              Came after: {c.after.name} →
            </Link>
          )}
        </nav>
      )}

      {c.same_maker.length > 0 && (
        <section>
          <h3 className="mb-2 text-sm uppercase tracking-wider text-muted">More from {c.maker.name}</h3>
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
          <GameList key={c.slug} slug={c.slug} counts={c.games} />
        ) : (
          <p className="card text-sm text-muted">No game list for this console yet.</p>
        ))}
    </article>
  );
}
