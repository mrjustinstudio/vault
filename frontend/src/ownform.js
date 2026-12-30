// How someone has a game they own: the cartridge or disc ("shelf") or a file.
// The I own this button asks once, then uses the last answer on this device,
// so marking twenty cartridges isn't twenty questions.

import { N, labels } from './i18n.js';

const KEY = 'vault-own-form';
// "none" remembers "Don't say": the button stops asking, and marks say nothing.
const ANSWERS = ['shelf', 'file', 'none'];

export const FORM_LABEL = labels({ shelf: N('On the shelf'), file: N('A file') });

// The last answer, or null when it hasn't been asked on this device.
export function savedForm() {
  try {
    const v = localStorage.getItem(KEY);
    return ANSWERS.includes(v) ? v : null;
  } catch {
    return null;
  }
}

export function storeForm(answer) {
  try {
    if (ANSWERS.includes(answer)) localStorage.setItem(KEY, answer);
  } catch {
    // Private browsing can refuse storage; the button then asks each visit.
  }
}

// What to send for an answer: "none" says nothing.
export function formOf(answer) {
  return answer === 'shelf' || answer === 'file' ? answer : null;
}
