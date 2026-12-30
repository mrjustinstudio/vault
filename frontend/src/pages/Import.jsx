import { useState } from 'react';
import { Link } from 'react-router';
import { api, apiUpload } from '../api.js';
import { withBase } from '../base.js';
import { N, labels, t, tp } from '../i18n.js';
import { REASONS, leftOverCsv } from '../importcsv.js';
import { FORM_LABEL } from '../ownform.js';

// Bring games over from a CSV file: read
// the file, show what each row matched, let the person choose where a row
// fits several games, and add only what they confirm, to their own list.

const MARKS = labels({ own: N('Owned'), want: N('Wanted') });
const PLAYS = labels({
  playing: N('Playing'),
  finished: N('Finished'),
  backlog: N('Backlog'),
  dropped: N('Dropped'),
});
function gameLabel(g) {
  return [g.title, g.variant && `(${g.variant})`, g.regions && `· ${g.regions.split(',').join(', ')}`].filter(Boolean).join(' ');
}

function what(row) {
  const form = row.mark === 'own' && row.form && FORM_LABEL[row.form];
  return [row.mark && MARKS[row.mark], form, row.play && PLAYS[row.play]].filter(Boolean).join(' · ');
}

function saveLeftOver(rows) {
  const blob = new Blob([leftOverCsv(rows)], { type: 'text/csv;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = 'the-vault-not-imported.csv';
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function Mine({ game }) {
  const mine = game.mine || {};
  if (!mine.mark && !mine.play) return null;
  return (
    <span className="text-xs text-muted">
      {t('Yours now: {what}', { what: what({ mark: mine.mark, play: mine.play }) })}
    </span>
  );
}

export default function Import() {
  const [preview, setPreview] = useState(null);
  const [choices, setChoices] = useState({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [done, setDone] = useState(null);

  const read = async (e) => {
    const file = e.target.files && e.target.files[0];
    e.target.value = '';
    if (!file) return;
    setBusy(true);
    setError(null);
    setDone(null);
    setPreview(null);
    setChoices({});
    try {
      setPreview(await apiUpload('/me/import/preview', new File([file], file.name, { type: 'text/csv' })));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const rows = preview ? preview.rows : [];
  const ready = rows.filter((r) => r.state === 'matched');
  const choose = rows.filter((r) => r.state === 'choose');
  const chosen = choose.filter((r) => choices[r.line]);
  const leftOver = [
    ...rows.filter((r) => r.state === 'not_found' || r.state === 'skipped'),
    ...choose.filter((r) => !choices[r.line]).map((r) => ({ ...r, reason: 'choice' })),
  ].sort((a, b) => a.line - b.line);
  // Rows that came, but without their play status or mark.
  const partly = [...ready, ...chosen].filter((r) => r.reason);
  const partlyReady = ready.filter((r) => r.reason).length;
  const count = ready.length + chosen.length;

  const add = async () => {
    const items = [
      ...ready.map((r) => ({ row: r, game_id: r.games[0] })),
      ...chosen.map((r) => ({ row: r, game_id: Number(choices[r.line]) })),
    ].map(({ row, game_id }) => ({
      game_id,
      mark: row.mark,
      form: row.form,
      play: row.play,
      started_on: row.started_on,
      finished_on: row.finished_on,
    }));
    setBusy(true);
    setError(null);
    try {
      setDone(await api('/me/import/save', { method: 'POST', body: { items } }));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">{t('Bring my games')}</h1>
      <section className="card max-w-2xl space-y-3" aria-labelledby="import-file">
        <h2 id="import-file" className="text-lg font-medium">
          {t('From a CSV file')}
        </h2>
        <p className="text-sm text-muted">
          {t(
            'Adds games to your own list: from a file The Vault made (Export my list), or a list from another app with a name and a platform for each game, such as one exported from Playnite. Nothing is added until you say so, and nobody else’s list changes.',
          )}
        </p>
        <p className="text-sm text-muted">
          {t('Columns The Vault reads: platform, name, and if you like variant, mark (own or want), play_status (playing, finished, backlog or dropped), started_on and finished_on. A list with no mark column counts as games you own.')}
        </p>
        <div className="flex flex-wrap gap-2">
          <label className="btn inline-flex min-h-[44px] cursor-pointer items-center focus-within:outline-2 focus-within:outline-copper md:min-h-0">
            {busy && !preview ? t('Reading the file…') : t('Choose a CSV file…')}
            <input type="file" accept=".csv,text/csv" className="sr-only" disabled={busy} onChange={read} />
          </label>
          <a className="btn-quiet inline-flex min-h-[44px] items-center md:min-h-0" href={withBase('/api/me/import/example.csv')} download>
            {t('Download the example file')}
          </a>
        </div>
        {error && (
          <p role="alert" className="text-sm text-danger">
            {error}
          </p>
        )}
      </section>

      {preview && !done && (
        <>
          <section className="card max-w-2xl space-y-3" aria-labelledby="import-ready">
            <h2 id="import-ready" className="text-lg font-medium">
              {tp(ready.length, 'Ready to add: {n} game', 'Ready to add: {n} games')}
            </h2>
            {ready.length > 0 && (
              <ul className="max-h-96 divide-y divide-line overflow-y-auto text-sm">
                {ready.map((r) => {
                  const g = preview.games[r.games[0]];
                  return (
                    <li key={r.line} className="flex flex-wrap items-baseline justify-between gap-x-3 py-1.5">
                      <span>
                        {gameLabel(g)} <span className="text-muted">· {g.console_name}</span>
                      </span>
                      <span className="flex flex-col items-end">
                        <span>{what(r)}</span>
                        {r.said && (
                          <span className="text-xs text-muted">{t('No play status for “{word}”', { word: r.said })}</span>
                        )}
                        <Mine game={g} />
                      </span>
                    </li>
                  );
                })}
              </ul>
            )}
            {partlyReady > 0 && (
              <p className="text-sm text-muted">
                {tp(partlyReady, "{n} of them come without part of their row: it's in the list of what didn't come across.", "{n} of them come without part of their row: they're in the list of what didn't come across.")}
              </p>
            )}
          </section>

          {choose.length > 0 && (
            <section className="card max-w-2xl space-y-3" aria-labelledby="import-choose">
              <h2 id="import-choose" className="text-lg font-medium">
                {tp(choose.length, 'Choose one: {n} row', 'Choose one: {n} rows')}
              </h2>
              <p className="text-sm text-muted">{t('Each of these fits more than one game. Pick the one you have, or leave it out.')}</p>
              <ul className="space-y-3">
                {choose.map((r) => (
                  <li key={r.line}>
                    <label className="block text-sm">
                      <span className="mb-1 block font-medium">
                        {r.name} <span className="text-muted">· {r.platform} · {what(r)}</span>
                        {r.said && (
                          <span className="block text-xs text-muted">{t('No play status for “{word}”', { word: r.said })}</span>
                        )}
                      </span>
                      <select
                        className="field"
                        value={choices[r.line] || ''}
                        onChange={(e) => setChoices({ ...choices, [r.line]: e.target.value })}
                      >
                        <option value="">{t('Leave it out')}</option>
                        {r.games.map((id) => (
                          <option key={id} value={id}>
                            {gameLabel(preview.games[id])}
                          </option>
                        ))}
                      </select>
                    </label>
                  </li>
                ))}
              </ul>
            </section>
          )}

          {(leftOver.length > 0 || partly.length > 0) && (
            <section className="card max-w-2xl space-y-3" aria-labelledby="import-left">
              <h2 id="import-left" className="text-lg font-medium">
                {tp(leftOver.length, "Won't come across: {n} row", "Won't come across: {n} rows")}
              </h2>
              {leftOver.length > 0 && (
                <ul className="max-h-64 divide-y divide-line overflow-y-auto text-sm">
                  {leftOver.map((r) => (
                    <li key={r.line} className="py-1.5">
                      <span>
                        {t('Line {n}', { n: r.line })}: {r.name || '—'} <span className="text-muted">· {r.platform || '—'}</span>
                      </span>
                      <span className="block text-xs text-muted">{REASONS[r.reason]}</span>
                    </li>
                  ))}
                </ul>
              )}
              <button type="button" className="btn-quiet" onClick={() => saveLeftOver([...leftOver, ...partly].sort((a, b) => a.line - b.line))}>
                {t("Save the list of what didn't come across")}
              </button>
            </section>
          )}

          <div className="flex max-w-2xl flex-wrap items-center gap-3">
            <button type="button" className="btn" disabled={busy || count === 0} onClick={add}>
              {busy ? t('Adding…') : tp(count, 'Add {n} game to my list', 'Add {n} games to my list')}
            </button>
            <span className="text-sm text-muted">{t('A backup is made first. Wants are added to your list only: they aren’t sent to Requestarr.')}</span>
          </div>
        </>
      )}

      {done && (
        <section className="card max-w-2xl space-y-3" aria-labelledby="import-done" role="status">
          <h2 id="import-done" className="text-lg font-medium">
            {t('Added')}
          </h2>
          <ul className="list-disc space-y-1 pl-5 text-sm">
            <li>{tp(done.saved, '{n} game added or brought up to date.', '{n} games added or brought up to date.')}</li>
            {done.same > 0 && <li>{tp(done.same, '{n} was already on your list as the file says.', '{n} were already on your list as the file says.')}</li>}
            {done.kept > 0 && <li>{tp(done.kept, '{n} kept what you had set here, which differs from the file.', '{n} kept what you had set here, which differs from the file.')}</li>}
          </ul>
          <div className="flex flex-wrap gap-2">
            <Link to="/mine" className="btn">
              {t('Open My games')}
            </Link>
            {(leftOver.length > 0 || partly.length > 0) && (
              <button type="button" className="btn-quiet" onClick={() => saveLeftOver([...leftOver, ...partly].sort((a, b) => a.line - b.line))}>
                {t("Save the list of what didn't come across")}
              </button>
            )}
          </div>
        </section>
      )}
    </div>
  );
}
