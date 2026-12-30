import { useState } from 'react';
import { Link, useNavigate } from 'react-router';
import { N, t } from '../i18n.js';

// "Not found": for an address no page has, and for a console, game, series,
// company or year the catalog doesn't hold. A search box and a way home.
const WHAT = {
  page: { title: N('Page not found'), text: N('Nothing lives at this address. The link may be old or mistyped.') },
  console: { title: N('Console not found'), text: N('No console in the catalog has this address.') },
  game: {
    title: N('Game not found'),
    text: N('No game on this console has this address. The game lists may have renamed it since the link was made.'),
  },
  series: { title: N('Series not found'), text: N('No game series in the catalog has this address.') },
  company: { title: N('Company not found'), text: N('No company in the catalog has this address.') },
  year: { title: N('Year not found'), text: N('The timeline has no page for this year.') },
};

export default function NotFound({ what = 'page' }) {
  const { title, text } = WHAT[what] || WHAT.page;
  const [q, setQ] = useState('');
  const navigate = useNavigate();
  const search = (e) => {
    e.preventDefault();
    const words = q.trim();
    navigate(words ? `/search?q=${encodeURIComponent(words)}` : '/search');
  };
  return (
    <section className="card max-w-xl space-y-4" aria-labelledby="not-found">
      <p className="shelfmark">404</p>
      <h1 id="not-found" className="text-2xl font-semibold">
        {t(title)}
      </h1>
      <p className="text-sm text-muted">{t(text)}</p>
      <form role="search" onSubmit={search} className="flex flex-wrap gap-2">
        <label htmlFor="not-found-search" className="sr-only">
          {t('Search for a game, console, series or company')}
        </label>
        <input id="not-found-search" type="search" value={q} onChange={(e) => setQ(e.target.value)}
          placeholder={t('Search for a game, console, series or company')} className="field min-w-0 flex-1" />
        <button className="btn">{t('Search')}</button>
      </form>
      <p>
        <Link to="/" className="btn-quiet">
          {t('Go to the home page')}
        </Link>
      </p>
    </section>
  );
}
