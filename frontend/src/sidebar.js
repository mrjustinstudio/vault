// Whether the wide-screen sidebar is shrunk to its icons, remembered on
// this device.
const KEY = 'vault-sidebar';

export function savedSidebar() {
  try {
    return localStorage.getItem(KEY) === 'narrow';
  } catch {
    return false;
  }
}

export function storeSidebar(narrow) {
  try {
    localStorage.setItem(KEY, narrow ? 'narrow' : 'wide');
  } catch {
    // Private browsing can refuse storage; the choice then lasts this visit.
  }
}
