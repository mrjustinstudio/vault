import { beforeEach, describe, expect, it, vi } from 'vitest';
import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import App from './App.jsx';
import { api, ApiError } from './api.js';

function reply(status, body) {
  return Promise.resolve({
    ok: status >= 200 && status < 300,
    status,
    json: () => Promise.resolve(body),
  });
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

const renderApp = (path = '/') =>
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );

// A device whose light or dark setting the test can switch. Other media
// queries (screen widths) keep the test browser's own answers.
function fakeDevice(light) {
  const real = window.matchMedia.bind(window);
  const listeners = new Set();
  const query = {
    media: '(prefers-color-scheme: light)',
    get matches() {
      return light;
    },
    addEventListener: (_type, fn) => listeners.add(fn),
    removeEventListener: (_type, fn) => listeners.delete(fn),
  };
  vi.stubGlobal('matchMedia', (q) => (q === query.media ? query : real(q)));
  return {
    set(next) {
      light = next;
      listeners.forEach((fn) => fn({ matches: next }));
    },
  };
}

const admin = { id: 1, username: 'Boss', display_name: null, is_admin: true, must_change_password: false };

beforeEach(() => {
  localStorage.clear();
  localStorage.setItem('vault-theme', 'dark');
});

describe('App', () => {
  it('asks for the first admin when nothing is set up', async () => {
    mockFetch({ 'GET /api/auth/status': { setup_needed: true, user: null } });
    renderApp();
    expect(await screen.findByText('Make your admin account')).toBeInTheDocument();
  });

  it('makes the first admin with the setup code from the log', async () => {
    let done = false;
    const fetchMock = mockFetch({
      'GET /api/auth/status': () => reply(200, { setup_needed: !done, user: done ? admin : null }),
      'POST /api/auth/setup': () => {
        done = true;
        return reply(200, { setup_needed: false, user: admin });
      },
    });
    renderApp();
    const user = userEvent.setup();
    const button = await screen.findByRole('button', { name: 'Make admin account' });
    await user.type(screen.getByLabelText('User name'), 'Boss');
    await user.type(screen.getByLabelText('Password'), 'correct horse');
    await user.type(screen.getByLabelText('Same password again'), 'correct horse');
    expect(button).toBeDisabled(); // no setup code yet
    expect(screen.getByText('setup-code.txt')).toBeInTheDocument();
    await user.type(screen.getByLabelText('Setup code'), 'abcd-efgh-jkmn');
    await user.click(button);
    expect(await screen.findByText('Welcome, Boss')).toBeInTheDocument();
    const call = fetchMock.mock.calls.find(([u]) => u === '/api/auth/setup');
    expect(JSON.parse(call[1].body)).toEqual({
      username: 'Boss',
      password: 'correct horse',
      setup_code: 'abcd-efgh-jkmn',
    });
  });

  it('shows the sign-in form and signs in', async () => {
    let signedIn = false;
    const fetchMock = mockFetch({
      'GET /api/auth/status': () => reply(200, { setup_needed: false, user: signedIn ? admin : null }),
      'POST /api/auth/login': () => {
        signedIn = true;
        return reply(200, { user: admin });
      },
    });
    renderApp();
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText('User name'), 'Boss');
    await user.type(screen.getByLabelText('Password'), 'correct horse');
    await user.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(await screen.findByText('Welcome, Boss')).toBeInTheDocument();
    const login = fetchMock.mock.calls.find(([u, i]) => u === '/api/auth/login' && i.method === 'POST');
    expect(JSON.parse(login[1].body)).toEqual({ username: 'Boss', password: 'correct horse' });
    expect(screen.getByText('Users')).toBeInTheDocument();
  });

  it('shows the wrong-password message', async () => {
    mockFetch({
      'GET /api/auth/status': { setup_needed: false, user: null },
      'POST /api/auth/login': () => reply(401, { detail: 'Wrong user name or password.' }),
    });
    renderApp();
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText('User name'), 'Boss');
    await user.type(screen.getByLabelText('Password'), 'nope nope');
    await user.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Wrong user name or password.');
  });

  it('makes a new profile choose its own password first', async () => {
    mockFetch({
      'GET /api/auth/status': {
        setup_needed: false,
        user: { ...admin, is_admin: false, username: 'kid', must_change_password: true },
      },
    });
    renderApp();
    expect(await screen.findByText('Choose your own password')).toBeInTheDocument();
    expect(screen.queryByText('Users')).not.toBeInTheDocument();
  });

  it('hides admin pages from users', async () => {
    mockFetch({ 'GET /api/auth/status': { setup_needed: false, user: { ...admin, is_admin: false } } });
    renderApp();
    await waitFor(() => expect(screen.getByText('My account')).toBeInTheDocument());
    expect(screen.queryByText('Users')).not.toBeInTheDocument();
    expect(screen.queryByText('Logs')).not.toBeInTheDocument();
    expect(screen.queryByText('Settings')).not.toBeInTheDocument();
  });

  it('tells other users an admin page is for admins, with a way home', async () => {
    mockFetch({ 'GET /api/auth/status': { setup_needed: false, user: { ...admin, is_admin: false } } });
    for (const [path, what] of [['/users', 'Users'], ['/settings/backups', 'Settings'], ['/logs', 'Logs']]) {
      const { unmount } = renderApp(path);
      expect(await screen.findByRole('heading', { name: `Only admins can open ${what}` })).toBeInTheDocument();
      expect(screen.getByRole('link', { name: 'Go to the home page' })).toHaveAttribute('href', '/');
      expect(screen.queryByRole('link', { name: 'Settings' })).not.toBeInTheDocument();
      unmount();
    }
  });

  it.each([
    ['/users', 'Users'],
    ['/account', 'My account'],
    ['/more', 'More'],
    ['/settings/api', 'Settings'],
    ['/system/logs', 'System'],
  ])('gives %s one visible page title', async (path, title) => {
    mockFetch({ 'GET /api/auth/status': { setup_needed: false, user: admin } });
    renderApp(path);
    expect(await screen.findByRole('heading', { level: 1, name: title })).toBeVisible();
    expect(screen.getAllByRole('heading', { level: 1 })).toHaveLength(1);
  });

  it('steps the menu theme through System, Light and Dark, and remembers it', async () => {
    fakeDevice(false);
    localStorage.removeItem('vault-theme');
    mockFetch({ 'GET /api/auth/status': { setup_needed: false, user: admin } });
    renderApp();
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Account menu' }));
    const menu = within(screen.getByRole('menu', { name: 'Account menu' }));
    await user.click(menu.getByRole('menuitem', { name: 'Theme: system' }));
    expect(document.documentElement.dataset.theme).toBe('light');
    expect(localStorage.getItem('vault-theme')).toBe('light');
    await user.click(menu.getByRole('menuitem', { name: 'Theme: light' }));
    expect(document.documentElement.dataset.theme).toBe('dark');
    expect(localStorage.getItem('vault-theme')).toBe('dark');
    await user.click(menu.getByRole('menuitem', { name: 'Theme: dark' }));
    expect(localStorage.getItem('vault-theme')).toBe('system');
    expect(document.documentElement.dataset.theme).toBe('dark');
    expect(menu.getByRole('menuitem', { name: 'Theme: system' }).querySelector('svg')).toHaveClass('lucide-monitor');
  });

  it('follows the device on System, and keeps Light or Dark from My account', async () => {
    const device = fakeDevice(false);
    localStorage.removeItem('vault-theme');
    // index.html's two bar colors, one per device setting.
    const bars = ['light', 'dark'].map(() => document.head.appendChild(document.createElement('meta')));
    bars.forEach((meta) => meta.setAttribute('name', 'theme-color'));
    mockFetch({ 'GET /api/auth/status': { setup_needed: false, user: { ...admin, is_admin: false } } });
    renderApp('/account');
    const user = userEvent.setup();
    const card = within(await screen.findByRole('region', { name: 'Appearance' }));
    expect(card.getByRole('radio', { name: /System/ })).toBeChecked();
    expect(document.documentElement.dataset.theme).toBe('dark');
    // The device turns light while the page is open.
    act(() => device.set(true));
    expect(document.documentElement.dataset.theme).toBe('light');
    expect(bars.map((meta) => meta.getAttribute('content'))).toEqual(['#f3efe7', '#f3efe7']);

    await user.click(card.getByRole('radio', { name: /Dark/ }));
    expect(document.documentElement.dataset.theme).toBe('dark');
    expect(localStorage.getItem('vault-theme')).toBe('dark');
    // Dark stays dark whatever the device does.
    act(() => device.set(false));
    act(() => device.set(true));
    expect(document.documentElement.dataset.theme).toBe('dark');

    await user.click(card.getByRole('radio', { name: /System/ }));
    expect(localStorage.getItem('vault-theme')).toBe('system');
    expect(document.documentElement.dataset.theme).toBe('light');
    // The account menu's quick switch steps on from System to Light, and the card shows it.
    await user.click(screen.getByRole('button', { name: 'Account menu' }));
    await user.click(screen.getByRole('menuitem', { name: 'Theme: system' }));
    expect(card.getByRole('radio', { name: /Light/ })).toBeChecked();
    await user.click(screen.getByRole('menuitem', { name: 'Theme: light' }));
    expect(card.getByRole('radio', { name: /Dark/ })).toBeChecked();
    expect(bars.map((meta) => meta.getAttribute('content'))).toEqual(['#111316', '#111316']);
    bars.forEach((meta) => meta.remove());
  });

  it('has the same Appearance choice on Settings > General for the admin', async () => {
    fakeDevice(false);
    mockFetch({
      'GET /api/auth/status': { setup_needed: false, user: admin },
      'GET /api/settings': { first_region: 'na' },
      'GET /api/system/status': { app: 'The Vault', version: '0.9.0' },
    });
    renderApp('/settings/general');
    const user = userEvent.setup();
    const card = within(await screen.findByRole('region', { name: 'Appearance' }));
    expect(card.getByRole('radio', { name: /Dark/ })).toBeChecked();
    await user.click(card.getByRole('radio', { name: /Light/ }));
    expect(document.documentElement.dataset.theme).toBe('light');
    expect(localStorage.getItem('vault-theme')).toBe('light');
  });

  it('has a More page for phones that lists the admin pages, and signs out from the account menu', async () => {
    let signedIn = true;
    const fetchMock = mockFetch({
      'GET /api/auth/status': () => reply(200, { setup_needed: false, user: signedIn ? admin : null }),
      'POST /api/auth/logout': () => {
        signedIn = false;
        return reply(200, { ok: true });
      },
    });
    renderApp('/more');
    const main = await screen.findByRole('main');
    for (const name of ['My games', 'My account', 'Users', 'Settings', 'System']) {
      expect(within(main).getByRole('link', { name })).toBeInTheDocument();
    }
    expect(within(main).queryByRole('button', { name: 'Sign out' })).not.toBeInTheDocument();
    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: 'Account menu' }));
    await user.click(screen.getByRole('menuitem', { name: 'Sign out' }));
    expect(await screen.findByRole('button', { name: 'Sign in' })).toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([u, i]) => u === '/api/auth/logout' && i.method === 'POST')).toBe(true);
  });
});

describe('Menus', () => {
  const signedIn = () => mockFetch({ 'GET /api/auth/status': { setup_needed: false, user: admin } });

  it('opens the phone menu from the top bar and closes it with Esc', async () => {
    signedIn();
    renderApp();
    const user = userEvent.setup();
    const open = await screen.findByRole('button', { name: 'Open menu' });
    expect(open).toHaveAttribute('aria-expanded', 'false');
    expect(screen.queryByRole('dialog', { name: 'Menu' })).not.toBeInTheDocument();

    await user.click(open);
    const menu = screen.getByRole('dialog', { name: 'Menu' });
    expect(menu).toHaveAttribute('aria-modal', 'true');
    expect(open).toHaveAttribute('aria-expanded', 'true');
    expect(menu).toContainElement(document.activeElement);
    expect(document.body.style.overflow).toBe('hidden');
    for (const name of ['Home', 'Timeline', 'Consoles', 'Search', 'My games', 'My account', 'Users', 'Settings', 'System']) {
      expect(within(menu).getByRole('link', { name })).toBeInTheDocument();
    }

    await user.keyboard('{Escape}');
    expect(screen.queryByRole('dialog', { name: 'Menu' })).not.toBeInTheDocument();
    expect(open).toHaveAttribute('aria-expanded', 'false');
    expect(open).toHaveFocus();
    expect(document.body.style.overflow).toBe('');
  });

  it('uses the shared Lucide icons, hidden from screen readers, with a cog for Settings', async () => {
    signedIn();
    renderApp();
    const nav = await screen.findByRole('navigation', { name: 'Main' });
    const settings = within(nav).getByRole('link', { name: 'Settings' });
    const icon = settings.querySelector('svg');
    expect(icon).toHaveClass('lucide-settings');
    expect(icon).toHaveAttribute('aria-hidden', 'true');
    expect(icon).toHaveAttribute('width', '20');
    for (const link of within(nav).getAllByRole('link')) {
      expect(link.querySelector('svg.lucide')).not.toBeNull();
    }
  });

  it('closes on the backdrop, the close button and a chosen page', async () => {
    signedIn();
    renderApp();
    const user = userEvent.setup();
    const open = await screen.findByRole('button', { name: 'Open menu' });

    await user.click(open);
    await user.click(screen.getByTestId('menu-backdrop'));
    expect(screen.queryByRole('dialog', { name: 'Menu' })).not.toBeInTheDocument();

    await user.click(open);
    await user.click(screen.getByRole('button', { name: 'Close menu' }));
    expect(screen.queryByRole('dialog', { name: 'Menu' })).not.toBeInTheDocument();

    await user.click(open);
    await user.click(within(screen.getByRole('dialog', { name: 'Menu' })).getByRole('link', { name: 'My account' }));
    // The menu closes when the page changes, which the router does a moment after the click.
    expect(await screen.findByRole('heading', { name: 'Change my password' })).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Menu' })).not.toBeInTheDocument());
  });

  it('keeps focus inside the open menu', async () => {
    signedIn();
    renderApp();
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Open menu' }));
    const menu = screen.getByRole('dialog', { name: 'Menu' });
    const close = within(menu).getByRole('button', { name: 'Close menu' });
    const last = within(menu).getByRole('link', { name: 'Sources and credits' });
    expect(within(menu).queryByRole('button', { name: 'Sign out' })).not.toBeInTheDocument();
    expect(close).toHaveFocus();
    await user.tab({ shift: true });
    expect(last).toHaveFocus();
    await user.tab();
    expect(close).toHaveFocus();
  });

  it('shrinks the sidebar to icons and remembers it', async () => {
    signedIn();
    const { unmount } = renderApp();
    const user = userEvent.setup();
    const shrink = await screen.findByRole('button', { name: 'Collapse sidebar' });
    expect(shrink).toHaveAttribute('aria-expanded', 'true');
    await user.click(shrink);
    const grow = screen.getByRole('button', { name: 'Expand sidebar' });
    expect(grow).toHaveAttribute('aria-expanded', 'false');
    expect(localStorage.getItem('vault-sidebar')).toBe('narrow');
    // The labels stay for screen readers and as tooltips.
    const main = screen.getByRole('navigation', { name: 'Main' });
    expect(within(main).getByRole('link', { name: 'Timeline' })).toHaveAttribute('title', 'Timeline');

    unmount();
    renderApp();
    expect(await screen.findByRole('button', { name: 'Expand sidebar' })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Expand sidebar' }));
    expect(localStorage.getItem('vault-sidebar')).toBe('wide');
    expect(within(screen.getByRole('navigation', { name: 'Main' })).getByRole('link', { name: 'Timeline' })).not.toHaveAttribute('title');
  });
});

describe('Account menu', () => {
  const user1 = { ...admin, id: 2, username: 'Kid', is_admin: false };
  const open = async (who = admin, routes = {}) => {
    const fetchMock = mockFetch({ 'GET /api/auth/status': { setup_needed: false, user: who }, ...routes });
    renderApp('/consoles');
    const user = userEvent.setup();
    const button = await screen.findByRole('button', { name: 'Account menu' });
    await user.click(button);
    return { user, button, fetchMock, menu: screen.getByRole('menu', { name: 'Account menu' }) };
  };
  const names = (menu) => within(menu).getAllByRole('menuitem').map((el) => el.textContent);

  it('lists My account, Theme, Language, Keyboard shortcuts, Restart and Sign out for an admin', async () => {
    const { menu } = await open();
    expect(menu).toHaveTextContent('Signed in as Boss · Admin');
    expect(names(menu)).toEqual(['My account', 'Theme: dark', 'Language', 'Keyboard shortcuts', 'Restart', 'Sign out']);
    expect(within(menu).getAllByRole('separator')).toHaveLength(4);
    expect(within(menu).queryByRole('menuitem', { name: /Shut down/ })).not.toBeInTheDocument();
  });

  it('has no Restart for other users', async () => {
    const { menu } = await open(user1);
    expect(menu).toHaveTextContent('Signed in as Kid · User');
    expect(names(menu)).toEqual(['My account', 'Theme: dark', 'Language', 'Keyboard shortcuts', 'Sign out']);
  });

  it('works by keyboard: arrows move, Esc closes and goes back to the icon', async () => {
    const { user, button, menu } = await open();
    const items = within(menu).getAllByRole('menuitem');
    expect(items[0]).toHaveFocus();
    await user.keyboard('{ArrowUp}');
    expect(items.at(-1)).toHaveFocus();
    await user.keyboard('{ArrowDown}{ArrowDown}');
    expect(items[1]).toHaveFocus();
    await user.keyboard('{End}');
    expect(items.at(-1)).toHaveFocus();
    await user.keyboard('{Home}');
    expect(items[0]).toHaveFocus();
    await user.keyboard('{Escape}');
    expect(screen.queryByRole('menu')).not.toBeInTheDocument();
    expect(button).toHaveFocus();
    expect(button).toHaveAttribute('aria-expanded', 'false');
  });

  it('closes on a click outside', async () => {
    const { user } = await open();
    await user.click(screen.getByRole('main'));
    expect(screen.queryByRole('menu')).not.toBeInTheDocument();
  });

  it('opens My account', async () => {
    const { user } = await open();
    await user.click(screen.getByRole('menuitem', { name: 'My account' }));
    expect(await screen.findByRole('heading', { name: 'Change my password' })).toBeInTheDocument();
    expect(screen.queryByRole('menu')).not.toBeInTheDocument();
  });

  it('picks a language and saves it on the account', async () => {
    const { user, fetchMock } = await open(admin, { 'PUT /api/me/language': { ok: true } });
    await user.click(screen.getByRole('menuitem', { name: 'Language' }));
    const choices = screen.getAllByRole('menuitemradio');
    expect(choices.map((el) => el.textContent)).toEqual(['Follow my browser', 'English', 'Español', 'Français', 'Deutsch', 'Português (Brasil)']);
    expect(screen.getByRole('menuitemradio', { name: 'Follow my browser' })).toHaveAttribute('aria-checked', 'true');
    await user.click(screen.getByRole('menuitemradio', { name: 'English' }));
    const put = fetchMock.mock.calls.find(([u, i]) => u === '/api/me/language' && i.method === 'PUT');
    expect(JSON.parse(put[1].body)).toEqual({ language: 'en' });
  });

  it('shows every shortcut from the menu and with ?, not while typing', async () => {
    const { user } = await open();
    await user.click(screen.getByRole('menuitem', { name: 'Keyboard shortcuts' }));
    const dialog = screen.getByRole('dialog', { name: 'Keyboard shortcuts' });
    expect(dialog).toHaveTextContent('Open this list');
    expect(dialog).toHaveTextContent('Save changes on a settings page');
    await user.keyboard('{Escape}');
    expect(screen.queryByRole('dialog', { name: 'Keyboard shortcuts' })).not.toBeInTheDocument();
    await user.keyboard('?');
    expect(screen.getByRole('dialog', { name: 'Keyboard shortcuts' })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Close' }));
    const box = screen.getByRole('searchbox', { name: 'Search The Vault' });
    await user.keyboard('/');
    expect(box).toHaveFocus();
    await user.keyboard('?');
    expect(box).toHaveValue('?');
    expect(screen.queryByRole('dialog', { name: 'Keyboard shortcuts' })).not.toBeInTheDocument();
  });

  it('restarts after asking, shows Restarting… and reloads when The Vault is back', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      // The old process answers for a while, then goes away, then a new one answers.
      let now = 'old';
      const { user, fetchMock } = await open(admin, {
        'POST /api/system/restart': () => reply(202, { restarting: true, boot: 'b1' }),
        'GET /api/system/status': () =>
          now === 'old' ? reply(200, { boot: 'b1' }) : now === 'new' ? reply(200, { boot: 'b2' }) : Promise.reject(new TypeError('down')),
      });
      const reload = vi.fn();
      vi.stubGlobal('location', { ...window.location, reload });
      await user.click(screen.getByRole('menuitem', { name: 'Restart' }));
      const ask = screen.getByRole('alertdialog', { name: 'Restart The Vault?' });
      await user.click(within(ask).getByRole('button', { name: 'Cancel' }));
      expect(fetchMock.mock.calls.some(([u]) => u === '/api/system/restart')).toBe(false);

      await user.click(screen.getByRole('button', { name: 'Account menu' }));
      await user.click(screen.getByRole('menuitem', { name: 'Restart' }));
      await user.click(within(screen.getByRole('alertdialog', { name: 'Restart The Vault?' })).getByRole('button', { name: 'Restart' }));
      expect(await screen.findByText('Restarting…')).toBeInTheDocument();
      await act(() => vi.advanceTimersByTimeAsync(8000));
      expect(reload).not.toHaveBeenCalled();
      now = 'down';
      await act(() => vi.advanceTimersByTimeAsync(1600));
      expect(reload).not.toHaveBeenCalled();
      now = 'new';
      await act(() => vi.advanceTimersByTimeAsync(1600));
      expect(reload).toHaveBeenCalledTimes(1);
    } finally {
      vi.useRealTimers();
      vi.unstubAllGlobals();
    }
  });

  it('says so when a data reading is running', async () => {
    const { user } = await open(admin, {
      'POST /api/system/restart': () => reply(409, { detail: 'A data reading is running. Try again when it has finished.' }),
    });
    await user.click(screen.getByRole('menuitem', { name: 'Restart' }));
    await user.click(within(screen.getByRole('alertdialog', { name: 'Restart The Vault?' })).getByRole('button', { name: 'Restart' }));
    expect(await screen.findByText('A data reading is running. Try again when it has finished.')).toBeInTheDocument();
    expect(screen.queryByText('Restarting…')).not.toBeInTheDocument();
  });
});

describe('api', () => {
  it('turns server errors into readable messages', async () => {
    mockFetch({ 'GET /api/x': () => reply(403, { detail: 'Only admins can do that.' }) });
    await expect(api('/x')).rejects.toEqual(new ApiError(403, 'Only admins can do that.'));
    mockFetch({ 'GET /api/y': () => reply(422, { detail: [{ msg: 'bad' }] }) });
    await expect(api('/y')).rejects.toThrow('Please check what you typed.');
  });
});

describe('Your data', () => {
  const kid = { id: 2, username: 'kid', display_name: null, is_admin: false, must_change_password: false };

  it('offers the export file and a privacy page', async () => {
    mockFetch({ 'GET /api/auth/status': { setup_needed: false, user: kid } });
    renderApp('/account');
    const card = within(await screen.findByRole('region', { name: 'Your data' }));
    const link = card.getByRole('link', { name: 'Export my data' });
    expect(link).toHaveAttribute('href', '/api/me/export');
    expect(link).toHaveAttribute('download');
    await userEvent.setup().click(card.getByRole('link', { name: 'Your data' }));
    expect(await screen.findByRole('heading', { level: 1, name: 'Your data' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Who the server asks' })).toBeInTheDocument();
    expect(screen.getByText(/no ads, tracking or analytics/)).toBeInTheDocument();
  });

  it('deletes the profile only with the password, then signs out', async () => {
    let signedIn = true;
    const fetchMock = mockFetch({
      'GET /api/auth/status': () => reply(200, { setup_needed: false, user: signedIn ? kid : null }),
      'POST /api/me/delete': (init) => {
        if (JSON.parse(init.body).password !== 'my password') return reply(400, { detail: "That password isn't right." });
        signedIn = false;
        return reply(204, null);
      },
    });
    renderApp('/account');
    const user = userEvent.setup();
    const card = within(await screen.findByRole('region', { name: 'Your data' }));
    await user.click(card.getByRole('button', { name: 'Delete my profile' }));
    const dialog = within(screen.getByRole('alertdialog', { name: 'Delete your profile?' }));
    expect(dialog.getByText(/requests already sent to Requestarr/)).toBeInTheDocument();

    // No password: asked for one, nothing sent.
    await user.click(dialog.getByRole('button', { name: 'Delete my profile' }));
    expect(dialog.getByRole('alert')).toHaveTextContent('Type your password to delete your profile.');
    expect(fetchMock.mock.calls.some(([u]) => u === '/api/me/delete')).toBe(false);

    await user.type(dialog.getByLabelText('Your password'), 'wrong');
    await user.click(dialog.getByRole('button', { name: 'Delete my profile' }));
    expect(await dialog.findByText("That password isn't right.")).toBeInTheDocument();

    await user.clear(dialog.getByLabelText('Your password'));
    await user.type(dialog.getByLabelText('Your password'), 'my password');
    await user.click(dialog.getByRole('button', { name: 'Delete my profile' }));
    // Back to the sign-in screen.
    expect(await screen.findByLabelText('Password')).toBeInTheDocument();
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
  });
});
