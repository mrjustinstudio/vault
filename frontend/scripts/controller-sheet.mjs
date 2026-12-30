// Draws every rating controller on one page, light and dark, at the small
// size lists use (16 px) and large, filled, half and outline, with two
// ratings written out. For showing the drawings before they go in, and for
// the app's pictures. Usage: node scripts/controller-sheet.mjs <out.html>
// Open the file in a browser, or have one save it as a picture.
import { writeFileSync } from 'node:fs';
import { SHAPES, STYLE_IDS, controllersFor } from '../src/controllerShapes.js';

const NAMES = {
  stick: 'Joystick',
  keypad: 'Keypad and disc',
  flat: 'Flat pad',
  rounded: 'Rounded pad',
  three: 'Three-handled pad',
  twin: 'Pad with side-by-side sticks',
  offset: 'Pad with offset sticks',
  remote: 'Motion remote',
  handheld: 'Handheld',
  keyboard: 'Keyboard and mouse',
};
const THEMES = {
  dark: { base: 'rgb(17 19 22)', panel: 'rgb(26 30 35)', ink: 'rgb(231 228 222)', muted: 'rgb(150 157 165)', copper: 'rgb(208 129 74)', line: 'rgb(50 56 64)' },
  light: { base: 'rgb(243 239 231)', panel: 'rgb(252 250 245)', ink: 'rgb(30 32 36)', muted: 'rgb(92 98 106)', copper: 'rgb(148 80 36)', line: 'rgb(212 204 190)' },
};
const RING = 2.6;
let next = 0;

const attr = (attrs) =>
  Object.entries(attrs)
    .map(([k, v]) => `${k === 'fillRule' ? 'fill-rule' : k}="${v}"`)
    .join(' ');
const shapes = (list, paint) => list.map(([tag, a]) => `<${tag} ${attr(a)} ${paint}/>`).join('');

function svg(style, state, size, theme) {
  const { body, holes } = SHAPES[style];
  const id = `c${next++}`;
  const box = 'x="-1" y="-1" width="26" height="26"';
  const outer = `fill="white" stroke="white" stroke-width="${RING}" stroke-linejoin="round"`;
  return `<svg viewBox="-1 -1 26 26" width="${size}" height="${size}">
<defs>
<mask id="${id}s" maskUnits="userSpaceOnUse" ${box}>${shapes(body, outer)}${shapes(holes, 'fill="black"')}</mask>
<mask id="${id}l" maskUnits="userSpaceOnUse" ${box}>${shapes(body, outer)}${shapes(body, 'fill="black"')}${shapes(holes, 'fill="none" stroke="white" stroke-width="1"')}</mask>
<clipPath id="${id}h"><rect x="-1" y="-1" width="13" height="26"/></clipPath>
<clipPath id="${id}r"><rect x="12" y="-1" width="13" height="26"/></clipPath>
</defs>
${state !== 'full' ? `<rect ${box} mask="url(#${id}l)" ${state === 'half' ? `clip-path="url(#${id}r)"` : ''} fill="${theme.muted}"/>` : ''}
${state !== 'none' ? `<rect ${box} mask="url(#${id}s)" ${state === 'half' ? `clip-path="url(#${id}h)"` : ''} fill="${theme.copper}"/>` : ''}
</svg>`;
}

const rating = (style, value, size, theme) =>
  `<span class="rating">${controllersFor(value)
    .map((s) => svg(style, s, size, theme))
    .join('')}<b>${value}</b></span>`;

function panel(name, theme) {
  const rows = STYLE_IDS.map(
    (style) => `<tr>
<th>${NAMES[style]}</th>
<td>${['full', 'half', 'none'].map((s) => svg(style, s, 16, theme)).join(' ')}</td>
<td>${['full', 'half', 'none'].map((s) => svg(style, s, 56, theme)).join(' ')}</td>
<td>${rating(style, 60, 16, theme)}<br>${rating(style, 70, 24, theme)}</td>
</tr>`,
  ).join('');
  return `<section style="background:${theme.panel};color:${theme.ink};border-color:${theme.line}">
<h2>${name}</h2>
<table><tr><th></th><td class="head">16 px: filled, half, outline</td><td class="head">Large</td><td class="head">Rated 60, and 70</td></tr>${rows}</table>
</section>`;
}

const html = `<!doctype html><html><head><meta charset="utf-8"><title>The Vault: rating controllers</title>
<style>
body{margin:0;padding:24px;background:#888;font:15px system-ui,sans-serif;display:flex;gap:24px;align-items:flex-start}
section{border:1px solid;border-radius:10px;padding:16px 20px}
h2{margin:0 0 8px;font-size:18px}
th{text-align:left;font-weight:600;padding:6px 16px 6px 0;white-space:nowrap}
td{padding:6px 16px 6px 0;vertical-align:middle;white-space:nowrap}
td.head{font-size:12px;opacity:.75}
svg{vertical-align:middle}
.rating{display:inline-flex;align-items:center;gap:2px;margin:2px 0}
.rating b{font:12px ui-monospace,monospace;margin-left:6px;opacity:.8}
</style></head><body>${panel('Dark', THEMES.dark)}${panel('Light', THEMES.light)}</body></html>`;

const out = process.argv[2];
if (!out) {
  console.error('Usage: node scripts/controller-sheet.mjs <out.html>');
  process.exit(1);
}
writeFileSync(out, html);
console.log(`Wrote ${out}`);
