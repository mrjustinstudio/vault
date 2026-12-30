// The website's words in other languages (APP-BASELINE.md, item 6). Our
// own code, the same as Requestarr's, with no package.
//
// English is written in the code and is its own key:
//   t('Save')                                  → the word, translated
//   t('Remove {name}?', { name: u.username })  → with a value filled in
//   t('Read the {page}.', { page: <Link …/> }) → a value can be an element
//   tp(count, '{n} game', '{n} games')         → by number, with {n}
//   N('Owned')                                 → marks words kept in a list
//                                                 outside a component; call
//                                                 t() where they're shown
//   labels({ own: N('Owned') })                → an object whose words come
//                                                 out translated when read
// Each other language is a file in locales/ (es.json, pt-BR.json): one
// object from English to its words, and for tp() an object by plural form
// ({ one, other, few, … }) under the key 'one|other'. A file is loaded only
// when its language is picked; a word it lacks stays English, and the
// translation files' test fails until every word is there.
// scripts/i18n-check.mjs lists what each file is missing.
// Names of games, consoles, companies and people are never translated.
import { Fragment, cloneElement, createElement, isValidElement, useSyncExternalStore } from 'react';

const FILES = import.meta.glob('./locales/*.json', { import: 'default' });
const SAVED = 'thevault-language';

let words = {};
let language = 'en';
let plural = new Intl.PluralRules('en');
const listeners = new Set();

// The languages the pages come in, in their own words, for the picker.
export const LANGUAGES = [
  { code: 'en', name: 'English' },
  { code: 'es', name: 'Español' },
  { code: 'fr', name: 'Français' },
  { code: 'de', name: 'Deutsch' },
  { code: 'pt-BR', name: 'Português (Brasil)' },
];

// The languages that have a file (besides English).
export const TRANSLATED = Object.keys(FILES).map((path) => path.slice('./locales/'.length, -'.json'.length));

// The file for a language code (es-MX, pt-BR): its own, else its language's
// (es), else Brazilian Portuguese for any Portuguese.
export function fileFor(code) {
  if (!code) return null;
  const base = code.split('-')[0];
  return [code, base, base === 'pt' ? 'pt-BR' : null].find((c) => c && TRANSLATED.includes(c)) || null;
}

export function currentLanguage() {
  return language;
}

export async function setLanguage(code, { remember = true } = {}) {
  const file = fileFor(code);
  let next = {};
  if (file) {
    try {
      next = (await FILES[`./locales/${file}.json`]()) || {};
    } catch {
      next = {};
    }
  }
  words = next;
  language = file && Object.keys(next).length ? file : 'en';
  plural = new Intl.PluralRules(language);
  if (typeof document !== 'undefined') document.documentElement.lang = language;
  try {
    if (remember && code) localStorage.setItem(SAVED, code);
  } catch {
    // private browsing: the next visit starts from the browser's language
  }
  listeners.forEach((f) => f());
  return language;
}

// Before anyone is signed in: the last language used here, else the
// browser's.
export function startingLanguage() {
  try {
    const saved = localStorage.getItem(SAVED);
    if (saved) return saved;
  } catch {
    // ignore
  }
  return (typeof navigator !== 'undefined' && navigator.language) || 'en';
}

// The browser's own language, for "Follow my browser".
export function browserLanguage() {
  return (typeof navigator !== 'undefined' && navigator.language) || 'en';
}

function fill(text, vars) {
  if (!vars) return text;
  const parts = text.split(/\{(\w+)\}/);
  if (parts.length === 1) return text;
  let rich = false;
  const out = parts.map((part, i) => {
    if (i % 2 === 0) return part;
    const value = vars[part];
    if (value === undefined || value === null) return `{${part}}`;
    if (isValidElement(value)) {
      rich = true;
      return cloneElement(value, { key: i });
    }
    return String(value);
  });
  return rich ? createElement(Fragment, null, ...out) : out.join('');
}

export function t(text, vars) {
  const theirs = words[text];
  return fill(typeof theirs === 'string' && theirs ? theirs : text, vars);
}

export function tp(count, one, other, vars) {
  const theirs = words[`${one}|${other}`];
  let text = count === 1 ? one : other;
  if (theirs && typeof theirs === 'object') {
    text = theirs[plural.select(count)] || theirs.other || text;
  }
  return fill(text, { n: count.toLocaleString(language === 'en' ? 'en-US' : language), ...vars });
}

export function N(text) {
  return text;
}

// For objects of words kept outside components: each word is translated
// when it's read, so the places that read them stay as they are.
export function labels(table) {
  return new Proxy(table, {
    get(target, key, receiver) {
      const value = Reflect.get(target, key, receiver);
      return typeof value === 'string' ? t(value) : value;
    },
  });
}

function subscribe(f) {
  listeners.add(f);
  return () => listeners.delete(f);
}

// The language in use; a component that calls it draws again when it
// changes.
export function useLanguage() {
  return useSyncExternalStore(subscribe, currentLanguage, currentLanguage);
}
