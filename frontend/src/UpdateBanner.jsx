import { useEffect, useState } from 'react';
import { Link } from 'react-router';
import { api } from './api.js';
import { t } from './i18n.js';

// For admins: a small line when a newer release is out, until dismissed for
// that version. The server checks GitHub once a day (System > Updates).
const DISMISSED = 'vault-update-dismissed';

export default function UpdateBanner() {
  const [update, setUpdate] = useState(null);
  const [dismissed, setDismissed] = useState(() => localStorage.getItem(DISMISSED));

  useEffect(() => {
    let live = true;
    api('/system/update')
      .then((u) => live && setUpdate(u))
      .catch(() => {});
    return () => {
      live = false;
    };
  }, []);

  if (!update || !update.available || !update.latest || dismissed === update.latest.version) return null;
  const dismiss = () => {
    localStorage.setItem(DISMISSED, update.latest.version);
    setDismissed(update.latest.version);
  };
  return (
    <div role="status" className="mb-4 flex flex-wrap items-center gap-x-4 gap-y-1 rounded-md border border-copper bg-panel px-3 py-2 text-sm">
      <span>
        {t('The Vault {version} is out (this server runs {current}).', {
          version: update.latest.version,
          current: update.current,
        })}
      </span>
      <Link to="/system/updates" className="tap text-copper underline underline-offset-2">
        {t("What's new")}
      </Link>
      <button type="button" className="btn-quiet ml-auto" onClick={dismiss}>
        {t('Hide')}
      </button>
    </div>
  );
}
