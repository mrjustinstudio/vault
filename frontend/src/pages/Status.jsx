import { useCallback, useEffect, useRef, useState } from 'react';
import When from '../when.jsx';
import { Link } from 'react-router';
import { api } from '../api.js';
import { formatSize } from '../format.js';
import { ErrorCard, Loading } from '../states.jsx';
import { GUIDE, SOURCE, WEBSITE } from '../system.js';
import { t, tp } from '../i18n.js';

// System > Status: the checks (each problem with a way to fix it), this
// server's version, files and sizes, and where to find help. New versions
// are on Updates and the readings on Tasks. Each check's name and detail
// come from the server as they are.

const size = (n) => (n ? formatSize(n) : t('0 bytes'));

// Where each kind of problem is fixed: a page here, or a guide. The check's
// name is the server's English, used only to choose.
function fixFor(name) {
  if (name === 'Backups') return { to: '/system/backup', label: t('Open Backup') };
  if (name === 'Scheduled jobs') return { href: `${GUIDE}/help`, label: t('How to fix') };
  if (['Database', 'Data folder', 'Free space'].includes(name)) return { href: `${GUIDE}/install`, label: t('How to fix') };
  return { to: '/system/tasks', label: t('Open Tasks') };
}

function Check({ check }) {
  const fix = check.ok ? null : fixFor(check.name);
  return (
    <li className="flex gap-3 py-2">
      <span className={`w-20 shrink-0 text-sm font-medium ${check.ok ? 'text-ok' : 'text-danger'}`}>
        {check.ok ? t('OK') : t('Problem')}
      </span>
      <span className="min-w-0 flex-1 text-sm">
        <span className="font-medium">{check.name}</span>
        <span className="block break-words text-muted">{check.detail}</span>
      </span>
      {fix &&
        (fix.to ? (
          <Link to={fix.to} className="btn-quiet self-start whitespace-nowrap">
            {fix.label}
          </Link>
        ) : (
          <a href={fix.href} target="_blank" rel="noopener noreferrer" className="btn-quiet self-start whitespace-nowrap">
            {fix.label}
          </a>
        ))}
    </li>
  );
}

// Copy diagnostics (STUDIO-GAPS.md, gap 7): the server writes a plain-text
// report with names, addresses, keys and file paths left out; this copies it
// and shows exactly what was copied. Where the browser won't copy (a plain
// http:// address), the text is shown selected to copy by hand.
function Diagnostics() {
  const [text, setText] = useState(null);
  const [copied, setCopied] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const box = useRef(null);

  const copy = async () => {
    setBusy(true);
    setError(null);
    try {
      const report = (await api('/system/diagnostics')).text;
      setText(report);
      try {
        await navigator.clipboard.writeText(report);
        setCopied(true);
      } catch {
        setCopied(false);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    if (copied === false) {
      box.current?.focus();
      box.current?.select();
    }
  }, [copied, text]);

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" className="btn-quiet" onClick={copy} disabled={busy}>
          {busy ? t('Copying…') : t('Copy diagnostics')}
        </button>
        <span className="text-sm text-muted">{t('For a problem report. Names, addresses, keys and file paths are left out.')}</span>
      </div>
      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
      {text !== null && (
        <>
          <p role="status" className="text-sm">
            {copied
              ? t('Copied. Paste it into your problem report.')
              : t('Your browser didn’t let The Vault copy it. Select the text below and copy it.')}
          </p>
          <label className="block">
            <span className="sr-only">{t('Diagnostics')}</span>
            <textarea ref={box} readOnly rows={8} className="field font-mono" value={text} />
          </label>
        </>
      )}
    </div>
  );
}

export default function Status() {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    try {
      setData(await api('/system/overview'));
      setError(null);
    } catch (err) {
      setError(err.message);
    }
  }, []);

  useEffect(() => {
    let live = true;
    api('/system/overview')
      .then((d) => live && setData(d))
      .catch((err) => live && setError(err.message));
    return () => {
      live = false;
    };
  }, []);

  if (!data) {
    return error ? <ErrorCard message={error} onRetry={load} /> : <Loading shape="card" count={5} />;
  }
  const problems = data.checks.filter((c) => !c.ok).length;
  const b = data.last_backup;

  return (
    <div className="space-y-4">
      <section className="card space-y-2" aria-labelledby="checks-title">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 id="checks-title" className="font-medium">
            {t('Checks')}
          </h2>
          <button type="button" className="btn-quiet" onClick={load}>
            {t('Check again')}
          </button>
        </div>
        <p role="status" className={`text-sm ${problems ? 'text-danger' : 'text-ok'}`}>
          {problems ? tp(problems, '{n} check needs a look.', '{n} checks need a look.') : t('Everything checks out.')}
        </p>
        <ul className="divide-y divide-line">
          {data.checks.map((c) => (
            <Check key={c.name} check={c} />
          ))}
        </ul>
      </section>

      <section className="card" aria-labelledby="server-title">
        <h2 id="server-title" className="font-medium">
          {t('This server')}
        </h2>
        <dl className="mt-2 grid gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
          <div>
            <dt className="text-muted">{t('Version')}</dt>
            <dd>{t('The Vault {version} (database schema {schema})', { version: data.version, schema: data.schema })}</dd>
          </div>
          <div>
            <dt className="text-muted">{t('Running since')}</dt>
            <dd>
              <When value={data.started_at} />
            </dd>
          </div>
          <div>
            <dt className="text-muted">{t('Runtime')}</dt>
            <dd>{data.runtime}</dd>
          </div>
          <div className="sm:col-span-2">
            <dt className="text-muted">{t('Data folder')}</dt>
            <dd className="break-all font-mono text-xs">{data.data_dir}</dd>
          </div>
          {data.url_base && (
            <div>
              <dt className="text-muted">{t('URL base')}</dt>
              <dd>{data.url_base}</dd>
            </div>
          )}
          <div>
            <dt className="text-muted">{t('Database')}</dt>
            <dd>{size(data.sizes.database)}</dd>
          </div>
          <div>
            <dt className="text-muted">{t('Console and company pictures')}</dt>
            <dd>{size(data.sizes.pictures)}</dd>
          </div>
          <div>
            <dt className="text-muted">{t('IGDB pictures')}</dt>
            <dd>{size(data.sizes.igdb_pictures)}</dd>
          </div>
          <div>
            <dt className="text-muted">{t('Backups')}</dt>
            <dd>{size(data.sizes.backups)}</dd>
          </div>
          <div>
            <dt className="text-muted">{t('Last backup')}</dt>
            <dd>
              {b ? (
                <>
                  <When value={b.created_at} />, {size(b.size)}
                </>
              ) : (
                t('None yet')
              )}
            </dd>
          </div>
          <div>
            <dt className="text-muted">{t('Next daily backup')}</dt>
            <dd>{data.next_daily_backup ? <When value={data.next_daily_backup} /> : t('Daily backups are off')}</dd>
          </div>
        </dl>
      </section>

      <section className="card space-y-2" aria-labelledby="more-title">
        <h2 id="more-title" className="font-medium">
          {t('More info')}
        </h2>
        <ul className="space-y-1 text-sm">
          <li>
            <a href={WEBSITE} target="_blank" rel="noopener noreferrer" className="tap text-copper underline underline-offset-2 hover:decoration-2">
              thevaultdb.app
            </a>
            <span className="text-muted">: {t("The Vault's website, with what's new")}</span>
          </li>
          <li>
            <a href={GUIDE} target="_blank" rel="noopener noreferrer" className="tap text-copper underline underline-offset-2 hover:decoration-2">
              {t('Guides')}
            </a>
            <span className="text-muted">: {t('install, setup, backups and help')}</span>
          </li>
          <li>
            <a href={SOURCE} target="_blank" rel="noopener noreferrer" className="tap text-copper underline underline-offset-2 hover:decoration-2">
              {t('Source code')}
            </a>
            <span className="text-muted">: {t('free and open source under the GPL')}</span>
          </li>
          <li>
            <a href={`${SOURCE}/issues`} target="_blank" rel="noopener noreferrer" className="tap text-copper underline underline-offset-2 hover:decoration-2">
              {t('Report a problem')}
            </a>
            <span className="text-muted">: {t('on GitHub')}</span>
          </li>
        </ul>
        <Diagnostics />
      </section>
    </div>
  );
}
