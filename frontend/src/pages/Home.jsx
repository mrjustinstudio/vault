import { useState } from 'react';
import { Link, useNavigate } from 'react-router';
import { t } from '../i18n.js';

export default function Home({ user }) {
  const [typed, setTyped] = useState('');
  const navigate = useNavigate();

  const search = (e) => {
    e.preventDefault();
    const q = typed.trim();
    navigate(q ? `/search?${new URLSearchParams({ q })}` : '/search');
  };

  return (
    <div className="space-y-6">
      <section className="card">
        <p className="shelfmark">{t('Front hall')}</p>
        <h1 className="mt-1 text-2xl font-semibold">{t('Welcome, {name}', { name: user.display_name || user.username })}</h1>
        <p className="mt-2 text-sm text-muted">
          {t("Every console on the timeline, and every game on its console's page.")}
        </p>
        <form role="search" onSubmit={search} className="mt-4 flex gap-2">
          <label className="flex-1">
            <span className="sr-only">{t('Search The Vault')}</span>
            <input
              type="search"
              className="field"
              placeholder={t('Find a game, console, series or company')}
              value={typed}
              onChange={(e) => setTyped(e.target.value)}
            />
          </label>
          <button type="submit" className="btn">
            {t('Search')}
          </button>
        </form>
        <div className="mt-4 flex flex-wrap gap-2">
          <Link to="/timeline" className="btn-quiet">
            {t('Open the timeline')}
          </Link>
          <Link to="/consoles" className="btn-quiet">
            {t('Browse consoles')}
          </Link>
        </div>
      </section>
    </div>
  );
}
