import { useEffect, useState } from 'react';
import { api } from '../api.js';
import { withBase } from '../base.js';
import { formatMoment, formatSize } from '../format.js';
import { LinePlaceholders, Placeholders, SearchBox } from '../searching.jsx';
import { useSearching } from '../useSearching.js';
import { t } from '../i18n.js';

const LEVELS = ['', 'INFO', 'WARNING', 'ERROR'];
const COLORS = { ERROR: 'text-danger', CRITICAL: 'text-danger', WARNING: 'text-copper', INFO: 'text-ink', DEBUG: 'text-muted' };

// System > Logs: what the server wrote, newest first, as a table (time,
// level, area, message) with a level and words to look for, and the log
// files to download. Levels (INFO, WARNING, ERROR) and the messages are the
// server's and stay as they are.

// The logger's last part is the area: thevault.services.igdb -> igdb.
const area = (logger) => (logger || '').split('.').pop();

function LogFiles() {
  const [files, setFiles] = useState(null);
  useEffect(() => {
    let live = true;
    api('/system/logs/files')
      .then((d) => live && setFiles(d.files))
      .catch(() => live && setFiles([]));
    return () => {
      live = false;
    };
  }, []);
  if (!files || files.length === 0) return null;
  return (
    <section className="card space-y-2" aria-labelledby="log-files-title">
      <h3 id="log-files-title" className="font-medium">
        {t('Log files')}
      </h3>
      <ul className="divide-y divide-line text-sm">
        {files.map((f) => (
          <li key={f.name} className="flex flex-wrap items-center justify-between gap-2 py-2">
            <span className="font-mono">{f.name}</span>
            <span className="text-muted">{formatSize(f.size)}</span>
            <a className="btn-quiet" href={withBase(`/api/system/logs/files/${encodeURIComponent(f.name)}`)} download={f.name}>
              {t('Download')}
            </a>
          </li>
        ))}
      </ul>
    </section>
  );
}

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
    <div className="space-y-4">
      <div className="card">
        <div className="mb-4 flex flex-wrap items-center gap-2">
          <h3 className="mr-auto font-medium">{t('Logs')}</h3>
          <select className="field w-auto" aria-label={t('Level')} value={level} onChange={(e) => setLevel(e.target.value)}>
            {LEVELS.map((l) => (
              <option key={l} value={l}>{l ? t('{level} and up', { level: l }) : t('Everything')}</option>
            ))}
          </select>
          <SearchBox label={t('Look for')} busy={busy && want !== ''} onSearch={refresh} className="min-w-[13rem] flex-1 md:max-w-64" placeholder={t('Look for…')} value={q}
            onChange={(e) => look(e.target.value)} />
          <button className="btn-quiet" onClick={refresh}>{t('Refresh')}</button>
        </div>
        {error && <p role="alert" className="text-sm text-danger">{error}</p>}
        {busy && (
          <Placeholders words={want} waiting={waiting} slow={slow}>
            <LinePlaceholders />
          </Placeholders>
        )}
        {!busy && data && data.entries.length === 0 && (
          <p className="text-sm text-muted">{want ? t('Nothing found for “{words}”.', { words: want }) : t('Nothing logged yet.')}</p>
        )}
        {data && data.entries.length > 0 && (
          <div>
            {/* On a phone each entry is a line of time, level and area, then its message. */}
            <table className="block w-full text-left text-xs md:table">
              <thead className="hidden text-muted md:table-header-group">
                <tr className="border-b border-line">
                  <th scope="col" className="py-2 pr-3 font-medium">{t('Time')}</th>
                  <th scope="col" className="py-2 pr-3 font-medium">{t('Level')}</th>
                  <th scope="col" className="py-2 pr-3 font-medium">{t('Area')}</th>
                  <th scope="col" className="py-2 font-medium">{t('Message')}</th>
                </tr>
              </thead>
              <tbody className="block divide-y divide-line font-mono md:table-row-group">
                {data.entries.map((e) => (
                  <tr key={e.id} className="block py-1.5 align-top md:table-row md:py-0">
                    <td className="inline whitespace-nowrap pr-3 text-muted md:table-cell md:py-1.5">{formatMoment(e.time, { seconds: true })}</td>
                    <td className={`inline pr-3 md:table-cell md:py-1.5 ${COLORS[e.level] || ''}`}>{e.level}</td>
                    <td className="inline pr-3 text-muted md:table-cell md:py-1.5" title={e.logger}>{area(e.logger)}</td>
                    <td className="block break-words md:table-cell md:py-1.5">
                      {e.message}
                      {e.exception && <pre className="mt-1 whitespace-pre-wrap text-danger">{e.exception}</pre>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
      <LogFiles />
    </div>
  );
}
