// How IGDB's details read on a game's page.

import { AREAS } from './format.js';

const REGION_NAMES = { ...AREAS, world: 'Worldwide' };

// "1–4 players, 2 online"; or IGDB's modes when it gives no numbers.
export function playersLine(d) {
  const p = d.players;
  const parts = [];
  if (p && p.offline > 1) parts.push(`1–${p.offline} players`);
  else if (p && p.offline === 1) parts.push('1 player');
  if (p && p.offline_coop > 1) parts.push(`co-op for ${p.offline_coop}`);
  if (p && p.online > 1) parts.push(`${p.online} online`);
  if (parts.length > 0) return parts.join(', ');
  return d.modes.join(', ');
}

// ["Critics 82 (4 reviews)", "Players 77 (210 ratings)"].
export function scoreLines(scores) {
  if (!scores) return [];
  const lines = [];
  const { critics, players } = scores;
  if (critics) lines.push(`Critics ${critics.score} (${critics.count.toLocaleString()} ${critics.count === 1 ? 'review' : 'reviews'})`);
  if (players) lines.push(`Players ${players.score} (${players.count.toLocaleString()} ${players.count === 1 ? 'rating' : 'ratings'})`);
  return lines;
}

// ["Japan: Dec 17, 1987", "North America: Dec 1987"].
export function releaseLines(releases) {
  return (releases || []).map((r) => (r.region ? `${REGION_NAMES[r.region] || r.region}: ${r.date}` : r.date));
}
