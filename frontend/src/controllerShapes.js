// The controllers a rating is drawn with: our own simple drawings in the
// spirit of each era of game consoles. No logos or names, and none traced
// from a real product. Each is drawn on a 24 x 24 grid from plain shapes:
// `body` is the outline, `holes` are the buttons and sticks cut out of it.
// Kept as data, so the website (controllers.jsx) and the picture of all of
// them (scripts/controller-sheet.mjs) draw exactly the same thing.

const rect = (x, y, width, height, rx = 0) => ['rect', { x, y, width, height, rx }];
const circle = (cx, cy, r) => ['circle', { cx, cy, r }];
const path = (d) => ['path', { d, fillRule: 'evenodd' }];
const n = (x) => +x.toFixed(2);
// A plus sign (a direction pad) centred on cx, cy, `size` across with arms
// `arm` wide. One outline, so drawn as a line it has no lines crossing
// inside it.
const cross = (cx, cy, size, arm) => {
  const h = size / 2;
  const b = arm / 2;
  const l = n(h - b);
  return [path(`M${n(cx - b)} ${n(cy - h)}h${arm}v${l}h${l}v${arm}h${-l}v${l}h${-arm}v${-l}h${-l}v${-arm}h${l}z`)];
};
// Four round buttons in a diamond, `gap` from the middle.
const diamond = (cx, cy, gap, r) => [circle(cx, cy - gap, r), circle(cx + gap, cy, r), circle(cx, cy + gap, r), circle(cx - gap, cy, r)];

export const SHAPES = {
  // A box with a stick and one button.
  stick: {
    body: [rect(3.5, 14, 17, 7.5, 2), rect(10.75, 6.5, 2.5, 9), circle(12, 5.5, 3.3), rect(5, 11.8, 4, 3, 1.2)],
    holes: [rect(6, 17, 12, 1.4, 0.7)],
  },
  // A tall pad with a number keypad and a disc.
  keypad: {
    body: [rect(6, 1.5, 12, 21, 2.5)],
    holes: [
      rect(7.9, 3.8, 2.2, 2.2, 0.4),
      rect(10.9, 3.8, 2.2, 2.2, 0.4),
      rect(13.9, 3.8, 2.2, 2.2, 0.4),
      rect(7.9, 7, 2.2, 2.2, 0.4),
      rect(10.9, 7, 2.2, 2.2, 0.4),
      rect(13.9, 7, 2.2, 2.2, 0.4),
      ['path', { d: 'M12 13.2a4.3 4.3 0 1 0 0 8.6a4.3 4.3 0 1 0 0-8.6zm0 2.6a1.7 1.7 0 1 1 0 3.4a1.7 1.7 0 1 1 0-3.4z', fillRule: 'evenodd' }],
    ],
  },
  // A flat rectangle with a direction pad and two round buttons.
  flat: {
    body: [rect(1.5, 7, 21, 10, 1.6)],
    holes: [...cross(6.3, 12, 5.2, 1.9), circle(15.8, 13, 1.5), circle(19.3, 13, 1.5), rect(10.2, 11, 2.6, 1, 0.5)],
  },
  // Round at both ends, four buttons in a diamond.
  rounded: {
    body: [circle(6.8, 12, 5.6), circle(17.2, 12, 5.6), rect(6.8, 7.6, 10.4, 8.8)],
    holes: [...cross(6.8, 12, 5, 1.8), ...diamond(17.2, 12, 2.5, 1.15)],
  },
  // A bar with three handles hanging from it.
  three: {
    body: [rect(1.5, 5, 21, 7, 3.2), rect(2, 8, 5, 11, 2.5), rect(9.5, 9, 5, 12.5, 2.5), rect(17, 8, 5, 11, 2.5)],
    holes: [...cross(4.9, 8.6, 3.6, 1.3), circle(19.2, 7.6, 0.95), circle(17.4, 9.4, 0.95), circle(12, 13.2, 1.5)],
  },
  // Long grips, a pad and four buttons on top, the two sticks side by side
  // below them, a touch panel between.
  twin: {
    body: [
      path(
        'M6.8 5.6H17.2C19.8 5.6 20.9 6.8 21.4 9L22.8 15.4C23.4 18.2 22.2 19.8 20.5 19.8C19 19.8 18.1 18.9 17.4 17.5L16.1 15H7.9L6.6 17.5C5.9 18.9 5 19.8 3.5 19.8C1.8 19.8 .6 18.2 1.2 15.4L2.6 9C3.1 6.8 4.2 5.6 6.8 5.6Z',
      ),
    ],
    holes: [
      ...cross(5.9, 9.6, 3.9, 1.4),
      ...diamond(18.1, 9.6, 1.95, 0.72),
      circle(9.4, 13, 1.6),
      circle(14.6, 13, 1.6),
      rect(9.4, 6.9, 5.2, 2.7, 0.6),
    ],
  },
  // Rounder grips, the sticks apart: the left one high, the right one low,
  // the pad below and the buttons above.
  offset: {
    body: [
      path(
        'M7.6 5.4C8.8 5.4 9.2 6 10.2 6H13.8C14.8 6 15.2 5.4 16.4 5.4C19.4 5.4 20.6 7 21.3 9.4C22.1 12 23 14.6 23 16.8C23 18.8 21.9 20 20.4 20C18.7 20 17.8 18.7 16.8 17.4C16 16.3 15.4 15.8 14.2 15.8H9.8C8.6 15.8 8 16.3 7.2 17.4C6.2 18.7 5.3 20 3.6 20C2.1 20 1 18.8 1 16.8C1 14.6 1.9 12 2.7 9.4C3.4 7 4.6 5.4 7.6 5.4Z',
      ),
    ],
    holes: [circle(6.5, 9.3, 1.75), ...cross(9.3, 13.1, 3.5, 1.3), ...diamond(17.4, 9.4, 1.95, 0.75), circle(14.7, 13.1, 1.65)],
  },
  // A slim remote held in one hand.
  remote: {
    body: [rect(8.5, 1.5, 7, 21, 3.2)],
    holes: [...cross(12, 6.2, 3.8, 1.35), circle(12, 10.6, 1.35), circle(12, 16, 0.8), circle(12, 18.4, 0.8)],
  },
  // A handheld with its screen.
  handheld: {
    body: [rect(5, 1.5, 14, 21, 2.2)],
    holes: [rect(7, 3.5, 10, 8, 0.8), ...cross(9, 16, 3.8, 1.35), circle(14.4, 17, 1.1), circle(16.4, 15, 1.1)],
  },
  // A keyboard and a mouse beside it.
  keyboard: {
    body: [rect(0.8, 9, 16.4, 9.5, 1.5), rect(18.5, 8, 4.8, 8, 2.4)],
    holes: [
      rect(2.6, 10.8, 2.4, 1.8, 0.3),
      rect(5.9, 10.8, 2.4, 1.8, 0.3),
      rect(9.2, 10.8, 2.4, 1.8, 0.3),
      rect(12.5, 10.8, 2.4, 1.8, 0.3),
      rect(4.2, 13.4, 2.4, 1.8, 0.3),
      rect(7.5, 13.4, 2.4, 1.8, 0.3),
      rect(10.8, 13.4, 2.4, 1.8, 0.3),
      rect(5, 16, 8, 1.3, 0.3),
      rect(20.65, 8, 0.5, 3),
    ],
  },
};

export const STYLE_IDS = Object.keys(SHAPES);

// Which drawing matches each console, by its slug; by its kind otherwise:
// handhelds and hybrids get the handheld, computers the keyboard, everything
// else the pad with side-by-side sticks.
const BY_CONSOLE = {
  odyssey: 'stick',
  channelf: 'stick',
  a2600: 'stick',
  odyssey2: 'stick',
  astrocade: 'stick',
  vectrex: 'stick',
  a7800: 'stick',
  neogeo: 'stick',
  intellivision: 'keypad',
  coleco: 'keypad',
  a5200: 'keypad',
  arcadia2001: 'keypad',
  jaguar: 'keypad',
  nes: 'flat',
  famicom_fds: 'flat',
  sg1000: 'flat',
  sms: 'flat',
  pcengine: 'flat',
  pcecd: 'flat',
  cdi: 'flat',
  snes: 'rounded',
  md: 'rounded',
  megacd: 'rounded',
  '32x': 'rounded',
  '3do': 'rounded',
  saturn: 'rounded',
  pcfx: 'rounded',
  neogeocd: 'rounded',
  cd32: 'rounded',
  n64: 'three',
  n64dd: 'three',
  // Sticks side by side.
  ps1: 'twin',
  ps2: 'twin',
  ps3: 'twin',
  ps4: 'twin',
  ps5: 'twin',
  // Sticks apart, the left one high. The Dreamcast has one stick, high on
  // the left, so this is the closest.
  dreamcast: 'offset',
  gamecube: 'offset',
  xbox: 'offset',
  xbox360: 'offset',
  xboxone: 'offset',
  xboxseries: 'offset',
  wii: 'remote',
  wiiu: 'handheld',
  // Handhelds, and consoles that are handhelds too.
  microvision: 'handheld',
  gameandwatch: 'handheld',
  gb: 'handheld',
  lynx: 'handheld',
  gg: 'handheld',
  turboexpress: 'handheld',
  vboy: 'handheld',
  gbc: 'handheld',
  ngp: 'handheld',
  ngpc: 'handheld',
  ws: 'handheld',
  wsc: 'handheld',
  gamecom: 'handheld',
  gba: 'handheld',
  ngage: 'handheld',
  pokemini: 'handheld',
  nds: 'handheld',
  psp: 'handheld',
  '3ds': 'handheld',
  vita: 'handheld',
  switch: 'handheld',
  switch2: 'handheld',
};

// The drawing for a console, by its slug (or { slug, kind }). A console
// added later that isn't listed goes by its kind when that is known.
export function styleForConsole(console) {
  if (!console) return 'twin';
  const slug = typeof console === 'string' ? console : console.slug;
  const known = BY_CONSOLE[slug];
  if (known) return known;
  const kind = typeof console === 'string' ? null : console.kind;
  if (kind === 'handheld' || kind === 'hybrid') return 'handheld';
  if (kind === 'computer') return 'keyboard';
  return 'twin';
}

// The drawing one person sees: their own pick, or the console's.
export function styleFor(user, console) {
  return (user?.controller_style && SHAPES[user.controller_style] && user.controller_style) || styleForConsole(console);
}

// A rating out of 100 as controllers out of five, to the nearest half:
// 60 is three, 70 three and a half.
export function controllersFor(rating) {
  if (rating == null) return [];
  const halves = Math.round(Math.max(0, Math.min(100, rating)) / 10);
  return Array.from({ length: 5 }, (_, i) => (halves >= 2 * (i + 1) ? 'full' : halves === 2 * i + 1 ? 'half' : 'none'));
}
