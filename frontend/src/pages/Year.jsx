import { Link, useParams } from 'react-router';
import { AREAS, formatDate } from '../format.js';
import { t } from '../i18n.js';
import { useApi } from '../useApi.js';
import { BackIcon, ForwardIcon } from '../icons.jsx';
import { ConsoleCard, ConsoleChips, Waiting } from '../parts.jsx';

export default function Year() {
  const { year } = useParams();
  const { data, error, status, details, reload } = useApi(`/years/${year}`);
  if (!data) return <Waiting error={error} details={details} onRetry={reload} status={status === 422 ? 404 : status} what="year" />;
  const y = data.year;
  const empty = !data.launched.length && !data.arrived.length && !data.ended.length && !data.on_sale.length;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="shelfmark">{t('Year')}</p>
          <h1 className="mt-1 font-mono text-2xl font-semibold">{y}</h1>
        </div>
        <nav className="flex gap-2" aria-label={t('Other years')}>
          {(data.first_year === null || y > data.first_year) && (
            <Link to={`/years/${y - 1}`} className="btn-quiet inline-flex items-center gap-2">
              <BackIcon />
              {y - 1}
            </Link>
          )}
          {y < data.last_year && (
            <Link to={`/years/${y + 1}`} className="btn-quiet inline-flex items-center gap-2">
              {y + 1}
              <ForwardIcon />
            </Link>
          )}
        </nav>
      </div>

      {empty && <p className="card text-sm text-muted">{t('Nothing recorded for {year} yet.', { year: y })}</p>}

      {data.launched.length > 0 && (
        <section aria-labelledby="launched">
          <h2 id="launched" className="mb-3 text-sm uppercase tracking-wider text-muted">
            {t('First launched in {year}', { year: y })}
          </h2>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
            {data.launched.map((c) => (
              <ConsoleCard key={c.slug} item={c} />
            ))}
          </div>
        </section>
      )}

      {data.arrived.length > 0 && (
        <section aria-labelledby="arrived" className="card">
          <h2 id="arrived" className="mb-2 font-medium">{t('Reached more of the world')}</h2>
          <ul className="divide-y divide-line text-sm">
            {data.arrived.map((a) => (
              <li key={`${a.console.slug}-${a.region}`} className="flex flex-wrap justify-between gap-2 py-2">
                <span>
                  {t('{console} came to {place}', {
                    console: (
                      <Link to={`/consoles/${a.console.slug}`} className="tap text-copper hover:underline">
                        {a.console.name}
                      </Link>
                    ),
                    place: AREAS[a.region] || a.name,
                  })}
                </span>
                <span className="text-muted">{formatDate(a.date)}</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {data.ended.length > 0 && (
        <section aria-labelledby="ended">
          <h2 id="ended" className="mb-2 text-sm uppercase tracking-wider text-muted">
            {t('Stopped in {year}', { year: y })}
          </h2>
          <ConsoleChips consoles={data.ended} />
        </section>
      )}

      {data.on_sale.length > 0 && (
        <section aria-labelledby="on-sale">
          <h2 id="on-sale" className="mb-2 text-sm uppercase tracking-wider text-muted">
            {t('Also on sale')}
          </h2>
          <ConsoleChips consoles={data.on_sale} />
        </section>
      )}
    </div>
  );
}
