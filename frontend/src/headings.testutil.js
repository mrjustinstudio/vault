// For tests only: where a page's headings skip a level (an h1 straight to
// an h3, say), as "h1 to h3". Screen readers list a page by its headings,
// and a skipped level reads as a missing section; axe checks the same thing.
// A whole page starts at its h1; with anyStart, a part drawn on its own (a
// card, a dialog) may start at its own level.
export function headingSkips(root = document.body, { anyStart = false } = {}) {
  const levels = [...root.querySelectorAll('h1, h2, h3, h4, h5, h6, [role="heading"]')].map((h) =>
    Number(h.getAttribute('aria-level') || h.tagName.slice(1)),
  );
  const skips = [];
  let last = anyStart && levels.length ? levels[0] - 1 : 0;
  for (const level of levels) {
    if (level > last + 1) skips.push(`h${last} to h${level}`);
    last = level;
  }
  return skips;
}
