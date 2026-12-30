import { useEffect, useState } from 'react';
import { api } from '../api.js';
import { formatMoment } from '../format.js';
import { eventText } from '../events.js';
import { N, t } from '../i18n.js';
import { LinePlaceholders } from '../searching.jsx';

// System > Events (DESIGN-RULES.md, B4): what happened and who did it,
// newest first. The server keeps a code for each event ("user.add"); the
// words are here, in the reader's language. Kept 90 days; a removed
// person's name has already been taken out on the server.

const AREAS = [
  ['', N('Everything')],
  ['user', N('Users')],
  ['account', N('Own accounts')],
  ['settings', N('Settings')],
  ['connection', N('Connections')],
  ['key', N('API keys')],
  ['backup', N('Backups')],
  ['data', N('Data readings')],
  ['pictures', N('Pictures')],
  ['logs', N('Logs')],
  ['system', N('Restarts')],
  ['setup', N('Setup')],
];

function readEvents(area, before) {
  const params = new URLSearchParams();
  if (area) params.set('area', area);
  if (before) params.set('before', String(before));
  return api(`/system/events${params.toString() ? `?${params}` : ''}`);
}

export default function Events() {
  const [area, setArea] = useState('');
  // The last answer, with the kind it answers, so a new kind shows
  // placeholders at once.
  const [answer, setAnswer] = useState({ key: null, rows: null, more: false, days: 90, error: null });
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let live = true;
    readEvents(area)
      .then((d) => live && setAnswer({ key: area, rows: d.events, more: d.more, days: d.kept_days, error: null }))
      .catch((err) => live && setAnswer({ key: area, rows: null, more: false, days: 90, error: err.message }));
    return () => {
      live = false;
    };
  }, [area]);

  const current = answer.key === area;
  const rows = current ? answer.rows : null;
  const error = current ? answer.error : null;
  const { more, days } = answer;

  const older = async () => {
    const asked = area;
    setBusy(true);
    try {
      const d = await readEvents(asked, rows[rows.length - 1].id);
      // Dropped when another kind was picked meanwhile.
      setAnswer((now) =>
        now.key === asked && now.rows ? { ...now, rows: [...now.rows, ...d.events], more: d.more } : now,
      );
    } catch (err) {
      setAnswer((now) => (now.key === asked ? { ...now, error: err.message } : now));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="card">
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <h3 className="mr-auto font-medium">{t('Events')}</h3>
        <select className="field w-auto" aria-label={t('Show')} value={area} onChange={(e) => setArea(e.target.value)}>
          {AREAS.map(([value, label]) => (
            <option key={value} value={value}>{t(label)}</option>
          ))}
        </select>
      </div>
      <p className="mb-4 text-sm text-muted">
        {t('What admins and others changed, newest first. Events are kept {days} days. When someone is removed, their name comes out of every event.', { days })}
      </p>
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      {!rows && !error && <LinePlaceholders />}
      {rows && rows.length === 0 && <p className="text-sm text-muted">{t('Nothing has happened yet.')}</p>}
      {rows && rows.length > 0 && (
        <table className="block w-full text-left text-sm md:table">
          <thead className="hidden text-xs text-muted md:table-header-group">
            <tr className="border-b border-line">
              <th scope="col" className="py-2 pr-3 font-medium">{t('Time')}</th>
              <th scope="col" className="py-2 font-medium">{t('What happened')}</th>
            </tr>
          </thead>
          <tbody className="block divide-y divide-line md:table-row-group">
            {rows.map((e) => (
              <tr key={e.id} className="block py-2 align-top md:table-row md:py-0">
                <td className="block whitespace-nowrap pr-3 text-xs text-muted md:table-cell md:py-2">{formatMoment(e.at)}</td>
                <td className="block break-words md:table-cell md:py-2">{eventText(e)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {more && rows && (
        <button className="btn-quiet mt-3" disabled={busy} onClick={older}>{t('Show older')}</button>
      )}
    </div>
  );
}
