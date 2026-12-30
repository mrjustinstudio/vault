// The import page's words for why a row didn't come across, and the CSV
// of those rows the person can fix and read in again.

import { N, labels } from './i18n.js';

// Why a row didn't come across, or came without part of it.
export const REASONS = labels({
  platform: N("No console here goes by that platform's name."),
  name: N('No game on that console has that name.'),
  empty: N('The row has no name or no platform.'),
  nothing: N('The row says neither own, want nor a play status.'),
  mark: N("The mark isn't own or want."),
  play: N("The play status isn't one The Vault knows, so only the game came."),
  no_status: N("None of The Vault's play statuses fits this one, so the game came with none. You can set one on its page."),
  choice: N('Several games fit and none was chosen.'),
});

// The rows that didn't come across, as a CSV the person can fix and read in again.
export function leftOverCsv(rows) {
  const cell = (v) => {
    let s = v == null ? '' : String(v);
    if (/^[=+\-@\t\r]/.test(s)) s = `'${s}`;
    return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  const lines = [['line', 'platform', 'name', 'variant', 'mark', 'form', 'play_status', 'rating', 'why']];
  for (const r of rows) {
    lines.push([r.line, r.platform, r.name, r.variant, r.mark, r.form, r.play ?? r.said, r.rating, REASONS[r.reason] || '']);
  }
  return '\ufeff' + lines.map((l) => l.map(cell).join(',')).join('\r\n') + '\r\n';
}


// What a chosen file is sent as: LaunchBox's files are XML, or a zip of them.
export function uploadType(name) {
  const n = name.toLowerCase();
  if (n.endsWith('.zip')) return 'application/zip';
  if (n.endsWith('.xml')) return 'text/xml';
  return 'text/csv';
}
