import { ordinal } from '../format.js';
import { useApi } from '../useApi.js';
import { ConsoleCard, Waiting } from '../parts.jsx';

// Every console, grouped by generation.
export default function Consoles() {
  const { data, error } = useApi('/consoles');
  if (!data) return <Waiting error={error} />;
  const generations = [...new Set(data.consoles.map((c) => c.generation))];

  return (
    <div className="space-y-6">
      <div>
        <p className="shelfmark">Consoles</p>
        <h2 className="mt-1 text-2xl font-semibold">{data.consoles.length} consoles, handhelds and add-ons</h2>
      </div>
      {data.consoles.length === 0 && (
        <p className="card text-sm text-muted">The shelves are empty. An admin loads them from Settings.</p>
      )}
      {generations.map((g) => (
        <section key={g} aria-labelledby={`gen-${g}`}>
          <h3 id={`gen-${g}`} className="mb-3 text-sm uppercase tracking-wider text-muted">
            {ordinal(g)} generation
          </h3>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
            {data.consoles
              .filter((c) => c.generation === g)
              .map((c) => (
                <ConsoleCard key={c.slug} item={c} />
              ))}
          </div>
        </section>
      ))}
    </div>
  );
}
