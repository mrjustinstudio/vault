import { describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import App from './App.jsx';
import { leftOverCsv } from './importcsv.js';

// Bring my games from a CSV file, and Export my list.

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

const renderAt = (path) =>
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );

const kid = { id: 2, username: 'kid', display_name: null, role: 'user', is_admin: false, is_active: true, must_change_password: false };
const signedIn = { 'GET /api/auth/status': { setup_needed: false, user: kid } };

const game = (id, title, extra = {}) => ({
  id,
  console: 'gb',
  console_name: 'Game Boy',
  slug: `g${id}`,
  title,
  variant: null,
  regions: 'USA',
  mine: { mark: null, play: null },
  ...extra,
});
const row = (line, extra) => ({
  line,
  platform: 'Game Boy',
  name: 'Tetris',
  variant: null,
  mark: 'own',
  form: null,
  play: null,
  started_on: null,
  finished_on: null,
  state: 'matched',
  reason: null,
  games: [],
  ...extra,
});
const preview = {
  counts: { matched: 2, choose: 1, not_found: 1, skipped: 0 },
  rows: [
    row(2, { name: 'Tetris', play: 'finished', started_on: '2020-01-02', finished_on: '2020-02-03', games: [1] }),
    row(3, { name: 'Kirby', games: [2], reason: 'no_status', said: 'Played' }),
    row(4, { name: 'Pinball', state: 'choose', games: [3, 4], reason: 'no_status', said: 'On Hold' }),
    row(5, { name: 'Halo', platform: 'PC (Windows)', state: 'not_found', reason: 'platform' }),
  ],
  games: {
    1: game(1, 'Tetris', { mine: { mark: 'want', play: null } }),
    2: game(2, 'Kirby'),
    3: game(3, 'Pinball', { variant: 'Rev 1' }),
    4: game(4, 'Pinball', { variant: 'Rev 2' }),
  },
};

describe('Bring my games', () => {
  it('My account links the CSV export and the import', async () => {
    mockFetch(signedIn);
    renderAt('/account');
    expect(await screen.findByRole('link', { name: 'Export my list (CSV)' })).toHaveAttribute('href', '/api/me/export.csv');
    expect(screen.getByRole('link', { name: 'Bring my games from a file' })).toHaveAttribute('href', '/import');
  });

  it('reads a file, lets me choose, and adds only what I confirm', async () => {
    const fetchMock = mockFetch({
      ...signedIn,
      'POST /api/me/import/preview': preview,
      'POST /api/me/import/save': { saved: 2, same: 1, kept: 0, backup: 'vault-x-before-import.zip' },
    });
    renderAt('/import');
    const user = userEvent.setup();
    expect(await screen.findByRole('link', { name: 'Download the example file' })).toHaveAttribute('href', '/api/me/import/example.csv');
    // Reading a RomM is for admins: the server visits the address given.
    expect(screen.queryByRole('heading', { name: 'From RomM' })).not.toBeInTheDocument();
    await user.upload(screen.getByLabelText('Choose a file…'), new File(['platform,name'], 'mine.csv', { type: 'text/csv' }));

    const ready = await screen.findByRole('region', { name: 'Ready to add: 2 games' });
    expect(within(ready).getByText('Yours now: Wanted')).toBeInTheDocument();
    expect(within(ready).getByText('Owned · Finished')).toBeInTheDocument();
    // Playnite's "Played" brings the game with no play status, and says so.
    expect(within(ready).getByText('No play status for “Played”')).toBeInTheDocument();
    expect(screen.getByRole('region', { name: 'Choose one: 1 row' })).toHaveTextContent('No play status for “On Hold”');
    expect(screen.getByRole('region', { name: "Won't come across: 2 rows" })).toHaveTextContent("No console here goes by that platform's name.");
    // Nothing is sent until the button.
    expect(fetchMock.mock.calls.some(([u]) => u === '/api/me/import/save')).toBe(false);
    expect(screen.getByRole('button', { name: 'Add 2 games to my list' })).toBeEnabled();

    await user.selectOptions(screen.getByRole('combobox', { name: /Pinball/ }), 'Pinball (Rev 2) · USA');
    expect(screen.getByRole('region', { name: "Won't come across: 1 row" })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Add 3 games to my list' }));

    expect(await screen.findByText('2 games added or brought up to date.')).toBeInTheDocument();
    expect(screen.getByText('1 was already on your list as the file says.')).toBeInTheDocument();
    const call = fetchMock.mock.calls.find(([u]) => u === '/api/me/import/save');
    expect(JSON.parse(call[1].body).items).toEqual([
      { game_id: 1, mark: 'own', form: null, play: 'finished', started_on: '2020-01-02', finished_on: '2020-02-03' },
      { game_id: 2, mark: 'own', form: null, play: null, started_on: null, finished_on: null },
      { game_id: 4, mark: 'own', form: null, play: null, started_on: null, finished_on: null },
    ]);
    expect(screen.getByRole('link', { name: 'Open My games' })).toHaveAttribute('href', '/mine');
  });

  it("shows why a file can't be read", async () => {
    mockFetch({
      ...signedIn,
      'POST /api/me/import/preview': () => reply(400, { detail: 'That file is empty.' }),
    });
    renderAt('/import');
    const user = userEvent.setup();
    await user.upload(await screen.findByLabelText('Choose a file…'), new File([''], 'empty.csv', { type: 'text/csv' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('That file is empty.');
  });

  it('reads my RomM with a token it forgets, and sends LaunchBox files as they are', async () => {
    const fetchMock = mockFetch({
      'GET /api/auth/status': { setup_needed: false, user: { ...kid, role: 'admin', is_admin: true } },
      'POST /api/me/import/romm': preview,
      'POST /api/me/import/preview': preview,
    });
    renderAt('/import');
    const user = userEvent.setup();
    const read = await screen.findByRole('button', { name: 'Read my RomM' });
    expect(read).toBeDisabled();
    await user.type(screen.getByLabelText('RomM’s address'), 'http://192.168.1.20:8080');
    const token = screen.getByLabelText('Client token');
    expect(token).toHaveAttribute('type', 'password');
    await user.type(token, 'rmm_abc12345');
    await user.click(read);
    expect(await screen.findByRole('region', { name: 'Ready to add: 2 games' })).toBeInTheDocument();
    expect(JSON.parse(fetchMock.mock.calls.find(([u]) => u === '/api/me/import/romm')[1].body)).toEqual({ address: 'http://192.168.1.20:8080', token: 'rmm_abc12345' });
    expect(token).toHaveValue('');

    await user.upload(screen.getByLabelText('Choose a file…'), new File(['<LaunchBox/>'], 'Platforms.zip', { type: '' }));
    await waitFor(() => expect(fetchMock.mock.calls.some(([u]) => u === '/api/me/import/preview')).toBe(true));
    const sent = fetchMock.mock.calls.find(([u]) => u === '/api/me/import/preview');
    expect(sent[1].headers['Content-Type']).toBe('application/zip');
  });

  it('the saved list keeps the play status a game came without', () => {
    const text = leftOverCsv([row(3, { name: 'Kirby', reason: 'no_status', said: 'On Hold' })]);
    expect(text).toContain('3,Game Boy,Kirby,,own,,On Hold,,"None of The Vault\'s play statuses fits this one');
  });

  it('the saved list keeps whether a game is on the shelf or a file', () => {
    const text = leftOverCsv([row(4, { name: 'Kirby', form: 'shelf', reason: 'play' })]);
    expect(text).toContain('4,Game Boy,Kirby,,own,shelf,,');
  });

  it('the list of what didn’t come across is a CSV a spreadsheet won’t run', () => {
    const text = leftOverCsv([row(7, { name: '=SUM(A1)', platform: 'Game, Boy', state: 'not_found', reason: 'name' })]);
    expect(text).toBe(
      "\ufeffline,platform,name,variant,mark,form,play_status,rating,why\r\n7,\"Game, Boy\",'=SUM(A1),,own,,,,No game on that console has that name.\r\n",
    );
  });
});
