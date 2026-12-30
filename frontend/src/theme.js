// Light or dark. The choice (System, Light or Dark) is kept on this device.
// System, the default, follows the device's own setting and changes with it
// while the page is open; Light and Dark stay put.

import { N } from './i18n.js';

const KEY = 'vault-theme';
const QUERY = '(prefers-color-scheme: light)';
const BAR = { dark: '#111316', light: '#f3efe7' };

// Show the label and blurb with t().
export const THEME_CHOICES = [
  { id: 'system', label: N('System'), blurb: N("Follows your device's light or dark setting") },
  { id: 'light', label: N('Light'), blurb: N('Light backgrounds, dark text') },
  { id: 'dark', label: N('Dark'), blurb: N('Dark backgrounds, light text') },
];

function systemPrefersLight() {
  try {
    return (
      typeof window !== 'undefined' && typeof window.matchMedia === 'function' && window.matchMedia(QUERY).matches
    );
  } catch {
    return false;
  }
}

// What this device chose: 'system' (also when nothing is saved), 'light' or 'dark'.
export function savedChoice() {
  try {
    const saved = localStorage.getItem(KEY);
    if (saved === 'light' || saved === 'dark' || saved === 'system') return saved;
  } catch {
    // storage turned off: follow the device
  }
  return 'system';
}

// The theme a choice shows: System becomes the device's light or dark.
export function resolveTheme(choice, prefersLight = systemPrefersLight()) {
  if (choice === 'light' || choice === 'dark') return choice;
  return prefersLight ? 'light' : 'dark';
}

export function savedTheme() {
  return resolveTheme(savedChoice());
}

export function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  // The browser's bar matches the page, whichever way the device is set.
  for (const meta of document.querySelectorAll('meta[name="theme-color"]')) {
    meta.setAttribute('content', BAR[theme] || BAR.dark);
  }
}

// Keep a choice on this device and show it. Returns the theme it shows.
export function storeChoice(choice) {
  try {
    localStorage.setItem(KEY, choice);
  } catch {
    // still switch for this visit
  }
  const theme = resolveTheme(choice);
  applyTheme(theme);
  return theme;
}

// Calls onChange() when the device switches between light and dark.
// Returns a function that stops listening.
export function watchSystemTheme(onChange) {
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return () => {};
  const mq = window.matchMedia(QUERY);
  const handler = () => onChange();
  if (mq.addEventListener) mq.addEventListener('change', handler);
  else if (mq.addListener) mq.addListener(handler);
  return () => {
    if (mq.removeEventListener) mq.removeEventListener('change', handler);
    else if (mq.removeListener) mq.removeListener(handler);
  };
}
