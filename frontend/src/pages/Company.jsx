import { Link, useParams } from 'react-router';
import { formatDate } from '../format.js';
import { useApi } from '../useApi.js';
import { ConsoleCard, Credited, OutLink, Waiting } from '../parts.jsx';

export default function Company() {
  const { slug } = useParams();
  const { data: co, error } = useApi(`/companies/${slug}`);
  if (!co) return <Waiting error={error} />;
  const facts = [co.country, co.founded && `Founded ${formatDate(co.founded)}`].filter(Boolean);

  return (
    <article className="space-y-6">
      <div className="flex flex-wrap items-start gap-6">
        {co.logo && <Credited picture={co.logo} alt={`${co.name} logo`} className="w-40" />}
        <div>
          <p className="shelfmark">Company</p>
          <h2 className="mt-1 text-2xl font-semibold">{co.name}</h2>
          {facts.length > 0 && <p className="mt-1 text-sm text-muted">{facts.join(' · ')}</p>}
          {co.wikipedia_url && (
            <p className="mt-2 text-sm">
              <OutLink href={co.wikipedia_url}>Read about {co.name} on Wikipedia</OutLink>
            </p>
          )}
        </div>
      </div>

      {co.consoles.length > 0 && (
        <section aria-labelledby="made">
          <h3 id="made" className="mb-3 text-sm uppercase tracking-wider text-muted">
            Consoles
          </h3>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
            {co.consoles.map((c) => (
              <ConsoleCard key={c.slug} item={c} />
            ))}
          </div>
        </section>
      )}

      {co.series.length > 0 && (
        <section aria-labelledby="series" className="card">
          <h3 id="series" className="mb-2 font-medium">Game series</h3>
          <ul className="divide-y divide-line text-sm">
            {co.series.map((s, i) => (
              <li key={`${s.name}-${i}`} className="flex flex-wrap justify-between gap-2 py-2">
                <span>
                  {s.slug ? (
                    <Link to={`/series/${s.slug}`} className="tap text-copper hover:underline">
                      {s.name}
                    </Link>
                  ) : (
                    s.name
                  )}
                  <span className="text-muted"> · {s.role}</span>
                </span>
                {s.started && <span className="font-mono text-muted">{s.started.slice(0, 4)}</span>}
              </li>
            ))}
          </ul>
        </section>
      )}
    </article>
  );
}
