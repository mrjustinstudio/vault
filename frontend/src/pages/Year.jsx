import { Link, useParams } from 'react-router';
import { formatDate } from '../format.js';
import { useApi } from '../useApi.js';
import { ConsoleCard, ConsoleChips, Waiting } from '../parts.jsx';

export default function Year() {
  const { year } = useParams();
  const { data, error } = useApi(`/years/${year}`);
  if (!data) return <Waiting error={error} />;
  const y = data.year;
  const empty = !data.launched.length && !data.arrived.length && !data.ended.length && !data.on_sale.length;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="shelfmark">Year</p>
          <h2 className="mt-1 font-mono text-3xl font-semibold">{y}</h2>
        </div>
        <nav className="flex gap-2" aria-label="Other years">
          {(data.first_year === null || y > data.first_year) && (
            <Link to={`/years/${y - 1}`} className="btn-quiet">
              ← {y - 1}
            </Link>
          )}
          {y < data.last_year && (
            <Link to={`/years/${y + 1}`} className="btn-quiet">
              {y + 1} →
            </Link>
          )}
        </nav>
      </div>

      {empty && <p className="card text-sm text-muted">Nothing recorded for {y} yet.</p>}

      {data.launched.length > 0 && (
        <section aria-labelledby="launched">
          <h3 id="launched" className="mb-3 text-sm uppercase tracking-wider text-muted">
            First launched in {y}
          </h3>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
            {data.launched.map((c) => (
              <ConsoleCard key={c.slug} item={c} />
            ))}
          </div>
        </section>
      )}

      {data.arrived.length > 0 && (
        <section aria-labelledby="arrived" className="card">
          <h3 id="arrived" className="mb-2 font-medium">Reached more of the world</h3>
          <ul className="divide-y divide-line text-sm">
            {data.arrived.map((a) => (
              <li key={`${a.console.slug}-${a.region}`} className="flex flex-wrap justify-between gap-2 py-2">
                <span>
                  <Link to={`/consoles/${a.console.slug}`} className="tap text-copper hover:underline">
                    {a.console.name}
                  </Link>{' '}
                  came to {a.name}
                </span>
                <span className="text-muted">{formatDate(a.date)}</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {data.ended.length > 0 && (
        <section aria-labelledby="ended">
          <h3 id="ended" className="mb-2 text-sm uppercase tracking-wider text-muted">
            Stopped in {y}
          </h3>
          <ConsoleChips consoles={data.ended} />
        </section>
      )}

      {data.on_sale.length > 0 && (
        <section aria-labelledby="on-sale">
          <h3 id="on-sale" className="mb-2 text-sm uppercase tracking-wider text-muted">
            Also on sale
          </h3>
          <ConsoleChips consoles={data.on_sale} />
        </section>
      )}
    </div>
  );
}
