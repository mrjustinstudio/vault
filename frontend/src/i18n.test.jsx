import { readFileSync, readdirSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import App from './App.jsx';
import { LANGUAGES, N, currentLanguage, fileFor, setLanguage, t, tp } from './i18n.js';
import { eventText } from './events.js';
import { keysIn } from '../scripts/i18n-keys.mjs';

describe('t and tp in English', () => {
  it('give the English back, filled in', () => {
    expect(t('Save')).toBe('Save');
    expect(t('Remove {name}?', { name: 'kid' })).toBe('Remove kid?');
    expect(t('Keep {missing}')).toBe('Keep {missing}');
    expect(N('Owned')).toBe('Owned');
  });

  it('count with English rules', () => {
    expect(tp(1, '{n} game', '{n} games')).toBe('1 game');
    expect(tp(0, '{n} game', '{n} games')).toBe('0 games');
    expect(tp(41225, '{n} game', '{n} games')).toBe('41,225 games');
  });

  it('can put an element in a sentence', () => {
    const out = t('Read the {page}.', { page: <a href="/privacy">privacy page</a> });
    expect(out.props.children).toHaveLength(3);
  });

  it('finds the file for a language and its country', () => {
    expect(fileFor('es-MX')).toBe('es');
    expect(fileFor('pt-PT')).toBe('pt-BR');
    expect(fileFor('de-AT')).toBe('de');
    expect(fileFor('en-US')).toBeNull();
    expect(fileFor('xx')).toBeNull();
    expect(fileFor(null)).toBeNull();
  });
});

describe('another language', () => {
  afterEach(() => setLanguage('en'));

  it('shows its words, with English for names and values', async () => {
    await setLanguage('de-DE');
    expect(currentLanguage()).toBe('de');
    expect(document.documentElement.lang).toBe('de');
    expect(t('Events')).toBe('Ereignisse');
    expect(eventText({ action: 'user.add', who: 'Boss', target: 'kid' })).toBe('Boss hat den Benutzer kid hinzugefügt.');
    await setLanguage('pt-BR');
    expect(eventText({ action: 'user.remove', who: null, target: null })).toBe('Um usuário removido removeu um usuário.');
  });

  it('remembers the last language on this device', async () => {
    await setLanguage('fr');
    expect(localStorage.getItem('thevault-language')).toBe('fr');
  });
});

// Every word the code asks for is in every language file (APP-BASELINE.md,
// item 6: the check fails on missing words), nothing stale, and each
// translation keeps the English's {values}.
describe('translation files', () => {
  const dir = join(__dirname, 'locales');
  const files = readdirSync(dir).filter((f) => f.endsWith('.json'));

  function sources(folder) {
    return readdirSync(folder).flatMap((name) => {
      const path = join(folder, name);
      if (statSync(path).isDirectory()) return name === 'locales' ? [] : sources(path);
      return /\.(jsx?|mjs)$/.test(name) && !/\.test\./.test(name) && name !== 'i18n.js' ? [readFileSync(path, 'utf8')] : [];
    });
  }
  const used = new Set(sources(__dirname).flatMap(keysIn));

  it('has a file for every language in the picker', () => {
    expect(used.size).toBeGreaterThan(0);
    expect(files.map((f) => f.slice(0, -5)).sort()).toEqual(LANGUAGES.filter((l) => l.code !== 'en').map((l) => l.code).sort());
  });

  it.each(files)('%s has every word and only words the code uses', (file) => {
    const words = JSON.parse(readFileSync(join(dir, file), 'utf8'));
    const missing = [...used].filter((k) => !words[k] || (typeof words[k] === 'object' && !words[k].other));
    expect(missing, `${file} is missing words (node scripts/i18n-check.mjs --write ${file.slice(0, -5)})`).toEqual([]);
    for (const [key, value] of Object.entries(words)) {
      expect(used.has(key), `${file}: "${key}" isn't in the code any more`).toBe(true);
      const plural = key.includes('|');
      const english = plural ? key.split('|')[1] : key;
      const values = new Set([...english.matchAll(/\{(\w+)\}/g)].map((m) => m[1]));
      for (const text of plural ? Object.values(value) : [value]) {
        expect(typeof text, `${file}: "${key}"`).toBe('string');
        const theirs = new Set([...text.matchAll(/\{(\w+)\}/g)].map((m) => m[1]));
        expect(theirs, `${file}: "${key}" should keep the English's {values}`).toEqual(values);
      }
    }
  });

  // A sentence both sides use (GamePage compares the server's "No such
  // console.") must read the same in the website's and the server's files.
  it.each(files)('%s says shared sentences the way the server does', (file) => {
    const server = join(__dirname, '..', '..', 'backend', 'thevault', 'locales', file);
    const ours = JSON.parse(readFileSync(join(dir, file), 'utf8'));
    const theirs = JSON.parse(readFileSync(server, 'utf8'));
    const shared = Object.keys(ours).filter((k) => k in theirs);
    expect(shared).toContain('No such console.');
    for (const key of shared) expect(ours[key], `${file}: "${key}"`).toEqual(theirs[key]);
  });
});

function reply(status, body) {
  return Promise.resolve({ ok: status >= 200 && status < 300, status, json: () => Promise.resolve(body) });
}

function mockFetch(routes) {
  const fn = vi.fn((url, init = {}) => {
    const key = `${init.method || 'GET'} ${url}`;
    const handler = routes[key];
    if (!handler) return reply(404, { detail: `no mock for ${key}` });
    return typeof handler === 'function' ? handler(init) : reply(200, handler);
  });
  vi.stubGlobal('fetch', fn);
  return fn;
}

const boss = { id: 1, username: 'Boss', display_name: null, role: 'admin', is_admin: true, is_active: true, must_change_password: false, language: null };
const renderAt = (path) =>
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );

describe('pages in your language', () => {
  beforeEach(() => {
    localStorage.clear();
    localStorage.setItem('vault-theme', 'dark');
  });
  afterEach(() => setLanguage('en'));

  it('saves the language on My account and shows the words in it', async () => {
    let me = boss;
    const fetchMock = mockFetch({
      'GET /api/auth/status': () => reply(200, { setup_needed: false, user: me }),
      'GET /api/me/server-games': { mine: true },
      'PUT /api/me/language': (init) => {
        me = { ...boss, language: JSON.parse(init.body).language };
        return reply(200, { language: me.language });
      },
    });
    renderAt('/account');
    const user = userEvent.setup();
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Language' }), 'es');
    expect(await screen.findByRole('heading', { name: 'Idioma' })).toBeInTheDocument();
    const put = fetchMock.mock.calls.find(([u, i]) => u === '/api/me/language' && i.method === 'PUT');
    expect(JSON.parse(put[1].body)).toEqual({ language: 'es' });
    expect(screen.getByText(/se tradujeron a máquina/)).toBeInTheDocument();
  });

  it('opens in the language saved on the account', async () => {
    mockFetch({
      'GET /api/auth/status': { setup_needed: false, user: { ...boss, language: 'fr' } },
      'GET /api/system/events': { events: [], more: false, kept_days: 90 },
    });
    renderAt('/system/events');
    expect(await screen.findByText("Rien ne s'est encore passé.")).toBeInTheDocument();
  });
});

describe('System > Events', () => {
  beforeEach(() => {
    localStorage.clear();
    localStorage.setItem('vault-theme', 'dark');
  });

  it('says what happened, a page at a time, and keeps one kind', async () => {
    const fetchMock = mockFetch({
      'GET /api/auth/status': { setup_needed: false, user: boss },
      'GET /api/system/events': {
        events: [
          { id: 9, at: '2026-12-29T20:00:00+00:00', who: 'Boss', action: 'user.turn_off', target: null },
          { id: 8, at: '2026-12-29T19:00:00+00:00', who: null, action: 'account.delete', target: null },
          { id: 7, at: '2026-12-29T18:00:00+00:00', who: 'Boss', action: 'data.refresh', target: 'library' },
        ],
        more: true,
        kept_days: 90,
      },
      'GET /api/system/events?before=7': {
        events: [{ id: 1, at: '2026-12-28T18:00:00+00:00', who: 'Boss', action: 'setup.admin', target: null }],
        more: false,
        kept_days: 90,
      },
      'GET /api/system/events?area=user': {
        events: [{ id: 9, at: '2026-12-29T20:00:00+00:00', who: 'Boss', action: 'user.turn_off', target: null }],
        more: false,
        kept_days: 90,
      },
    });
    renderAt('/system/events');
    expect(await screen.findByText('Boss turned off a removed user.')).toBeInTheDocument();
    expect(screen.getByText('Someone deleted their own profile.')).toBeInTheDocument();
    expect(screen.getByText("Boss started reading Arcadarr's library.")).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Events' })).toHaveAttribute('aria-current', 'page');
    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: 'Show older' }));
    expect(await screen.findByText('Boss set up The Vault and became its first admin.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Show older' })).not.toBeInTheDocument();
    await user.selectOptions(screen.getByRole('combobox', { name: 'Show' }), 'user');
    expect(await screen.findByText('Boss turned off a removed user.')).toBeInTheDocument();
    expect(screen.queryByText('Someone deleted their own profile.')).not.toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([u]) => u === '/api/system/events?area=user')).toBe(true);
  });
});
