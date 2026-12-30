// How IGDB's details read on a game's page.

import { AREAS } from './format.js';
import { t, tp } from './i18n.js';

// A region's name, in the language in use; one IGDB names that we don't
// (Australia) as it comes.
const regionName = (region) => (region === 'world' ? t('Worldwide') : AREAS[region] || region);

// "1–4 players, 2 online"; or IGDB's modes when it gives no numbers.
export function playersLine(d) {
  const p = d.players;
  const parts = [];
  if (p && p.offline > 1) parts.push(t('1–{n} players', { n: p.offline }));
  else if (p && p.offline === 1) parts.push(t('1 player'));
  if (p && p.offline_coop > 1) parts.push(t('co-op for {n}', { n: p.offline_coop }));
  if (p && p.online > 1) parts.push(t('{n} online', { n: p.online }));
  if (parts.length > 0) return parts.join(', ');
  return d.modes.join(', ');
}

// ["Critics 82 (4 reviews)", "Players 77 (210 ratings)"].
export function scoreLines(scores) {
  if (!scores) return [];
  const lines = [];
  const { critics, players } = scores;
  if (critics) lines.push(tp(critics.count, 'Critics {score} ({n} review)', 'Critics {score} ({n} reviews)', { score: critics.score }));
  if (players) lines.push(tp(players.count, 'Players {score} ({n} rating)', 'Players {score} ({n} ratings)', { score: players.score }));
  return lines;
}

// ["Japan: Dec 17, 1987", "North America: Dec 1987"].
export function releaseLines(releases) {
  return (releases || []).map((r) => (r.region ? t('{region}: {date}', { region: regionName(r.region), date: r.date }) : r.date));
}
