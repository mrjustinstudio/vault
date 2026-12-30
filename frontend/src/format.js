// Small helpers for showing dates, numbers and console kinds the same way
// everywhere, in the language the pages are in (i18n.js).
import { N, currentLanguage, labels, t } from './i18n.js';

// The Intl locale for the language in use: English keeps the US style.
const locale = () => (currentLanguage() === 'en' ? 'en-US' : currentLanguage());

// Formatters, made once per language.
const made = new Map();
function fmt(kind, options) {
  const key = `${locale()} ${kind}`;
  if (!made.has(key)) {
    made.set(key, kind === 'relative' ? new Intl.RelativeTimeFormat(locale(), options) : new Intl.DateTimeFormat(locale(), options));
  }
  return made.get(key);
}

// "1983-07-15" -> "Jul 15, 1983"; "1983-07" -> "Jul 1983"; "1983" -> "1983"
// (in German "15. Juli 1983", and so on).
export function formatDate(text) {
  if (!text) return '';
  const [year, month, day] = text.split('-');
  if (!month) return year;
  const m = Number(month);
  if (!(m >= 1 && m <= 12)) return text;
  // Noon UTC, shown in UTC, so no time zone moves the day.
  const d = new Date(Date.UTC(Number(year), m - 1, day ? Number(day) : 1, 12));
  return day
    ? fmt('date', { month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC' }).format(d)
    : fmt('month', { month: 'short', year: 'numeric', timeZone: 'UTC' }).format(d);
}

// A number the way the language writes it: 41,225 or 41.225.
export function formatNumber(n) {
  return n === null || n === undefined ? '' : n.toLocaleString(locale());
}

// 61910000 -> "61.9 million"; 850000 -> "850,000".
export function formatUnits(n) {
  if (n === null || n === undefined) return '';
  if (n >= 1e6) {
    const millions = n / 1e6;
    const shown = millions >= 100 ? String(Math.round(millions)) : millions.toFixed(1).replace(/\.0$/, '');
    return t('{n} million', { n: Number(shown).toLocaleString(locale()) });
  }
  return n.toLocaleString(locale());
}

// 1 -> "1st", 2 -> "2nd", 9 -> "9th" (English only).
export function ordinal(n) {
  const tail = n % 100 >= 11 && n % 100 <= 13 ? 'th' : { 1: 'st', 2: 'nd', 3: 'rd' }[n % 10] || 'th';
  return `${n}${tail}`;
}

// "3rd generation" in English; "Generation 3" put into other languages.
export function generationName(n) {
  return currentLanguage() === 'en' ? `${ordinal(n)} generation` : t('Generation {n}', { n });
}

// Each kind's name and bar color on the timeline.
export const KINDS = {
  home: labels({ label: N('Home console'), bar: 'bg-copper' }),
  handheld: labels({ label: N('Handheld'), bar: 'bg-teal' }),
  hybrid: labels({ label: N('Hybrid'), bar: 'bg-linear-to-r from-copper to-teal' }),
  'add-on': labels({ label: N('Add-on'), bar: 'bg-muted' }),
};

export const kindLabel = (kind) => (KINDS[kind] ? KINDS[kind].label : kind);

// How a console's run reads: "1983 to 2003", "2020 to now", "1990, end not known".
export function runText(c) {
  if (c.start === null || c.start === undefined) return t('Launch date not known');
  if (c.end_status === 'ended') return c.end === c.start ? String(c.start) : t('{start} to {end}', { start: c.start, end: c.end });
  if (c.end_status === 'on_sale') return t('{start} to now', { start: c.start });
  return t('{start}, end not known', { start: c.start });
}

// The three regions games are sorted into, as the lists name them.
export const AREAS = labels({ na: N('North America'), eu: N('Europe'), jp: N('Japan') });

// Where someone is with a game, apart from owning or wanting it.
// Read the names with t(): PLAY.map(([id, name]) => t(name)).
export const PLAY = [
  ['playing', N('Playing')],
  ['finished', N('Finished')],
  ['backlog', N('Backlog')],
  ['dropped', N('Dropped')],
  ['played', N('Played')],
];
export const PLAY_LABEL = labels(Object.fromEntries(PLAY));
export const AREA_SHORT = { na: 'NA', eu: 'EU', jp: 'JP' };

// 40976 -> "40 KB"; 700000100 -> "668 MB"; 4700000000 -> "4.4 GB".
export function formatSize(n) {
  if (!n) return '';
  const units = [t('bytes'), 'KB', 'MB', 'GB', 'TB'];
  let value = n;
  let i = 0;
  while (value >= 1024 && i < units.length - 1) {
    value /= 1024;
    i += 1;
  }
  const shown = i === 0 || value >= 10 ? String(Math.round(value)) : value.toFixed(1).replace(/\.0$/, '');
  return `${Number(shown).toLocaleString(locale())} ${units[i]}`;
}

// Moments (a backup, a sign-in, a task's run), the same on every page
// (DESIGN-RULES.md, A2.4): "Dec 29, 2026" and "1:04 PM", in this device's
// time zone. Under a day away, "2 hours ago" or "in 3 hours" instead, with
// the exact time kept for hovering (When, in when.jsx). In the language the
// pages are in.
const DAY = { month: 'short', day: 'numeric', year: 'numeric' };
const TIME = { hour: 'numeric', minute: '2-digit' };
const SECONDS = { hour: 'numeric', minute: '2-digit', second: '2-digit' };
const DAY_MS = 24 * 60 * 60 * 1000;

function toDate(value) {
  if (!value) return null;
  const d = value instanceof Date ? value : new Date(value);
  return Number.isNaN(d.getTime()) ? null : d;
}

// "Dec 29, 2026"
export function formatDay(value) {
  const d = toDate(value);
  return d ? fmt('day', DAY).format(d) : '';
}

// "Dec 29, 2026, 1:04 PM" (with seconds: "1:04:05 PM", for logs).
export function formatMoment(value, { seconds = false } = {}) {
  const d = toDate(value);
  return d ? `${fmt('day', DAY).format(d)}, ${seconds ? fmt('seconds', SECONDS).format(d) : fmt('time', TIME).format(d)}` : '';
}

// "just now", "5 minutes ago", "in 3 hours" when under a day away;
// otherwise the full moment.
export function formatWhen(value, now = Date.now()) {
  const d = toDate(value);
  if (!d) return '';
  const diff = d.getTime() - now;
  const away = Math.abs(diff);
  if (away >= DAY_MS) return formatMoment(d);
  if (away < 60 * 1000) return t('just now');
  if (away < 60 * 60 * 1000) return fmt('relative', { numeric: 'auto' }).format(Math.round(diff / 60000), 'minute');
  return fmt('relative', { numeric: 'auto' }).format(Math.round(diff / 3600000), 'hour');
}
