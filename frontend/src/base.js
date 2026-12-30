// The site's root path. The server writes it into the page's <base> tag:
// "/vault/" when The Vault is served under a sub-path (THEVAULT_URL_BASE),
// "/" at the site's root. Without a sub-path this gives "".

export function siteBase() {
  const href = document.querySelector('base')?.getAttribute('href') || '/';
  if (!href.startsWith('/') || href.startsWith('//')) return '';
  return href.replace(/\/+$/, '');
}

// An address on this site, from one that starts at its root ("/api/...").
export function withBase(path) {
  return siteBase() + path;
}
