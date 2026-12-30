import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import App from './App.jsx';
import { headingSkips } from './headings.testutil.js';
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

describe('Users', () => {
  it('lists users and adds a new one', async () => {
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
    await user.click(screen.getByRole('button', { name: 'Add user' }));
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
    // Greyed out until something changes.
    expect(screen.getByRole('button', { name: 'No changes' })).toBeDisabled();
    await user.click(screen.getByLabelText('Japan'));
    await user.click(screen.getByRole('button', { name: 'Save changes' }));
    expect(await screen.findByText('Saved.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'No changes' })).toBeDisabled();
    expect(bodyOf(fetchMock, 'PUT', '/api/settings')).toEqual({ first_region: 'jp' });
    expect(screen.getByLabelText('Japan')).toBeChecked();
    expect(screen.getByText('The Vault 0.1.0')).toBeInTheDocument();
  });

  it('goes h1 then h2, with no heading level skipped (axe heading-order)', async () => {
    mockFetch(pages);
    renderAt('/settings');
    await screen.findByLabelText('North America');
    const main = screen.getByRole('main');
    const levels = within(main)
      .getAllByRole('heading')
      .map((h) => Number(h.tagName.slice(1)));
    expect(levels[0]).toBe(1);
    expect(levels[1]).toBe(2);
    levels.slice(1).forEach((level, i) => expect(level).toBeLessThanOrEqual(levels[i] + 1));
    expect(main.querySelector('#appearance').tagName).toBe('H2');
  });

  it('asks before leaving with changes not saved, and saves with Ctrl+S', async () => {
    const fetchMock = mockFetch({ ...pages, 'PUT /api/settings': (init) => reply(200, JSON.parse(init.body)) });
    renderAt('/settings');
    const user = userEvent.setup();
    await user.click(await screen.findByLabelText('Europe'));
    const nav = screen.getByRole('navigation', { name: 'Main' });
    await user.click(within(nav).getByRole('link', { name: 'Timeline' }));
    const ask = screen.getByRole('alertdialog', { name: 'Leave without saving?' });
    await user.click(within(ask).getByRole('button', { name: 'Cancel' }));
    expect(screen.getByLabelText('Europe')).toBeChecked();
    await user.keyboard('{Control>}s{/Control}');
    expect(await screen.findByText('Saved.')).toBeInTheDocument();
    expect(bodyOf(fetchMock, 'PUT', '/api/settings')).toEqual({ first_region: 'eu' });
    // Saved: the same link leaves without asking.
    await user.click(within(nav).getByRole('link', { name: 'Timeline' }));
    await waitFor(() => expect(within(nav).getByRole('link', { name: 'Timeline' })).toHaveAttribute('aria-current', 'page'));
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
    expect(screen.queryByLabelText('Europe')).not.toBeInTheDocument();
  });

  it('leaves when told to, changes and all', async () => {
    mockFetch(pages);
    renderAt('/settings');
    const user = userEvent.setup();
    await user.click(await screen.findByLabelText('Japan'));
    const nav = screen.getByRole('navigation', { name: 'Main' });
    await user.click(within(nav).getByRole('link', { name: 'Timeline' }));
    await user.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Leave' }));
    // Leaving comes after the dialog's answer (an awaited promise), so wait for it.
    await waitFor(() => expect(within(nav).getByRole('link', { name: 'Timeline' })).toHaveAttribute('aria-current', 'page'));
    expect(screen.queryByLabelText('Japan')).not.toBeInTheDocument();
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
    expect(within(tabs).getAllByRole('link').map((a) => a.textContent)).toEqual([
      'General',
      'Connections',
      'Game data',
      'API',
    ]);
    // React Router 7 makes the jump to /settings/general a moment later, so wait for its page first.
    expect(await screen.findByRole('heading', { name: 'Region shown first' })).toBeInTheDocument();
    expect(within(tabs).getByRole('link', { name: 'General' })).toHaveAttribute('aria-current', 'page');

    await user.click(within(tabs).getByRole('link', { name: 'Connections' }));
    // The router moves a moment after the click: wait for the new page first.
    expect(await screen.findByRole('region', { name: 'Arcadarr' })).toBeInTheDocument();
    await waitFor(() => expect(within(tabs).getByRole('link', { name: 'Connections' })).toHaveAttribute('aria-current', 'page'));
    expect(screen.queryByRole('heading', { name: 'Region shown first' })).not.toBeInTheDocument();

    await user.click(within(tabs).getByRole('link', { name: 'Game data' }));
    expect(await screen.findByRole('button', { name: 'Load now' })).toBeEnabled();
    await waitFor(() => expect(screen.queryByRole('region', { name: 'Arcadarr' })).not.toBeInTheDocument());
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
    // The run is idle until Load now, then runs until the test lets it
    // finish, so the "Loading now" line can't vanish at the next 50 ms poll
    // between finding it and checking it (that made this test fail now and
    // then under load).
    let phase = 'idle';
    const fetchMock = mockFetch({
      'GET /api/data/status': () => {
        if (phase === 'idle') return reply(200, { reference: idle, totals: noTotals, refresh_days: 7 });
        if (phase === 'running') {
          const now = { ...finished, ok: null, finished_at: null, stage: 'Reading console facts', problems: [] };
          return reply(200, { reference: { running: true, last: now, last_ok: null }, totals: noTotals, refresh_days: 7 });
        }
        const totals = { consoles: 66, companies: 120, series: 900, pictures: 1 };
        return reply(200, { reference: { running: false, last: finished, last_ok: finished }, totals, refresh_days: 7 });
      },
      'POST /api/data/reference/refresh': () => {
        phase = 'running';
        return reply(202, { run: { id: 1, stage: 'Starting' } });
      },
    });
    render(<MemoryRouter><DataCard pollMs={50} /></MemoryRouter>);
    const user = userEvent.setup();
    expect(await screen.findByText('0 consoles · 0 companies · 0 series · 0 photos and logos')).toBeInTheDocument();
    expect(screen.getByText(/refreshes every 7 days/)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Load now' }));
    expect(await screen.findByText('Loading now: Reading console facts…')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Load now' })).toBeDisabled();
    phase = 'done';
    expect(await screen.findByText('66 consoles · 120 companies · 900 series · 1 photo or logo')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Load now' })).toBeEnabled();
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
    render(<MemoryRouter><DataCard /></MemoryRouter>);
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
    render(<MemoryRouter><DataCard /></MemoryRouter>);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Load now' }));
    expect(await screen.findByRole('alert')).toHaveTextContent("It's already running.");
  });

  it('asks for a contact before loading', async () => {
    mockFetch({
      'GET /api/data/status': { reference: idle, totals: noTotals, refresh_days: 7, contact_set: false },
    });
    render(<MemoryRouter><DataCard /></MemoryRouter>);
    const note = await screen.findByRole('note');
    expect(note).toHaveTextContent(/Add an email address or website under Settings > Connections/);
    expect(note.className).not.toContain('text-danger');
    expect(within(note).getByRole('link', { name: 'Set up' })).toHaveAttribute('href', '/settings/connections');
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
    render(<MemoryRouter><DataCard /></MemoryRouter>);
    const user = userEvent.setup();
    const card = await screen.findByRole('region', { name: 'Game lists' });
    expect(within(card).getByText('0 games · 0 versions')).toBeInTheDocument();
    await user.click(within(card).getByRole('button', { name: 'Load now' }));
    expect(await within(card).findByText('31,787 games · 53,002 versions')).toBeInTheDocument();
    expect(within(card).getByText(/^Last loaded /)).toBeInTheDocument();
    expect(within(card).getByText('Notes from the last load (1)')).toBeInTheDocument();
    expect(within(card).getByRole('button', { name: 'Load now' })).toBeEnabled();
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
    render(<MemoryRouter><DataCard /></MemoryRouter>);
    const card = await screen.findByRole('region', { name: 'Game lists' });
    expect(within(card).getByText(/Set THEVAULT_LISTS_DIR/)).toBeInTheDocument();
    expect(within(card).getByRole('button', { name: 'Load now' })).toBeDisabled();
    // The facts loader isn't held up by it.
    const facts = screen.getByRole('region', { name: /Consoles, companies and series/ });
    expect(within(facts).getByRole('button', { name: 'Load now' })).toBeEnabled();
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
    render(<MemoryRouter><DataCard /></MemoryRouter>);
    const user = userEvent.setup();
    const card = await screen.findByRole('region', { name: "Arcadarr's library" });
    expect(within(card).getByText('0 games on the server')).toBeInTheDocument();
    await user.click(within(card).getByRole('button', { name: 'Load now' }));
    expect(await within(card).findByText('1,412 games on the server')).toBeInTheDocument();
    expect(within(card).getByText('Notes from the last load (1)')).toBeInTheDocument();
    expect(within(card).getByRole('button', { name: 'Load now' })).toBeEnabled();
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
    render(<MemoryRouter><DataCard /></MemoryRouter>);
    const card = await screen.findByRole('region', { name: "Arcadarr's library" });
    expect(within(card).getByText(/Add Arcadarr's address and API key under Settings > Connections/)).toBeInTheDocument();
    expect(within(card).getByRole('button', { name: 'Load now' })).toBeDisabled();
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
    await user.click(within(card).getByRole('button', { name: 'Test Requestarr' }));
    expect(await within(card).findByRole('status')).toHaveTextContent('Requestarr 0.9.0 answered and took the key.');
  });

  it('says what to set when Requestarr isn\'t set up', async () => {
    mockFetch({ 'GET /api/connections': empty });
    render(<Connections />);
    const card = await screen.findByRole('region', { name: 'Requests' });
    expect(within(card).getByText(/Save Requestarr's address and a service key above/)).toBeInTheDocument();
    expect(within(card).getByRole('button', { name: 'Test Requestarr' })).toBeDisabled();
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
    const save = within(form).getByRole('button', { name: 'Save' });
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

  it('asks for the key again when only the address changes', async () => {
    const saved = { url: 'http://192.168.1.10:6502', url_from: 'page', key_set: true, key_from: 'page', ready: true };
    const fetchMock = mockFetch({
      'GET /api/connections': { ...empty, arcadarr: saved },
      'PUT /api/connections/arcadarr': () => reply(200, { ...empty, arcadarr: saved, detail: 'Saved.' }),
    });
    render(<Connections />);
    const user = userEvent.setup();
    const card = await screen.findByRole('region', { name: 'Arcadarr' });
    await user.click(within(card).getByRole('button', { name: 'Edit Arcadarr' }));
    const form = within(card).getByRole('form', { name: 'Arcadarr connection' });
    const address = within(form).getByLabelText("Arcadarr's address");
    // The same address, a slash added: the saved key may be kept.
    await user.type(address, '/');
    expect(within(form).getByRole('button', { name: 'Save' })).toBeEnabled();
    // A new address: Save waits for the key, and says why.
    await user.clear(address);
    await user.type(address, 'http://192.168.1.99:6502');
    expect(within(form).getByRole('button', { name: 'Save' })).toBeDisabled();
    expect(within(form).getByText(/A saved key is only sent to the address it was saved with/)).toBeInTheDocument();
    const madeUp = 'k'.repeat(12); // not a real key
    await user.type(within(form).getByLabelText("Arcadarr's API key"), madeUp);
    await user.click(within(form).getByRole('button', { name: 'Save' }));
    await waitFor(() =>
      expect(bodyOf(fetchMock, 'PUT', '/api/connections/arcadarr')).toEqual({ url: 'http://192.168.1.99:6502', api_key: madeUp }),
    );
  });

  it('asks in a dialog before removing a connection: Esc and Cancel keep it, Remove removes it', async () => {
    const saved = { url: 'http://192.168.1.10:6502', url_from: 'page', key_set: true, key_from: 'page', ready: true };
    const fetchMock = mockFetch({
      'GET /api/connections': { ...empty, arcadarr: saved },
      'DELETE /api/connections/arcadarr': () => reply(200, empty),
    });
    const confirmSpy = vi.fn(() => true);
    vi.stubGlobal('confirm', confirmSpy);
    render(<Connections />);
    const user = userEvent.setup();
    const card = await screen.findByRole('region', { name: 'Arcadarr' });
    const removeButton = within(card).getByRole('button', { name: 'Remove Arcadarr' });

    await user.click(removeButton);
    let ask = screen.getByRole('alertdialog', { name: "Remove Arcadarr's address and key?" });
    expect(ask).toHaveAttribute('aria-modal', 'true');
    expect(within(ask).getByRole('button', { name: 'Cancel' })).toHaveFocus();
    // Focus stays inside: Tab from the last button goes back to the first.
    await user.tab();
    expect(within(ask).getByRole('button', { name: 'Remove' })).toHaveFocus();
    await user.tab();
    expect(within(ask).getByRole('button', { name: 'Cancel' })).toHaveFocus();
    await user.keyboard('{Escape}');
    expect(screen.queryByRole('alertdialog')).toBeNull();
    expect(removeButton).toHaveFocus();

    await user.click(removeButton);
    await user.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Cancel' }));
    expect(screen.queryByRole('alertdialog')).toBeNull();
    expect(fetchMock).not.toHaveBeenCalledWith('/api/connections/arcadarr', expect.objectContaining({ method: 'DELETE' }));

    await user.click(removeButton);
    ask = screen.getByRole('alertdialog');
    await user.click(within(ask).getByRole('button', { name: 'Remove' }));
    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith('/api/connections/arcadarr', expect.objectContaining({ method: 'DELETE' })),
    );
    expect(await within(card).findByRole('status')).toHaveTextContent('Removed.');
    // Never the browser's own pop-up.
    expect(confirmSpy).not.toHaveBeenCalled();
    vi.unstubAllGlobals();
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
    await user.click(within(form).getByRole('button', { name: 'Save' }));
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
    expect(within(form).getByRole('button', { name: 'Save' })).toBeEnabled();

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

describe('Not found', () => {
  it('has a page for an unknown address, with a search box and a way home', async () => {
    mockFetch({ 'GET /api/auth/status': status(boss), 'GET /api/search?q=zelda': { query: 'zelda', groups: [] } });
    renderAt('/no-such-page');
    expect(await screen.findByRole('heading', { name: 'Page not found' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Go to the home page' })).toHaveAttribute('href', '/');
    const user = userEvent.setup();
    await user.type(screen.getByLabelText('Search for a game, console, series or company'), 'zelda');
    await user.click(screen.getByRole('button', { name: 'Search' }));
    expect(await screen.findByRole('heading', { name: /Find a game/ })).toBeInTheDocument();
  });

  it('says which thing is missing when the server answers 404', async () => {
    mockFetch({
      'GET /api/auth/status': status(boss),
      'GET /api/consoles/nes/games/nope': () => reply(404, { detail: 'No such game.' }),
      'GET /api/consoles/nope': () => reply(404, { detail: 'No such console.' }),
      'GET /api/years/abc': () => reply(422, { detail: [{ msg: 'not a number' }] }),
    });
    const { unmount } = renderAt('/consoles/nes/games/nope');
    expect(await screen.findByRole('heading', { name: 'Game not found' })).toBeInTheDocument();
    unmount();
    const again = renderAt('/consoles/nope');
    expect(await screen.findByRole('heading', { name: 'Console not found' })).toBeInTheDocument();
    again.unmount();
    renderAt('/years/abc');
    expect(await screen.findByRole('heading', { name: 'Year not found' })).toBeInTheDocument();
  });
});

describe('What should we play?', () => {
  const game = (slug, title, extra = {}) => ({
    slug,
    title,
    variant: null,
    console: { slug: 'nes', name: 'Nintendo Entertainment System', short_name: 'NES' },
    year: 1987,
    score: 90,
    genres: ['Adventure'],
    themes: [],
    cover: null,
    poster: null,
    owned: true,
    mark: 'own',
    ...extra,
  });

  it('lists matches, says what IGDB couldn’t judge, and picks one at a time', async () => {
    const zelda = game('zelda', 'The Legend of Zelda');
    const metroid = game('metroid', 'Metroid', { score: null });
    const fetchMock = mockFetch({
      'GET /api/auth/status': status(boss),
      'GET /api/system/badge': { count: 0 },
      'GET /api/play/choices?have=ours': { genres: [{ name: 'Adventure', games: 2 }], moods: [] },
      'GET /api/play': { total: 2, offset: 0, limit: 50, unknown: {}, games: [zelda, metroid] },
      'GET /api/play?players=two': { total: 0, offset: 0, limit: 50, unknown: { players: 2 }, games: [] },
      'GET /api/play/pick': { total: 2, unknown: {}, again: false, game: zelda },
      'GET /api/play/pick?seen=nes%2Fzelda': { total: 2, unknown: {}, again: false, game: metroid },
    });
    renderAt('/play');
    expect(await screen.findByRole('heading', { name: 'What should we play?' })).toBeInTheDocument();
    expect(await screen.findByText('2 games match, best first')).toBeInTheDocument();
    expect(screen.getByRole('option', { name: 'Adventure (2)' })).toBeInTheDocument();

    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: 'Pick for me' }));
    const picked = await screen.findByRole('region', { name: 'Picked for you' });
    expect(within(picked).getByRole('heading', { name: 'The Legend of Zelda' })).toHaveFocus();
    expect(within(picked).getByRole('link', { name: 'Open' })).toHaveAttribute('href', '/consoles/nes/games/zelda');
    await user.click(within(picked).getByRole('button', { name: 'Another' }));
    expect(await within(picked).findByRole('heading', { name: 'Metroid' })).toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([u]) => u === '/api/play/pick?seen=nes%2Fzelda')).toBe(true);

    // A new choice clears the pick and says what IGDB couldn't answer for.
    await user.click(screen.getByRole('button', { name: '2 or more' }));
    expect(await screen.findByText("IGDB doesn't say how many can play 2 games, so they're left out.")).toBeInTheDocument();
    expect(screen.queryByRole('region', { name: 'Picked for you' })).not.toBeInTheDocument();
    expect(screen.getByText(/Nothing you have matches those choices/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Pick for me' })).toBeDisabled();
  });

  it('says where the switch is when nobody else picks together', async () => {
    mockFetch({
      'GET /api/auth/status': status(boss),
      'GET /api/system/badge': { count: 0 },
      'GET /api/play/people': { pick_together: false, people: [] },
      'GET /api/play/choices?have=ours': { genres: [], moods: [] },
      'GET /api/play': { total: 0, offset: 0, limit: 50, unknown: {}, games: [] },
    });
    renderAt('/play');
    expect(await screen.findByText(/Nobody else here has turned on picking together yet/)).toBeInTheDocument();
    const main = screen.getByRole('main');
    expect(within(main).getByRole('link', { name: 'My account' })).toHaveAttribute('href', '/account');
    expect(screen.queryByRole('group', { name: "Who's playing" })).not.toBeInTheDocument();
  });

  it('asks you to turn on your own switch first when the server needs it', async () => {
    mockFetch({
      'GET /api/auth/status': status(boss),
      'GET /api/system/badge': { count: 0 },
      'GET /api/play/people': { pick_together: false, own_switch_needed: true, people: [{ id: 2, name: 'Sam' }] },
    });
    renderAt('/play');
    expect(await screen.findByText('To pick with others, turn on picking games together on My account first.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Sam' })).not.toBeInTheDocument();
  });

  it('lets at most 10 others pick together, as the server allows', async () => {
    const many = Array.from({ length: 11 }, (_, i) => ({ id: i + 2, name: `P${String(i).padStart(2, '0')}` }));
    mockFetch({
      'GET /api/auth/status': status(boss),
      'GET /api/system/badge': { count: 0 },
      'GET /api/play/people': { pick_together: true, people: many },
    });
    renderAt('/play');
    const user = userEvent.setup();
    const who = await screen.findByRole('group', { name: "Who's playing" });
    for (const p of many.slice(0, 10)) await user.click(within(who).getByRole('button', { name: p.name }));
    expect(within(who).getByRole('button', { name: 'P10' })).toBeDisabled();
    expect(within(who).getByRole('button', { name: 'P00' })).toBeEnabled();
    expect(screen.getByText('Up to 10 people can pick with you at once.')).toBeInTheDocument();
  });

  it('picks together, and takes off someone who stopped', async () => {
    const zelda = game('zelda', 'The Legend of Zelda', { owned: false, mark: null, theirs: true });
    let samOn = true;
    const fetchMock = mockFetch({
      'GET /api/auth/status': status(boss),
      'GET /api/system/badge': { count: 0 },
      'GET /api/play/people': () => reply(200, { pick_together: true, people: samOn ? [{ id: 2, name: 'Sam' }] : [] }),
      'GET /api/play/choices?have=ours': { genres: [], moods: [] },
      'GET /api/play/choices?have=ours&with=2': { genres: [], moods: [] },
      'GET /api/play': { total: 1, offset: 0, limit: 50, unknown: {}, games: [zelda] },
      'GET /api/play?with=2': { total: 1, offset: 0, limit: 50, unknown: {}, games: [zelda] },
      'GET /api/play/pick?with=2': () =>
        samOn ? reply(200, { total: 1, unknown: {}, again: false, game: zelda }) : reply(404, { detail: 'No such person to pick with.' }),
    });
    renderAt('/play');
    const user = userEvent.setup();
    const who = await screen.findByRole('group', { name: "Who's playing" });
    expect(within(who).getByRole('button', { name: 'Only me' })).toHaveAttribute('aria-pressed', 'true');
    await user.click(within(who).getByRole('button', { name: 'Sam' }));
    expect(within(who).getByRole('button', { name: 'Sam' })).toHaveAttribute('aria-pressed', 'true');
    await waitFor(() => expect(fetchMock.mock.calls.some(([u]) => u === '/api/play?with=2')).toBe(true));
    expect(screen.getByRole('button', { name: 'On our shelves' })).toBeInTheDocument();
    expect(screen.getByLabelText('Leave out games any of us finished')).toBeChecked();
    expect(screen.getByText(/“Owned” means you own it; “Theirs” means one of them does/)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Pick for me' }));
    const picked = await screen.findByRole('region', { name: 'Picked for all of you' });
    expect(within(picked).getByText('Theirs')).toBeInTheDocument();
    expect(within(picked).queryByText('Owned')).not.toBeInTheDocument();

    // Sam turns it off while this page is open: the next pick takes Sam off.
    samOn = false;
    await user.click(screen.getByRole('button', { name: 'Pick for me' }));
    expect(await screen.findByText('Someone stopped picking together, so they were taken off.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Sam' })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'On my shelf' })).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('forgets the genre when what to pick from changes', async () => {
    const fetchMock = mockFetch({
      'GET /api/auth/status': status(boss),
      'GET /api/system/badge': { count: 0 },
      'GET /api/play/choices?have=ours': { genres: [{ name: 'Shooter', games: 1 }], moods: [] },
      'GET /api/play/choices?have=mine': { genres: [], moods: [] },
      'GET /api/play': { total: 0, offset: 0, limit: 50, unknown: {}, games: [] },
      'GET /api/play?genre=Shooter': { total: 0, offset: 0, limit: 50, unknown: {}, games: [] },
      'GET /api/play?have=mine': { total: 0, offset: 0, limit: 50, unknown: {}, games: [] },
    });
    renderAt('/play');
    const user = userEvent.setup();
    await screen.findByRole('option', { name: 'Shooter (1)' });
    await user.selectOptions(screen.getByLabelText('Genre'), 'Shooter');
    await user.click(screen.getByRole('button', { name: 'On my shelf' }));
    await waitFor(() => expect(fetchMock.mock.calls.some(([u]) => u === '/api/play?have=mine')).toBe(true));
    expect(screen.getByLabelText('Genre')).toHaveValue('');
  });
});

describe('Do we already own this?', () => {
  const tetris = {
    slug: 'tetris',
    title: 'Tetris',
    variant: null,
    console: { slug: 'nes', name: 'Nintendo Entertainment System', short_name: 'NES' },
    regions: ['na'],
    mark: 'own',
    form: 'file',
    server: 'owned',
    owned: true,
    wanted: false,
    request: null,
    play: null,
    versions: [
      { regions: ['USA'], revision: null, serial: 'NES-EI-USA', discs: 1 },
      { regions: ['USA'], revision: 'Rev 1', serial: null, discs: 1 },
    ],
    versions_total: 3,
    others_want: true,
    wanted_by: null,
  };

  it('keeps the shelf and the server apart, and marks it as on the shelf', async () => {
    const fetchMock = mockFetch({
      'GET /api/auth/status': status(boss),
      'GET /api/system/badge': { count: 0 },
      'GET /api/own?q=tetris': { q: 'tetris', games: [tetris], games_total: 1, server_games_mine: false },
      'PUT /api/consoles/nes/games/tetris/mark': (init) =>
        reply(200, { ...JSON.parse(init.body), server: 'owned', owned: true, wanted: false, request: null, play: null }),
    });
    renderAt('/own?q=tetris');
    expect(await screen.findByRole('heading', { name: 'Look a game up before you buy it' })).toBeInTheDocument();
    const card = await screen.findByRole('article', { name: 'Tetris' });
    expect(headingSkips()).toEqual([]);
    // A file is not the shelf, and the server has its own answer.
    expect(within(card).getByText('A file')).toBeInTheDocument();
    expect(within(card).getByText('You have it as a file, not on the shelf.')).toBeInTheDocument();
    expect(within(card).getByText("It's on the server, in Arcadarr's library.")).toBeInTheDocument();
    expect(within(card).getByText('Someone here wants it.')).toBeInTheDocument();
    expect(within(card).getByText(/3 versions:/)).toBeInTheDocument();
    expect(within(card).getByText(/and 1 more/)).toBeInTheDocument();
    expect(within(card).getByTitle('Serial NES-EI-USA')).toHaveTextContent('USA');

    const user = userEvent.setup();
    const shelfButton = within(card).getByRole('button', { name: 'I have it on the shelf' });
    expect(shelfButton).toHaveAttribute('aria-pressed', 'false');
    await user.click(shelfButton);
    expect(await within(card).findByText("It's on your shelf.")).toBeInTheDocument();
    expect(bodyOf(fetchMock, 'PUT', '/api/consoles/nes/games/tetris/mark')).toEqual({ mark: 'own', form: 'shelf' });
    expect(shelfButton).toHaveAttribute('aria-pressed', 'true');
    expect(within(within(card).getByRole('group', { name: 'On your shelf' })).getByText('Yes')).toBeInTheDocument();
    expect(within(within(card).getByRole('group', { name: 'On the server' })).getByText('Yes')).toBeInTheDocument();
  });

  it('names who wants it for an admin, and says when nothing matches', async () => {
    mockFetch({
      'GET /api/auth/status': status(boss),
      'GET /api/system/badge': { count: 0 },
      'GET /api/own?q=tetris': {
        q: 'tetris',
        games: [{ ...tetris, mark: null, form: null, server: null, owned: false, wanted_by: ['Kid', 'Sam'] }],
        games_total: 1,
        server_games_mine: true,
      },
      'GET /api/own?q=zzz': { q: 'zzz', games: [], games_total: 0, server_games_mine: true },
    });
    renderAt('/own?q=tetris');
    const card = await screen.findByRole('article', { name: 'Tetris' });
    expect(within(card).getByText('Kid and Sam want it.')).toBeInTheDocument();
    expect(within(card).getByText('Not on your shelf.')).toBeInTheDocument();
    expect(within(card).getByText('Not on the server.')).toBeInTheDocument();
    const user = userEvent.setup();
    const box = screen.getByLabelText('Game name');
    await user.clear(box);
    await user.type(box, 'zzz');
    expect(await screen.findByText('Nothing found for “zzz”.')).toBeInTheDocument();
  });

  it('is in the menu', async () => {
    mockFetch({ 'GET /api/auth/status': status(boss), 'GET /api/system/badge': { count: 0 } });
    renderAt('/own');
    expect(await screen.findByRole('heading', { name: 'Look a game up before you buy it' })).toBeInTheDocument();
    const nav = screen.getAllByRole('navigation')[0];
    expect(within(nav).getByRole('link', { name: 'Do we already own this?' })).toHaveAttribute('href', '/own');
    expect(screen.getByText('Type at least two letters.')).toBeInTheDocument();
  });
});
