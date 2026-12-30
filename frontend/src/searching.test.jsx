import { readFileSync, readdirSync } from 'node:fs';
import { resolve } from 'node:path';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import App from './App.jsx';

// Pages load when first opened (React.lazy in App.jsx). The clock here is a
// fake one, so every page is loaded up front, and opening one is then at once.
import.meta.glob('./pages/*.jsx', { eager: true });

// What a search shows while it works. The clock is a fake one, and each
// answer arrives when the test gives it.

const SLOW = 'Still looking. Some searches take a little longer.';
const boss = { id: 1, username: 'boss', display_name: null, role: 'admin', is_admin: true, is_active: true, must_change_password: false };

let waitingFor;

// Answers in `ready` come at once; anything else waits for answer().
function server(ready) {
  waitingFor = {};
  const body = (status, data) => ({ ok: status < 300, status, json: () => Promise.resolve(data) });
  const routes = { '/api/auth/status': { setup_needed: false, user: boss }, ...ready };
  vi.stubGlobal('fetch', vi.fn((url) => {
    if (routes[url]) return Promise.resolve(body(200, routes[url]));
    return new Promise((done) => {
      waitingFor[url] = (data, status = 200) => done(body(status, data));
    });
  }));
}

const pass = (ms) => act(() => vi.advanceTimersByTimeAsync(ms));
const answer = async (url, data, status) => {
  expect(Object.keys(waitingFor)).toContain(url);
  waitingFor[url](data, status);
  await pass(400); // however quick, a search shows for a moment
};
const open = async (path) => {
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
  await pass(0);
};
const type = (box, value) => fireEvent.change(box, { target: { value } });
// The placeholders, once they show: until then they only hold their space.
const placeholders = () => {
  const el = screen.queryByTestId('placeholders');
  return el && !el.classList.contains('invisible') ? el : null;
};
// Enter, or the phone keyboard's Search key.
const press = (box) => fireEvent.submit(box.closest('form'));
// The words beside the box, which screen readers hear.
const says = (box) => within(box.closest('form')).getByRole('status').textContent;

beforeEach(() => {
  localStorage.clear();
  vi.useFakeTimers();
});
afterEach(() => {
  vi.useRealTimers();
});

describe('The search page at work', () => {
  const found = (q, title) => ({
    q, consoles: [], companies: [], series: [], games_total: title ? 1 : 0,
    games: title ? [{ slug: 'x', title, console: { slug: 'nes', name: 'NES', short_name: 'NES' }, regions: ['na'] }] : [],
  });

  it('says so at the first key, then holds the place of the results, then says it is slow', async () => {
    server();
    await open('/search');
    const box = screen.getByRole('searchbox', { name: 'Search The Vault' });
    expect(says(box)).toBe('');

    type(box, 'mario');
    expect(says(box)).toBe('Searching…');
    expect(screen.getByText('Searching for “mario”…')).toBeInTheDocument();
    expect(screen.queryByText('Type at least two letters.')).not.toBeInTheDocument();
    await pass(150);
    expect(placeholders()).toHaveAttribute('aria-hidden', 'true');

    await pass(7800);
    expect(screen.queryByText(SLOW)).not.toBeInTheDocument();
    await pass(50);
    expect(screen.getByText(SLOW)).toHaveAttribute('role', 'status');
    expect(says(box)).toBe('Searching…');

    await answer('/api/search?q=mario', found('mario', 'Super Mario Bros.'));
    expect(screen.getByRole('link', { name: /Super Mario Bros\./ })).toBeInTheDocument();
    expect(placeholders()).not.toBeInTheDocument();
    expect(screen.queryByText(SLOW)).not.toBeInTheDocument();
    expect(screen.queryByText(/^Searching/)).not.toBeInTheDocument();
    expect(says(box)).toBe('');
  });

  it('shows even a quick search long enough to see', async () => {
    server({ '/api/search?q=mario': found('mario', 'Super Mario Bros.') });
    await open('/search?q=mario');
    const box = screen.getByRole('searchbox');
    await pass(149);
    expect(placeholders()).not.toBeInTheDocument();
    await pass(250);
    expect(says(box)).toBe('Searching…');
    expect(placeholders()).toBeInTheDocument();
    await pass(1);
    expect(says(box)).toBe('');
    expect(screen.getByRole('link', { name: /Super Mario Bros\./ })).toBeInTheDocument();

    press(box);
    await pass(399);
    expect(says(box)).toBe('Searching…');
    expect(screen.queryByText('Super Mario Bros.')).not.toBeInTheDocument();
    await pass(1);
    expect(screen.getByText('Super Mario Bros.')).toBeInTheDocument();
  });

  it("never shows an older search's answer for a newer one", async () => {
    server();
    await open('/search');
    const box = screen.getByRole('searchbox');
    type(box, 'mario');
    await pass(300);
    type(box, 'zelda');
    // Mario's answer comes while Zelda is still only typed.
    await answer('/api/search?q=mario', found('mario', 'Super Mario Bros.'));
    expect(placeholders()).toBeInTheDocument();
    expect(screen.queryByText('Super Mario Bros.')).not.toBeInTheDocument();

    await pass(300);
    await answer('/api/search?q=zelda', found('zelda', 'The Legend of Zelda'));
    expect(screen.getByText('The Legend of Zelda')).toBeInTheDocument();

    // And when the newer answer is the first to arrive.
    type(box, 'metroid');
    await pass(300);
    type(box, 'kirby');
    await pass(300);
    await answer('/api/search?q=kirby', found('kirby', "Kirby's Adventure"));
    await answer('/api/search?q=metroid', found('metroid', 'Metroid'));
    expect(screen.getByText("Kirby's Adventure")).toBeInTheDocument();
    expect(screen.queryByText('Metroid')).not.toBeInTheDocument();
  });

  it('clears the last results at once', async () => {
    server({ '/api/search?q=mario': found('mario', 'Super Mario Bros.') });
    await open('/search?q=mario');
    await pass(400);
    expect(screen.getByText('Super Mario Bros.')).toBeInTheDocument();
    type(screen.getByRole('searchbox'), 'zelda');
    expect(screen.queryByText('Super Mario Bros.')).not.toBeInTheDocument();
    expect(screen.getByText('Searching for “zelda”…')).toBeInTheDocument();
  });

  it('clears "Nothing found" at once for new words, before their answer comes', async () => {
    server({ '/api/search?q=zzzz': found('zzzz') });
    await open('/search?q=zzzz');
    await pass(400);
    expect(screen.getByText('Nothing found for “zzzz”.')).toBeInTheDocument();

    type(screen.getByRole('searchbox'), 'yyyy');
    expect(screen.queryByText(/Nothing found/)).not.toBeInTheDocument();
    expect(screen.getByText('Searching for “yyyy”…')).toBeInTheDocument();
    await pass(2000);
    expect(screen.queryByText(/Nothing found/)).not.toBeInTheDocument();
    expect(placeholders()).toBeInTheDocument();
    await answer('/api/search?q=yyyy', found('yyyy'));
    expect(screen.getByText('Nothing found for “yyyy”.')).toBeInTheDocument();
  });

  it('searches again, and shows it, each time Search is pressed', async () => {
    server();
    await open('/search?q=zzzz');
    await answer('/api/search?q=zzzz', found('zzzz'));
    const box = screen.getByRole('searchbox');

    press(box);
    expect(screen.queryByText(/Nothing found/)).not.toBeInTheDocument();
    expect(says(box)).toBe('Searching…');
    expect(screen.getByText('Searching for “zzzz”…')).toBeInTheDocument();
    await answer('/api/search?q=zzzz', { detail: 'The search broke.' }, 500);
    expect(screen.getByRole('alert')).toHaveTextContent('The search broke.');

    press(box);
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    await answer('/api/search?q=zzzz', found('zzzz', 'Zzzz at last'));
    expect(screen.getByText('Zzzz at last')).toBeInTheDocument();
  });

  it("doesn't wait for the pause in typing when Search is pressed", async () => {
    server();
    await open('/search');
    const box = screen.getByRole('searchbox');
    type(box, 'kirby');
    press(box);
    await pass(0);
    await answer('/api/search?q=kirby', found('kirby', "Kirby's Adventure"));
    expect(screen.getByText("Kirby's Adventure")).toBeInTheDocument();
    await pass(1000);
    expect(fetch.mock.calls.filter(([u]) => u.startsWith('/api/search'))).toHaveLength(1);
  });

  it("shows a new search's answer, not the last one's, when the same words come back", async () => {
    server();
    await open('/search?q=zzzz');
    await answer('/api/search?q=zzzz', found('zzzz'));
    const box = screen.getByRole('searchbox');
    type(box, 'zzzzz');
    await pass(300);
    type(box, 'zzzz');
    expect(says(box)).toBe('Searching…');
    await pass(300);
    expect(screen.queryByText(/Nothing found/)).not.toBeInTheDocument();
    await answer('/api/search?q=zzzz', found('zzzz'));
    expect(screen.getByText('Nothing found for “zzzz”.')).toBeInTheDocument();
  });

  it('ends with "Nothing found" or what went wrong', async () => {
    server();
    await open('/search?q=zzzz');
    await pass(500);
    await answer('/api/search?q=zzzz', found('zzzz'));
    expect(screen.getByText('Nothing found for “zzzz”.')).toBeInTheDocument();
    expect(placeholders()).not.toBeInTheDocument();

    const box = screen.getByRole('searchbox');
    type(box, 'mario');
    await pass(300);
    await answer('/api/search?q=mario', { detail: 'The search broke.' }, 500);
    expect(screen.getByRole('alert')).toHaveTextContent('The search broke.');
    expect(placeholders()).not.toBeInTheDocument();
    expect(says(box)).toBe('');

    type(box, 'zelda');
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    expect(says(box)).toBe('Searching…');
  });

  it('shows it right after Search is pressed on the front page', async () => {
    server();
    await open('/');
    type(screen.getByRole('searchbox'), 'zelda');
    fireEvent.click(screen.getByRole('button', { name: 'Search' }));
    await pass(0);
    expect(says(screen.getByRole('searchbox'))).toBe('Searching…');
    await pass(150);
    expect(placeholders()).toBeInTheDocument();
  });
});

describe("A console's game list at work", () => {
  const nes = {
    slug: 'nes', name: 'NES', short_name: 'NES', kind: 'home', generation: 3, media: null, maker: { name: 'Nintendo', slug: 'nintendo' }, released: null,
    releases: [], discontinued: null, end_status: null, units_sold: null, intro: null, wikipedia_url: null, picture: null, same_maker: [],
    games: { all: 2, na: 2, eu: 0, jp: 0, unlicensed: 0 },
  };
  const list = (...titles) => ({
    total: titles.length, offset: 0, limit: 100, letters: {}, mine: null,
    games: titles.map((title) => ({ slug: title, title, regions: ['na'], unlicensed: false })),
  });
  const url = '/api/consoles/nes/games?region=all';

  it('says so in the box and puts placeholders where the list was', async () => {
    server({ '/api/consoles/nes': nes, [url]: list('Mega Man', 'Metroid') });
    await open('/consoles/nes');
    const box = screen.getByRole('searchbox', { name: "Search this console's games" });
    expect(screen.getByText('Mega Man')).toBeInTheDocument();
    expect(says(box)).toBe('');

    type(box, 'met');
    expect(says(box)).toBe('Searching…');
    expect(screen.getByText('Searching for “met”…')).toBeInTheDocument();
    expect(screen.queryByText('Mega Man')).not.toBeInTheDocument();
    await pass(150);
    expect(placeholders()).toBeInTheDocument();
    await pass(7850);
    expect(screen.getByText(SLOW)).toBeInTheDocument();

    await answer(`${url}&q=met`, list('Metroid'));
    expect(screen.getByText('Metroid')).toBeInTheDocument();
    expect(screen.getByText('1 game')).toBeInTheDocument();
    expect(placeholders()).not.toBeInTheDocument();
    expect(says(box)).toBe('');
  });

  it('clears "Nothing found" at once for new words, and when Search is pressed again', async () => {
    server({ '/api/consoles/nes': nes, [url]: list('Mega Man'), [`${url}&q=zzzz`]: list() });
    await open('/consoles/nes');
    const box = screen.getByRole('searchbox', { name: "Search this console's games" });
    type(box, 'zzzz');
    await pass(400);
    expect(screen.getByText('Nothing found for “zzzz”.')).toBeInTheDocument();
    press(box);
    expect(screen.queryByText(/Nothing found/)).not.toBeInTheDocument();
    await pass(399);
    expect(says(box)).toBe('Searching…');
    await pass(1);
    expect(screen.getByText('Nothing found for “zzzz”.')).toBeInTheDocument();
    type(box, 'yyyy');
    expect(screen.queryByText(/Nothing found/)).not.toBeInTheDocument();
    expect(screen.getByText('Searching for “yyyy”…')).toBeInTheDocument();
  });

  it('keeps the list in place while only a region is loading', async () => {
    server({ '/api/consoles/nes': nes, [url]: list('Mega Man', 'Metroid') });
    await open('/consoles/nes');
    fireEvent.click(screen.getByRole('button', { name: 'North America 2' }));
    expect(screen.getByText('Loading…')).toBeInTheDocument();
    expect(screen.getByText('Mega Man')).toBeInTheDocument();
    expect(says(screen.getByRole('searchbox', { name: "Search this console's games" }))).toBe('');
    await pass(150);
    expect(screen.queryByText('Mega Man')).not.toBeInTheDocument();
    expect(placeholders()).toBeInTheDocument();
  });

  it("doesn't add an older list's next page to a newer search", async () => {
    server({ '/api/consoles/nes': nes, [url]: { ...list('Mega Man'), total: 2 }, [`${url}&q=met`]: list('Metroid') });
    await open('/consoles/nes');
    fireEvent.click(screen.getByRole('button', { name: 'Show more (1 left)' }));
    type(screen.getByRole('searchbox', { name: "Search this console's games" }), 'met');
    await pass(400);
    expect(screen.getByText('Metroid')).toBeInTheDocument();
    await answer(`${url}&offset=1`, list('Tetris'));
    expect(screen.queryByText('Tetris')).not.toBeInTheDocument();
  });

  it("shows what went wrong instead of the last search's list", async () => {
    server({ '/api/consoles/nes': nes, [url]: list('Mega Man') });
    await open('/consoles/nes');
    type(screen.getByRole('searchbox', { name: "Search this console's games" }), 'met');
    await pass(300);
    await answer(`${url}&q=met`, { detail: 'The list broke.' }, 500);
    expect(screen.getByRole('alert')).toHaveTextContent('The list broke.');
    expect(screen.queryByText('Mega Man')).not.toBeInTheDocument();
    expect(placeholders()).not.toBeInTheDocument();
  });
});

describe('The logs at work', () => {
  const entry = (message) => ({ id: message, time: '2026-12-16T09:00:00', level: 'INFO', logger: 'thevault', message, exception: null });

  it('says so, and shows only the newest answer', async () => {
    server({ '/api/system/logs': { entries: [entry('Started')] } });
    await open('/logs');
    expect(screen.getByText(/Started/)).toBeInTheDocument();
    const box = screen.getByRole('searchbox', { name: 'Look for' });

    type(box, 'ig');
    expect(says(box)).toBe('Searching…');
    expect(screen.queryByText(/Started/)).not.toBeInTheDocument();
    await pass(150);
    expect(placeholders()).toBeInTheDocument();
    type(box, 'igdb');
    await answer('/api/system/logs?q=igdb', { entries: [] });
    expect(screen.getByText('Nothing found for “igdb”.')).toBeInTheDocument();
    await answer('/api/system/logs?q=ig', { entries: [entry('An older answer')] });
    expect(screen.queryByText(/An older answer/)).not.toBeInTheDocument();
    expect(placeholders()).not.toBeInTheDocument();
    expect(says(box)).toBe('');

    press(box);
    expect(screen.queryByText(/Nothing found/)).not.toBeInTheDocument();
    expect(screen.getByText('Searching for “igdb”…')).toBeInTheDocument();
  });
});

it('nothing spins or pulses with reduced motion on', () => {
  const src = resolve(process.cwd(), 'src');
  const files = readdirSync(src, { recursive: true }).filter((f) => f.endsWith('.jsx') && !f.endsWith('.test.jsx'));
  const moving = files.flatMap((f) => readFileSync(resolve(src, f), 'utf8').match(/[\w:-]*animate-\w+/g) || []);
  expect(moving.length).toBeGreaterThan(0);
  for (const name of moving) expect(name).toMatch(/^motion-safe:/);
});
