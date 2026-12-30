import { generationName } from '../format.js';
import { t, tp } from '../i18n.js';
import { useApi } from '../useApi.js';
import { ConsoleCard, NoGameData, Waiting } from '../parts.jsx';

// Every console, grouped by generation.
export default function Consoles() {
  const { data, error, details, reload } = useApi('/consoles');
  if (!data) return <Waiting error={error} details={details} onRetry={reload} shape="cards" />;
  const generations = [...new Set(data.consoles.map((c) => c.generation))];

  return (
    <div className="space-y-6">
      <div>
        <p className="shelfmark">{t('Consoles')}</p>
        <h1 className="mt-1 text-2xl font-semibold">
          {tp(data.consoles.length, '{n} consoles, handhelds and add-ons', '{n} consoles, handhelds and add-ons')}
        </h1>
      </div>
      {data.consoles.length === 0 && <NoGameData what="list of consoles" />}
      {generations.map((g) => (
        <section key={g} aria-labelledby={`gen-${g}`}>
          <h3 id={`gen-${g}`} className="mb-3 text-sm uppercase tracking-wider text-muted">
            {generationName(g)}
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
