import { useState } from 'react';
import { Link } from 'react-router';
import { GridViewIcon, ListViewIcon } from './icons.jsx';
import { REQUEST_TAG, requestLines } from './requests.js';
import { pressed } from './pressed.js';
import { t } from './i18n.js';

// Game lists come as rows or as a grid of covers (DESIGN-RULES.md C3): the
// grid grows with the window, from about 100 px a cover on a phone to about
// 180 px, with the name under each and one tag on the corner.

export function ViewSwitch({ view, onChange }) {
  const options = [
    ['list', t('List'), ListViewIcon],
    ['posters', t('Posters'), GridViewIcon],
  ];
  return (
    <div role="group" aria-label={t('View')} className="flex gap-1">
      {options.map(([id, label, Icon]) => (
        <button
          key={id}
          type="button"
          aria-pressed={view === id}
          className={`${pressed(view === id)} flex items-center gap-1.5`}
          onClick={() => onChange(id)}
        >
          <Icon />
          {label}
        </button>
      ))}
    </div>
  );
}

const GRID =
  'grid gap-x-3 gap-y-4 grid-cols-[repeat(auto-fill,minmax(6.25rem,1fr))] sm:grid-cols-[repeat(auto-fill,minmax(7.5rem,1fr))] lg:grid-cols-[repeat(auto-fill,minmax(9rem,1fr))]';

// The one tag a cover carries: how a request stands, else owned, wanted or
// on the server. The colours match the list's tags.
function cornerTag(g) {
  if (g.request && REQUEST_TAG[g.request.status]) {
    return { text: REQUEST_TAG[g.request.status], title: requestLines(g.request).join(' '), tone: 'text-teal' };
  }
  if (g.owned) {
    return {
      text: t('Owned'),
      title: g.mark === 'own' ? t('You marked it as yours') : t("In the server's library, counted as yours"),
      tone: 'text-copper',
    };
  }
  if (g.wanted) return { text: t('Wanted'), title: t('On your wishlist'), tone: 'text-teal' };
  if (g.server === 'owned') return { text: t('Server'), title: t("In Arcadarr's library on the server"), tone: 'text-muted' };
  return null;
}

export function Poster({ src, title }) {
  const [failed, setFailed] = useState(false);
  const box = 'aspect-[3/4] w-full rounded-sm border border-line bg-raised';
  if (!src || failed) {
    return (
      <span aria-hidden="true" className={`${box} flex items-center justify-center p-2 text-center text-xs text-muted`}>
        {title}
      </span>
    );
  }
  return (
    <img
      src={src}
      alt=""
      width={264}
      height={352}
      loading="lazy"
      decoding="async"
      className={`${box} object-cover`}
      onError={() => setFailed(true)}
    />
  );
}

// `linkFor` gives a game's page and `under` the small line under its name.
export function PosterGrid({ games, linkFor, under }) {
  return (
    <ul className={GRID}>
      {games.map((g) => {
        const tag = cornerTag(g);
        const line = under(g);
        return (
          <li key={linkFor(g)}>
            <Link to={linkFor(g)} className="group block rounded-sm focus-visible:outline-2 focus-visible:outline-copper">
              <span className="relative block">
                <Poster src={g.poster} title={g.title} />
                {tag && (
                  <span
                    title={tag.title}
                    className={`absolute left-1.5 top-1.5 rounded-sm border border-line bg-panel/90 px-1.5 py-0.5 font-mono text-[11px] ${tag.tone}`}
                  >
                    {tag.text}
                  </span>
                )}
              </span>
              <span className="mt-1.5 block text-sm leading-snug line-clamp-2 group-hover:text-copper">{g.title}</span>
              {line && <span className="block truncate text-xs text-muted">{line}</span>}
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

// Pulsing covers while a grid is on its way.
export function PosterPlaceholders() {
  return (
    <div className={GRID}>
      {Array.from({ length: 12 }, (_, i) => (
        <div key={i}>
          <div className="aspect-[3/4] w-full rounded-sm bg-raised" />
          <div className="mt-2 h-3.5 w-3/4 rounded-xs bg-raised" />
        </div>
      ))}
    </div>
  );
}
