import { useState } from 'react';
import { Link } from 'react-router';
import { KINDS, ordinal, runText } from '../format.js';
import { useApi } from '../useApi.js';
import { Waiting } from '../parts.jsx';

// The main feature: every console as a bar from launch to the year it
// stopped, grouped by generation. Wide screens scroll left to right with
// zoom; phones read top to bottom, a year at a time.

const ZOOMS = [16, 24, 36, 52];
const LABEL_WIDTH = 120;

function years(first, last) {
  const out = [];
  for (let y = first; y <= last; y += 1) out.push(y);
  return out;
}

function Legend() {
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted" aria-label="What the colors mean">
      {Object.entries(KINDS).map(([kind, k]) => (
        <li key={kind} className="flex items-center gap-1.5">
          <span className={`inline-block h-2.5 w-5 rounded-xs ${k.bar}`} aria-hidden="true" />
          {k.label}
        </li>
      ))}
      <li className="flex items-center gap-1.5">
        <span className="inline-block h-2.5 w-5 rounded-xs bg-copper fade-end" aria-hidden="true" />
        End date not known
      </li>
    </ul>
  );
}

function Bars({ consoles, first, last }) {
  const [zoom, setZoom] = useState(1);
  const perYear = ZOOMS[zoom];
  const span = years(first, last);
  const step = perYear >= 36 ? 1 : perYear >= 24 ? 2 : 5;
  const generations = [...new Set(consoles.map((c) => c.generation))];
  const left = (year) => (year - first) * perYear;

  return (
    <section aria-label="Timeline, left to right" className="hidden space-y-3 md:block">
      <div className="flex items-center gap-2">
        <button type="button" className="btn-quiet" onClick={() => setZoom(zoom - 1)} disabled={zoom === 0}>
          Zoom out
        </button>
        <button type="button" className="btn-quiet" onClick={() => setZoom(zoom + 1)} disabled={zoom === ZOOMS.length - 1}>
          Zoom in
        </button>
      </div>
      <div className="overflow-x-auto rounded-lg border border-line bg-panel">
        <div style={{ width: LABEL_WIDTH + span.length * perYear }} className="relative pb-2">
          <div className="sticky top-0 flex h-8 border-b border-line bg-panel">
            <div className="sticky left-0 z-10 shrink-0 bg-panel" style={{ width: LABEL_WIDTH }} />
            <div className="relative flex-1">
              {span
                .filter((y) => (y - first) % step === 0)
                .map((y) => (
                  <Link
                    key={y}
                    to={`/years/${y}`}
                    className="absolute top-2 font-mono text-xs text-muted hover:text-copper"
                    style={{ left: left(y) }}
                  >
                    {y}
                  </Link>
                ))}
            </div>
          </div>
          {generations.map((g) => (
            <div key={g}>
              <p className="sticky left-0 inline-block px-3 pb-1 pt-3 text-xs uppercase tracking-wider text-muted">
                {ordinal(g)} generation
              </p>
              {consoles
                .filter((c) => c.generation === g)
                .map((c) => (
                  <div key={c.slug} className="flex h-7 items-center">
                    <Link
                      to={`/consoles/${c.slug}`}
                      className="sticky left-0 z-10 shrink-0 truncate bg-panel px-3 text-sm hover:text-copper"
                      style={{ width: LABEL_WIDTH }}
                    >
                      {c.short_name}
                    </Link>
                    <div className="relative h-full flex-1">
                      <Link
                        to={`/consoles/${c.slug}`}
                        aria-label={`${c.name}, ${runText(c)}`}
                        title={`${c.name}: ${runText(c)}`}
                        className={`absolute top-1.5 h-4 rounded-xs ${KINDS[c.kind] ? KINDS[c.kind].bar : 'bg-muted'} ${
                          c.end_status === 'unknown' ? 'fade-end' : ''
                        }`}
                        style={{ left: left(c.start), width: Math.max(perYear / 2, (c.end - c.start + 1) * perYear) }}
                      />
                    </div>
                  </div>
                ))}
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

function ByYear({ consoles, first, last }) {
  return (
    <section aria-label="Timeline, by year" className="md:hidden">
      <ol className="border-l border-line">
        {years(first, last).map((y) => {
          const launched = consoles.filter((c) => c.start === y);
          const ended = consoles.filter((c) => c.end_status === 'ended' && c.end === y);
          return (
            <li key={y} className="relative flex gap-3 py-1.5 pl-4">
              <span className="absolute -left-1 top-3.5 h-2 w-2 rounded-full bg-line" aria-hidden="true" />
              <Link to={`/years/${y}`} className="tap w-12 shrink-0 py-1 font-mono text-sm text-muted hover:text-copper">
                {y}
              </Link>
              <div className="flex flex-wrap gap-1.5">
                {launched.map((c) => (
                  <Link
                    key={c.slug}
                    to={`/consoles/${c.slug}`}
                    className="tap flex items-center gap-1.5 rounded-md border border-line bg-panel px-2 py-1 text-sm"
                  >
                    <span className={`h-2.5 w-2.5 rounded-xs ${KINDS[c.kind] ? KINDS[c.kind].bar : 'bg-muted'}`} aria-hidden="true" />
                    {c.name}
                  </Link>
                ))}
                {ended.map((c) => (
                  <Link key={`end-${c.slug}`} to={`/consoles/${c.slug}`} className="tap px-1 py-1 text-xs text-muted">
                    {c.short_name} ends
                  </Link>
                ))}
              </div>
            </li>
          );
        })}
      </ol>
    </section>
  );
}

export default function Timeline() {
  const { data, error } = useApi('/consoles');
  if (!data) return <Waiting error={error} />;
  const dated = data.consoles.filter((c) => c.start !== null);
  const undated = data.consoles.filter((c) => c.start === null);

  return (
    <div className="space-y-4">
      <div>
        <p className="shelfmark">Timeline</p>
        <h2 className="mt-1 text-2xl font-semibold">Every console, launch to last year</h2>
      </div>
      {dated.length === 0 ? (
        <p className="card text-sm text-muted">
          No launch dates yet. An admin loads them from Settings.
        </p>
      ) : (
        <>
          <Legend />
          <Bars consoles={dated} first={data.first_year} last={data.last_year} />
          <ByYear consoles={dated} first={data.first_year} last={data.last_year} />
        </>
      )}
      {undated.length > 0 && (
        <section className="card text-sm" aria-labelledby="no-launch-date">
          <h3 id="no-launch-date" className="font-medium">
            No launch date yet
          </h3>
          {/* Buttons, not a line of text, so each name is easy to tap on a phone. */}
          <ul className="mt-2 flex flex-wrap gap-1.5">
            {undated.map((c) => (
              <li key={c.slug}>
                <Link
                  to={`/consoles/${c.slug}`}
                  className="tap flex items-center rounded-md border border-line px-2 py-1 text-muted hover:text-copper"
                >
                  {c.name}
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
