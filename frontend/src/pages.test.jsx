import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import App from './App.jsx';
import Connections from './pages/Connections.jsx';
import DataCard from './pages/DataCard.jsx';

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

const bodyOf = (fetchMock, method, url) => {
  const call = fetchMock.mock.calls.find(([u, i]) => u === url && i && i.method === method);
  return call ? JSON.parse(call[1].body) : undefined;
};

const renderAt = (path) =>
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );

const boss = { id: 1, username: 'Boss', display_name: null, role: 'admin', is_admin: true, is_active: true, must_change_password: false };
const status = (user) => ({ setup_needed: false, user });

beforeEach(() => {
  localStorage.clear();
  localStorage.setItem('vault-theme', 'dark');
});

describe('Profiles', () => {
  it('lists profiles and makes a new one', async () => {
    let profiles = [boss];
    const fetchMock = mockFetch({
      'GET /api/auth/status': status(boss),
      'GET /api/users': () => reply(200, profiles),
      'POST /api/users': (init) => {
        const body = JSON.parse(init.body);
        const made = { id: 2, username: body.username, display_name: null, role: body.role, is_admin: false, is_active: true, must_change_password: true };
        profiles = [...profiles, made];
        return reply(201, made);
      },
    });
    renderAt('/users');
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText('New user name'), 'kid');
    await user.type(screen.getByLabelText('First password'), 'first pass 123');
    await user.click(screen.getByRole('button', { name: 'Make profile' }));
    expect(await screen.findByText('kid')).toBeInTheDocument();
    expect(screen.getByText(/^User · has to choose a password/)).toBeInTheDocument();
    expect(bodyOf(fetchMock, 'POST', '/api/users')).toEqual({ username: 'kid', password: 'first pass 123', role: 'user' });
  });
});

describe('Settings', () => {
  const pages = {
    'GET /api/auth/status': status(boss),
    'GET /api/settings': { first_region: 'na' },
    'GET /api/system/status': { app: 'The Vault', version: '0.1.0' },
  };

  it('saves which region shows first', async () => {
    const fetchMock = mockFetch({ ...pages, 'PUT /api/settings': (init) => reply(200, JSON.parse(init.body)) });
    renderAt('/settings');
    const user = userEvent.setup();
    expect(await screen.findByLabelText('North America')).toBeChecked();
    await user.click(screen.getByLabelText('Japan'));
    await user.click(screen.getByRole('button', { name: 'Save' }));
    expect(await screen.findByText('Saved.')).toBeInTheDocument();
    expect(bodyOf(fetchMock, 'PUT', '/api/settings')).toEqual({ first_region: 'jp' });
    expect(screen.getByLabelText('Japan')).toBeChecked();
    expect(screen.getByText('The Vault 0.1.0')).toBeInTheDocument();
  });

  it('has a page for each section, with tabs along the top', async () => {
    mockFetch({
      ...pages,
      'GET /api/connections': empty,
      'GET /api/data/status': { reference: idle, totals: noTotals, refresh_days: 7 },
    });
    renderAt('/settings');
    const user = userEvent.setup();
    const tabs = await screen.findByRole('navigation', { name: 'Settings sections' });
    expect(within(tabs).getAllByRole('link').map((a) => a.textContent)).toEqual(['General', 'Connections', 'Game data']);
    // React Router 7 makes the jump to /settings/general a moment later, so wait for its page first.
    expect(await screen.findByRole('heading', { name: 'Region shown first' })).toBeInTheDocument();
    expect(within(tabs).getByRole('link', { name: 'General' })).toHaveAttribute('aria-current', 'page');

    await user.click(within(tabs).getByRole('link', { name: 'Connections' }));
    expect(within(tabs).getByRole('link', { name: 'Connections' })).toHaveAttribute('aria-current', 'page');
    expect(await screen.findByRole('region', { name: 'Arcadarr' })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Region shown first' })).not.toBeInTheDocument();

    await user.click(within(tabs).getByRole('link', { name: 'Game data' }));
    expect(await screen.findByRole('button', { name: 'Load now' })).toBeEnabled();
    expect(screen.queryByRole('region', { name: 'Arcadarr' })).not.toBeInTheDocument();
  });

  it('opens a section from its own address', async () => {
    mockFetch({ ...pages, 'GET /api/data/status': { reference: idle, totals: noTotals, refresh_days: 7 } });
    renderAt('/settings/data');
    expect(await screen.findByRole('button', { name: 'Load now' })).toBeEnabled();
    const tabs = screen.getByRole('navigation', { name: 'Settings sections' });
    expect(within(tabs).getByRole('link', { name: 'Game data' })).toHaveAttribute('aria-current', 'page');
  });
});

const none = { url: null, url_from: null, key_set: false, key_from: null, ready: false };
const empty = { arcadarr: none, requestarr: none, contact: { value: null, from: null } };

const idle = { running: false, last: null, last_ok: null };
const noTotals = { consoles: 0, companies: 0, series: 0, pictures: 0 };
const finished = {
  id: 1,
  started_at: '2026-12-10T20:00:00+00:00',
  finished_at: '2026-12-10T20:05:00+00:00',
  ok: true,
  stage: 'Done',
  counts: { consoles: 66 },
  problems: ['Not found on Wikidata: Toaster'],
  error: null,
};

describe('Data card', () => {
  it('loads the facts when asked and follows the run', async () => {
    let reads = 0;
    const fetchMock = mockFetch({
      'GET /api/data/status': () => {
        reads += 1;
        if (reads === 1) return reply(200, { reference: idle, totals: noTotals, refresh_days: 7 });
        if (reads === 2) {
          const now = { ...finished, ok: null, finished_at: null, stage: 'Reading console facts', problems: [] };
          return reply(200, { reference: { running: true, last: now, last_ok: null }, totals: noTotals, refresh_days: 7 });
        }
        const totals = { consoles: 66, companies: 120, series: 900, pictures: 1 };
        return reply(200, { reference: { running: false, last: finished, last_ok: finished }, totals, refresh_days: 7 });
      },
      'POST /api/data/reference/refresh': () => reply(202, { run: { id: 1, stage: 'Starting' } }),
    });
    render(<DataCard pollMs={50} />);
    const user = userEvent.setup();
    expect(await screen.findByText('0 consoles · 0 companies · 0 series · 0 photos and logos')).toBeInTheDocument();
    expect(screen.getByText(/refreshes every 7 days/)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Load now' }));
    expect(await screen.findByText('Loading now: Reading console facts…')).toBeInTheDocument();
    expect(await screen.findByText('66 consoles · 120 companies · 900 series · 1 photo or logo')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Refresh now' })).toBeEnabled();
    expect(screen.queryByText(/Loading now/)).not.toBeInTheDocument();
    expect(screen.getByText('Not found on Wikidata: Toaster')).toBeInTheDocument();
    expect(screen.getByText('Notes from the last load (1)')).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith('/api/data/reference/refresh', expect.objectContaining({ method: 'POST' }));
  });

  it('says why the last load stopped', async () => {
    const stopped = { ...finished, id: 2, ok: false, stage: 'Stopped', problems: [], error: 'query.wikidata.org answered 500, 4 tries' };
    mockFetch({
      'GET /api/data/status': {
        reference: { running: false, last: stopped, last_ok: finished },
        totals: { consoles: 66, companies: 2, series: 1, pictures: 3 },
        refresh_days: 7,
      },
    });
    render(<DataCard />);
    expect(await screen.findByRole('alert')).toHaveTextContent('The last try stopped: query.wikidata.org answered 500, 4 tries');
    expect(screen.getByText(/^Last loaded /)).toBeInTheDocument();
    expect(screen.getByText('66 consoles · 2 companies · 1 series · 3 photos and logos')).toBeInTheDocument();
    expect(screen.queryByText(/Notes from the last load/)).not.toBeInTheDocument();
  });

  it('shows a refusal from the server', async () => {
    mockFetch({
      'GET /api/data/status': { reference: idle, totals: noTotals, refresh_days: 7 },
      'POST /api/data/reference/refresh': () => reply(409, { detail: "It's already running." }),
    });
    render(<DataCard />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Load now' }));
    expect(await screen.findByRole('alert')).toHaveTextContent("It's already running.");
  });

  it('asks for a contact before loading', async () => {
    mockFetch({
      'GET /api/data/status': { reference: idle, totals: noTotals, refresh_days: 7, contact_set: false },
    });
    render(<DataCard />);
    expect(await screen.findByText(/Add an email address or website under Settings > Connections/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Load now' })).toBeDisabled();
  });

  it('reads the game lists when asked', async () => {
    let reads = 0;
    const readDone = { ...finished, id: 7, problems: ['No list in the folder for: Saturn'] };
    const fetchMock = mockFetch({
      'GET /api/data/status': () => {
        reads += 1;
        const games = reads === 1
          ? { running: false, last: null, last_ok: null, lists_dir_set: true }
          : { running: false, last: readDone, last_ok: readDone, lists_dir_set: true };
        const totals = reads === 1 ? noTotals : { ...noTotals, games: 31787, versions: 53002 };
        return reply(200, { reference: idle, games, totals, refresh_days: 7 });
      },
      'POST /api/data/games/refresh': () => reply(202, { run: { id: 7, stage: 'Starting' } }),
    });
    render(<DataCard />);
    const user = userEvent.setup();
    const card = await screen.findByRole('region', { name: 'Game lists' });
    expect(within(card).getByText('0 games · 0 versions')).toBeInTheDocument();
    await user.click(within(card).getByRole('button', { name: 'Read the lists now' }));
    expect(await within(card).findByText('31,787 games · 53,002 versions')).toBeInTheDocument();
    expect(within(card).getByText(/^Last read /)).toBeInTheDocument();
    expect(within(card).getByText('Notes from the last reading (1)')).toBeInTheDocument();
    expect(within(card).getByRole('button', { name: 'Read them again now' })).toBeEnabled();
    expect(fetchMock).toHaveBeenCalledWith('/api/data/games/refresh', expect.objectContaining({ method: 'POST' }));
  });

  it('asks for the lists folder before reading', async () => {
    mockFetch({
      'GET /api/data/status': {
        reference: idle,
        games: { running: false, last: null, last_ok: null, lists_dir_set: false },
        totals: noTotals,
        refresh_days: 7,
      },
    });
    render(<DataCard />);
    const card = await screen.findByRole('region', { name: 'Game lists' });
    expect(within(card).getByText(/Set THEVAULT_LISTS_DIR/)).toBeInTheDocument();
    expect(within(card).getByRole('button', { name: 'Read the lists now' })).toBeDisabled();
    // The facts loader isn't held up by it.
    expect(screen.getByRole('button', { name: 'Load now' })).toBeEnabled();
  });
});

describe('Logs', () => {
  it('shows what the server logged', async () => {
    mockFetch({
      'GET /api/auth/status': status(boss),
      'GET /api/system/logs': {
        entries: [
          {
            id: 1,
            time: '2026-12-10T20:00:00.000+00:00',
            level: 'WARNING',
            logger: 'thevault.api.auth',
            message: 'Wrong user name or password from 10.0.0.9',
            exception: null,
          },
        ],
        has_more: false,
        kept: 1,
        capacity: 5000,
        counts: { DEBUG: 0, INFO: 0, WARNING: 1, ERROR: 0, CRITICAL: 0 },
        files_on: true,
      },
    });
    renderAt('/logs');
    expect(await screen.findByText(/Wrong user name or password from 10\.0\.0\.9/)).toBeInTheDocument();
  });
});

describe('Arcadarr library card', () => {
  it('reads the server library when asked', async () => {
    let reads = 0;
    const readDone = { ...finished, id: 9, problems: ['Nintendo Entertainment System: 2 titles in Arcadarr matched no game here: Gyromite; R.O.B.'] };
    const fetchMock = mockFetch({
      'GET /api/data/status': () => {
        reads += 1;
        const library = reads === 1
          ? { running: false, last: null, last_ok: null, arcadarr_set: true }
          : { running: false, last: readDone, last_ok: readDone, arcadarr_set: true };
        const totals = { ...noTotals, on_server: reads === 1 ? 0 : 1412 };
        return reply(200, { reference: idle, library, totals, refresh_days: 7 });
      },
      'POST /api/data/library/refresh': () => reply(202, { run: { id: 9, stage: 'Starting' } }),
    });
    render(<DataCard />);
    const user = userEvent.setup();
    const card = await screen.findByRole('region', { name: "Arcadarr's library" });
    expect(within(card).getByText('0 games on the server')).toBeInTheDocument();
    await user.click(within(card).getByRole('button', { name: 'Read it now' }));
    expect(await within(card).findByText('1,412 games on the server')).toBeInTheDocument();
    expect(within(card).getByText('Notes from the last reading (1)')).toBeInTheDocument();
    expect(within(card).getByRole('button', { name: 'Read it again now' })).toBeEnabled();
    expect(fetchMock).toHaveBeenCalledWith('/api/data/library/refresh', expect.objectContaining({ method: 'POST' }));
  });

  it('asks for the Arcadarr settings first', async () => {
    mockFetch({
      'GET /api/data/status': {
        reference: idle,
        library: { running: false, last: null, last_ok: null, arcadarr_set: false },
        totals: noTotals,
        refresh_days: 7,
      },
    });
    render(<DataCard />);
    const card = await screen.findByRole('region', { name: "Arcadarr's library" });
    expect(within(card).getByText(/Add Arcadarr's address and API key under Settings > Connections/)).toBeInTheDocument();
    expect(within(card).getByRole('button', { name: 'Read it now' })).toBeDisabled();
  });
});

describe('Requests', () => {
  it('links a profile to Requestarr', async () => {
    const kidRow = { ...boss, id: 2, username: 'kiddo', role: 'user', is_admin: false, requestarr_name: null };
    let profiles = [boss, kidRow];
    const fetchMock = mockFetch({
      'GET /api/auth/status': status(boss),
      'GET /api/users': () => reply(200, profiles),
      'PATCH /api/users/2': (init) => {
        profiles = [boss, { ...kidRow, ...JSON.parse(init.body) }];
        return reply(200, profiles[1]);
      },
    });
    renderAt('/users');
    const user = userEvent.setup();
    expect(await screen.findAllByText(/not linked to Requestarr/)).toHaveLength(2);
    const buttons = await screen.findAllByRole('button', { name: 'Link to Requestarr' });
    await user.click(buttons[1]);
    const box = screen.getByRole('textbox', { name: "kiddo's user name in Requestarr" });
    expect(box).toHaveValue('kiddo');
    await user.clear(box);
    await user.type(box, 'Big Kid');
    await user.click(screen.getByRole('button', { name: 'Save' }));
    expect(await screen.findByText(/Big Kid in Requestarr/)).toBeInTheDocument();
    expect(bodyOf(fetchMock, 'PATCH', '/api/users/2')).toEqual({ requestarr_name: 'Big Kid' });
  });

  it('checks the Requestarr connection from Settings > Connections', async () => {
    const linked = { url: 'http://192.168.1.10:7979', url_from: 'page', key_set: true, key_from: 'page', ready: true };
    mockFetch({
      'GET /api/connections': { ...empty, requestarr: linked },
      'POST /api/data/requestarr/check': { ok: true, detail: 'Requestarr 0.9.0 answered and took the key.' },
    });
    render(<Connections />);
    const user = userEvent.setup();
    const card = await screen.findByRole('region', { name: 'Requests' });
    await user.click(within(card).getByRole('button', { name: 'Check the connection' }));
    expect(await within(card).findByRole('status')).toHaveTextContent('Requestarr 0.9.0 answered and took the key.');
  });

  it('says what to set when Requestarr isn\'t set up', async () => {
    mockFetch({ 'GET /api/connections': empty });
    render(<Connections />);
    const card = await screen.findByRole('region', { name: 'Requests' });
    expect(within(card).getByText(/Save Requestarr's address and a service key above/)).toBeInTheDocument();
    expect(within(card).getByRole('button', { name: 'Check the connection' })).toBeDisabled();
  });
});

describe('Connections', () => {
  it('checks and saves the Arcadarr key without ever showing it', async () => {
    const saved = {
      ...empty,
      arcadarr: { url: 'http://192.168.1.10:6502', url_from: 'page', key_set: true, key_from: 'page', ready: true },
      detail: 'Arcadarr answered and took the key. It has 40 systems. Saved.',
    };
    const fetchMock = mockFetch({
      'GET /api/connections': empty,
      'PUT /api/connections/arcadarr': () => reply(200, saved),
    });
    const changed = vi.fn();
    render(<Connections onChange={changed} />);
    const user = userEvent.setup();
    const card = await screen.findByRole('region', { name: 'Arcadarr' });
    // Nothing saved yet: the boxes show straight away, with no Edit button.
    expect(within(card).queryByRole('button', { name: 'Edit Arcadarr' })).toBeNull();
    const form = within(card).getByRole('form', { name: 'Arcadarr connection' });
    const save = within(form).getByRole('button', { name: 'Check and save' });
    expect(save).toBeDisabled();
    await user.type(within(form).getByLabelText("Arcadarr's address"), 'http://192.168.1.10:6502');
    await user.type(within(form).getByLabelText("Arcadarr's API key"), 'pasted-key-123');
    await user.click(save);
    expect(await within(card).findByRole('status')).toHaveTextContent('It has 40 systems. Saved.');
    expect(bodyOf(fetchMock, 'PUT', '/api/connections/arcadarr')).toEqual({
      url: 'http://192.168.1.10:6502',
      api_key: 'pasted-key-123',
    });
    // Saved: read-only now, the key never shown.
    expect(within(card).queryByRole('form')).toBeNull();
    expect(within(card).getByText('http://192.168.1.10:6502')).toBeInTheDocument();
    expect(within(card).getByText('Saved (hidden)')).toBeInTheDocument();
    expect(screen.queryByText(/pasted-key-123/)).toBeNull();
    expect(within(card).getByRole('button', { name: 'Edit Arcadarr' })).toHaveFocus();
    expect(within(card).getByRole('button', { name: 'Remove Arcadarr' })).toBeInTheDocument();
    expect(changed).toHaveBeenCalled();
  });

  it('says why a key was turned down', async () => {
    mockFetch({
      'GET /api/connections': empty,
      'PUT /api/connections/requestarr': () =>
        reply(400, { detail: "Requestarr turned The Vault's key down. Nothing was saved." }),
    });
    render(<Connections />);
    const user = userEvent.setup();
    const form = await screen.findByRole('form', { name: 'Requestarr connection' });
    await user.type(within(form).getByLabelText("Requestarr's address"), 'http://192.168.1.10:7979');
    await user.type(within(form).getByLabelText("Requestarr's service key"), 'wrong-key-123');
    await user.click(within(form).getByRole('button', { name: 'Check and save' }));
    expect(await within(form).findByRole('alert')).toHaveTextContent('Nothing was saved.');
    expect(within(form).getByLabelText("Requestarr's service key")).toHaveValue('wrong-key-123');
  });

  it('shows a saved connection read-only until Edit', async () => {
    const fromEnv = { url: 'http://192.168.1.10:6502', url_from: 'env', key_set: true, key_from: 'env', ready: true };
    mockFetch({ 'GET /api/connections': { ...empty, arcadarr: fromEnv } });
    render(<Connections />);
    const user = userEvent.setup();
    const card = await screen.findByRole('region', { name: 'Arcadarr' });
    expect(within(card).queryByRole('form')).toBeNull();
    expect(within(card).getByText("In the server's settings file (hidden)")).toBeInTheDocument();
    // From the settings file, so there's nothing on this page to remove.
    expect(within(card).queryByRole('button', { name: 'Remove Arcadarr' })).toBeNull();

    await user.click(within(card).getByRole('button', { name: 'Edit Arcadarr' }));
    const form = within(card).getByRole('form', { name: 'Arcadarr connection' });
    expect(within(form).getByLabelText("Arcadarr's address")).toHaveValue('http://192.168.1.10:6502');
    expect(within(form).getByLabelText("Arcadarr's address")).toHaveFocus();
    expect(within(form).getByLabelText("Arcadarr's API key")).toHaveValue('');
    expect(within(form).getByRole('button', { name: 'Check and save' })).toBeEnabled();

    await user.click(within(form).getByRole('button', { name: 'Cancel' }));
    expect(within(card).queryByRole('form')).toBeNull();
    expect(within(card).getByRole('button', { name: 'Edit Arcadarr' })).toHaveFocus();
  });

  it('saves the Wikimedia contact, then shows it read-only', async () => {
    const fetchMock = mockFetch({
      'GET /api/connections': empty,
      'PUT /api/connections/contact': (init) =>
        reply(200, { ...empty, contact: { value: JSON.parse(init.body).contact, from: 'page' } }),
    });
    render(<Connections />);
    const user = userEvent.setup();
    const card = await screen.findByRole('region', { name: 'Contact for Wikimedia' });
    const form = within(card).getByRole('form', { name: 'Contact for Wikimedia' });
    await user.type(within(form).getByLabelText('Email address or website'), 'owner@example.invalid');
    await user.click(within(form).getByRole('button', { name: 'Save' }));
    expect(await within(card).findByRole('status')).toHaveTextContent('Saved.');
    expect(bodyOf(fetchMock, 'PUT', '/api/connections/contact')).toEqual({ contact: 'owner@example.invalid' });
    expect(within(card).queryByRole('form')).toBeNull();
    expect(within(card).getByText('owner@example.invalid')).toBeInTheDocument();
    expect(within(card).getByRole('button', { name: 'Edit the contact for Wikimedia' })).toBeInTheDocument();
    expect(within(card).getByRole('button', { name: 'Remove the contact for Wikimedia' })).toBeInTheDocument();
  });
});

describe('Sources and credits', () => {
  const kid = { ...boss, id: 2, username: 'kid', role: 'user', is_admin: false };

  it('names every source and credits each photo', async () => {
    mockFetch({
      'GET /api/auth/status': status(kid),
      'GET /api/credits': {
        counts: { games: 1234, igdb_games: 900, wikidata_consoles: 66, wikipedia_intros: 60, photos: 1 },
        photos: [
          {
            name: 'Nintendo Entertainment System',
            what: 'Photo',
            link: '/consoles/nes',
            artist: 'Evan-Amos',
            license: 'Public domain',
            license_url: null,
            page_url: 'https://commons.wikimedia.org/wiki/File:NES.jpg',
          },
        ],
      },
    });
    renderAt('/credits');
    expect(await screen.findByRole('heading', { name: 'Sources and credits' })).toBeInTheDocument();
    for (const name of ['No-Intro and Redump', 'IGDB.com', 'Wikidata', 'Wikipedia', 'Wikimedia Commons']) {
      expect(screen.getByRole('heading', { name })).toBeInTheDocument();
    }
    expect(screen.getByText('On this server: 1,234 games')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'CC BY-SA 4.0' })).toHaveAttribute('href', 'https://creativecommons.org/licenses/by-sa/4.0/');
    const photo = screen.getByRole('link', { name: 'Nintendo Entertainment System' });
    expect(photo).toHaveAttribute('href', '/consoles/nes');
    const row = photo.closest('li');
    expect(within(row).getByText(/Evan-Amos/)).toBeInTheDocument();
    expect(within(row).getByRole('link', { name: 'Wikimedia Commons' })).toHaveAttribute('target', '_blank');
    // Everyone signed in finds it in the menu, not only admins.
    expect(screen.getAllByRole('link', { name: 'Sources and credits' }).length).toBeGreaterThan(0);
  });

  it('says when no photos are saved yet', async () => {
    mockFetch({
      'GET /api/auth/status': status(boss),
      'GET /api/credits': { counts: { games: 0, igdb_games: 0, wikidata_consoles: 0, wikipedia_intros: 0, photos: 0 }, photos: [] },
    });
    renderAt('/credits');
    expect(await screen.findByText('No photos or logos have been saved on this server yet.')).toBeInTheDocument();
    expect(screen.queryByText(/On this server:/)).not.toBeInTheDocument();
  });
});
