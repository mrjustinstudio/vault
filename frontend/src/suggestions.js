// Words for the suggestions (pages/ForYou.jsx, api/suggest.py).
import { t } from './i18n.js';

// Why a game is suggested, in words.
export function reasonText(r) {
  if (!r) return null;
  if (r.kind === 'liked') return r.score == null ? t('Players rate it well.') : t('Players rate it {n} on IGDB.', { n: r.score });
  if (r.kind === 'together') return t('It suits the others, and nothing you rated says no.');
  const because = t('Because you gave {game} {n}', { game: r.game.title, n: r.rating });
  const what = {
    series: t('the same series: {name}', { name: r.name }),
    dev: t('the same developer: {name}', { name: r.name }),
    similar: t('IGDB calls them similar'),
    genre: t('also {name}', { name: r.name }),
    theme: t('also {name}', { name: r.name }),
  }[r.why];
  return what ? `${because} · ${what}` : because;
}
