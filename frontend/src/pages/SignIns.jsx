import { useState } from 'react';
import { api } from '../api.js';
import ConfirmDialog from '../ConfirmDialog.jsx';
import { formatWhen } from '../format.js';
import { t } from '../i18n.js';
import { useApi } from '../useApi.js';
import { Tag } from './GameList.jsx';

// My account: every browser (and, later, phone) signed in to this profile.
// Signing one out ends it on the server, so a lost phone or a copied cookie
// stops working at once; signing out everywhere keeps the password.
export default function SignIns({ onDone }) {
  const { data, error, reload } = useApi('/auth/sign-ins');
  const [busy, setBusy] = useState(null);
  const [problem, setProblem] = useState(null);
  const [asking, setAsking] = useState(false);

  const end = async (row) => {
    setBusy(row.id);
    setProblem(null);
    try {
      await api(`/auth/sign-ins/${row.id}`, { method: 'DELETE' });
      if (row.current) {
        await onDone();
        return;
      }
      reload();
    } catch (err) {
      setProblem(err.message);
    }
    setBusy(null);
  };

  const everywhere = async () => {
    setBusy('all');
    setProblem(null);
    try {
      await api('/auth/logout-everywhere', { method: 'POST' });
      await onDone();
    } catch (err) {
      setProblem(err.message);
      setBusy(null);
    }
  };

  const rows = data ? data.sign_ins : null;
  return (
    <section className="card max-w-xl space-y-3" aria-labelledby="sign-ins-title">
      <h2 id="sign-ins-title" className="text-lg font-medium">
        {t('Where you’re signed in')}
      </h2>
      <p className="text-sm text-muted">
        {t('Every browser and phone signed in to your profile. Sign out one you’ve lost or don’t use. Signing out everywhere keeps your password.')}
      </p>
      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
      {rows && (
        <ul className="divide-y divide-line">
          {rows.map((row) => (
            <li key={row.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2">
              <div className="mr-auto min-w-0">
                <p className="font-medium">
                  {row.label || (row.kind === 'phone' ? t('A phone') : t('A browser'))}
                  {row.current && (
                    <span className="ml-2">
                      <Tag tone="copper">{t('This one')}</Tag>
                    </span>
                  )}
                </p>
                <p className="text-xs text-muted">
                  {t('Signed in {first} · last used {last}', { first: formatWhen(row.created_at), last: formatWhen(row.last_seen_at) })}
                </p>
              </div>
              <button
                type="button"
                className="btn-quiet min-h-[44px] md:min-h-0"
                disabled={busy !== null}
                aria-label={t('Sign out {where}', { where: row.label || (row.kind === 'phone' ? t('A phone') : t('A browser')) })}
                onClick={() => end(row)}
              >
                {t('Sign out')}
              </button>
            </li>
          ))}
        </ul>
      )}
      {problem && (
        <p role="alert" className="text-sm text-danger">
          {problem}
        </p>
      )}
      <button type="button" className="btn-danger" disabled={busy !== null} onClick={() => setAsking(true)}>
        {t('Sign out everywhere')}
      </button>
      {asking && (
        <ConfirmDialog
          title={t('Sign out everywhere?')}
          action={t('Sign out everywhere')}
          busy={busy === 'all'}
          onCancel={() => setAsking(false)}
          onConfirm={everywhere}
        >
          <p>{t('Every browser and phone signed in to your profile is signed out, this one too. Your password stays the same.')}</p>
        </ConfirmDialog>
      )}
    </section>
  );
}
