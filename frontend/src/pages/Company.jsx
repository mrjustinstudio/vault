import { Link, useParams } from 'react-router';
import { formatDate } from '../format.js';
import { N, labels, t } from '../i18n.js';
import { useApi } from '../useApi.js';
import { ConsoleCard, Credited, OutLink, Waiting } from '../parts.jsx';

// How the company worked on a series, as the server words it.
const ROLES = labels({
  'Made and published': N('Made and published'),
  Made: N('Made'),
  Published: N('Published'),
});

export default function Company() {
  const { slug } = useParams();
  const { data: co, error, status, details, reload } = useApi(`/companies/${slug}`);
  if (!co) return <Waiting error={error} details={details} onRetry={reload} status={status} what="company" />;
  const facts = [co.country, co.founded && t('Founded {date}', { date: formatDate(co.founded) })].filter(Boolean);

  return (
    <article className="space-y-6">
      <div className="flex flex-wrap items-start gap-6">
        {co.logo && <Credited picture={co.logo} alt={t('{name} logo', { name: co.name })} className="w-40" />}
        <div>
          <p className="shelfmark">{t('Company')}</p>
          <h1 className="mt-1 text-2xl font-semibold">{co.name}</h1>
          {facts.length > 0 && <p className="mt-1 text-sm text-muted">{facts.join(' · ')}</p>}
          {co.wikipedia_url && (
            <p className="mt-2 text-sm">
              <OutLink href={co.wikipedia_url}>{t('Read about {name} on Wikipedia', { name: co.name })}</OutLink>
            </p>
          )}
        </div>
      </div>

      {co.consoles.length > 0 && (
        <section aria-labelledby="made">
          <h2 id="made" className="mb-3 text-sm uppercase tracking-wider text-muted">
            {t('Consoles')}
          </h2>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
            {co.consoles.map((c) => (
              <ConsoleCard key={c.slug} item={c} />
            ))}
          </div>
        </section>
      )}

      {co.series.length > 0 && (
        <section aria-labelledby="series" className="card">
          <h2 id="series" className="mb-2 font-medium">{t('Game series')}</h2>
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
                  <span className="text-muted"> · {ROLES[s.role] || s.role}</span>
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
