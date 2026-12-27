// Dark or light. The choice is kept on this device; with none saved, the
// device's own setting decides.

const KEY = 'vault-theme';
const BAR = { dark: '#111316', light: '#f3efe7' };

export function savedTheme() {
  try {
    const saved = localStorage.getItem(KEY);
    if (saved === 'light' || saved === 'dark') return saved;
  } catch {
    // storage turned off: fall through to the device setting
  }
  if (typeof window !== 'undefined' && typeof window.matchMedia === 'function') {
    return window.matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark';
  }
  return 'dark';
}

export function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.setAttribute('content', BAR[theme] || BAR.dark);
}

export function storeTheme(theme) {
  try {
    localStorage.setItem(KEY, theme);
  } catch {
    // still switch for this visit
  }
  applyTheme(theme);
}
