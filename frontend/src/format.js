// Small helpers for showing dates, numbers and console kinds the same way everywhere.

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

// "1983-07-15" -> "Jul 15, 1983"; "1983-07" -> "Jul 1983"; "1983" -> "1983".
export function formatDate(text) {
  if (!text) return '';
  const [year, month, day] = text.split('-');
  if (!month) return year;
  const name = MONTHS[Number(month) - 1] || month;
  return day ? `${name} ${Number(day)}, ${year}` : `${name} ${year}`;
}

// 61910000 -> "61.9 million"; 850000 -> "850,000".
export function formatUnits(n) {
  if (n === null || n === undefined) return '';
  if (n >= 1e6) {
    const millions = n / 1e6;
    const shown = millions >= 100 ? String(Math.round(millions)) : millions.toFixed(1).replace(/\.0$/, '');
    return `${shown} million`;
  }
  return n.toLocaleString('en-US');
}

// 1 -> "1st", 2 -> "2nd", 9 -> "9th".
export function ordinal(n) {
  const tail = n % 100 >= 11 && n % 100 <= 13 ? 'th' : { 1: 'st', 2: 'nd', 3: 'rd' }[n % 10] || 'th';
  return `${n}${tail}`;
}

// Each kind's name and bar color on the timeline.
export const KINDS = {
  home: { label: 'Home console', bar: 'bg-copper' },
  handheld: { label: 'Handheld', bar: 'bg-teal' },
  hybrid: { label: 'Hybrid', bar: 'bg-linear-to-r from-copper to-teal' },
  'add-on': { label: 'Add-on', bar: 'bg-muted' },
};

export const kindLabel = (kind) => (KINDS[kind] ? KINDS[kind].label : kind);

// How a console's run reads: "1983 to 2003", "2020 to now", "1990, end not known".
export function runText(c) {
  if (c.start === null || c.start === undefined) return 'Launch date not known';
  if (c.end_status === 'ended') return c.end === c.start ? String(c.start) : `${c.start} to ${c.end}`;
  if (c.end_status === 'on_sale') return `${c.start} to now`;
  return `${c.start}, end not known`;
}

// The three regions games are sorted into, as the lists name them.
export const AREAS = { na: 'North America', eu: 'Europe', jp: 'Japan' };
export const AREA_SHORT = { na: 'NA', eu: 'EU', jp: 'JP' };

// 40976 -> "40 KB"; 700000100 -> "668 MB"; 4700000000 -> "4.4 GB".
export function formatSize(n) {
  if (!n) return '';
  const units = ['bytes', 'KB', 'MB', 'GB', 'TB'];
  let value = n;
  let i = 0;
  while (value >= 1024 && i < units.length - 1) {
    value /= 1024;
    i += 1;
  }
  const shown = i === 0 || value >= 10 ? String(Math.round(value)) : value.toFixed(1).replace(/\.0$/, '');
  return `${shown} ${units[i]}`;
}
