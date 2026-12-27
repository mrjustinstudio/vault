import { useEffect, useState } from 'react';
import { api } from '../api.js';
import { LinePlaceholders, Placeholders, SearchBox } from '../searching.jsx';
import { useSearching } from '../useSearching.js';

const LEVELS = ['', 'INFO', 'WARNING', 'ERROR'];
const COLORS = { ERROR: 'text-danger', CRITICAL: 'text-danger', WARNING: 'text-copper', INFO: 'text-ink', DEBUG: 'text-muted' };

export default function Logs() {
  const [level, setLevel] = useState('');
  const [q, setQ] = useState('');
  // Counts the readings, so one with the same words is still a new one.
  const [readings, setReadings] = useState(0);
  // The last answer, with the reading it answers.
  const [answer, setAnswer] = useState({ key: null, data: null, error: null });

  const want = q.trim();
  const params = new URLSearchParams();
  if (level) params.set('level', level);
  if (want) params.set('q', want);
  const path = `/system/logs${params.toString() ? `?${params}` : ''}`;
  const key = `${readings} ${path}`;

  useEffect(() => {
    let live = true;
    api(path)
      .then((data) => live && setAnswer({ key, data, error: null }))
      .catch((err) => live && setAnswer({ key, data: null, error: err.message }));
    return () => {
      live = false;
    };
  }, [key, path]);

  // A search clears the last entries at once; a refresh or a level leaves
  // them until the placeholders take their place.
  const { busy, waiting, slow } = useSearching(answer.key !== key, key, want !== '');
  const data = waiting || (busy && want) ? null : answer.data;
  const error = busy ? null : answer.error;

  const refresh = () => setReadings((n) => n + 1);
  const look = (words) => {
    setQ(words);
    refresh();
  };

  return (
    <div className="card">
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <h2 className="mr-auto text-lg font-medium">Logs</h2>
        <select className="field w-auto" aria-label="Level" value={level} onChange={(e) => setLevel(e.target.value)}>
          {LEVELS.map((l) => (
            <option key={l} value={l}>{l ? `${l} and up` : 'Everything'}</option>
          ))}
        </select>
        <SearchBox label="Look for" busy={busy && want !== ''} onSearch={refresh} className="min-w-[13rem] flex-1 md:max-w-64" placeholder="Look for…" value={q}
          onChange={(e) => look(e.target.value)} />
        <button className="btn-quiet" onClick={refresh}>Refresh</button>
      </div>
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      {busy && (
        <Placeholders words={want} waiting={waiting} slow={slow}>
          <LinePlaceholders />
        </Placeholders>
      )}
      {!busy && data && data.entries.length === 0 && (
        <p className="text-sm text-muted">{want ? `Nothing found for “${want}”.` : 'Nothing logged yet.'}</p>
      )}
      <ul className="space-y-1 font-mono text-xs">
        {data &&
          data.entries.map((e) => (
            <li key={e.id} className="break-words">
              <span className="text-muted">{e.time.replace('T', ' ').slice(0, 19)}</span>{' '}
              <span className={COLORS[e.level] || ''}>{e.level}</span>{' '}
              <span className="text-muted">{e.logger}</span> {e.message}
              {e.exception && <pre className="mt-1 whitespace-pre-wrap text-danger">{e.exception}</pre>}
            </li>
          ))}
      </ul>
    </div>
  );
}
