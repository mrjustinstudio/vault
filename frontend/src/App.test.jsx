import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor, within } from '@testing-library/react';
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

const admin = { id: 1, username: 'Boss', display_name: null, is_admin: true, must_change_password: false };

beforeEach(() => {
  localStorage.clear();
  localStorage.setItem('vault-theme', 'dark');
});

describe('App', () => {
  it('asks for the first admin when nothing is set up', async () => {
    mockFetch({ 'GET /api/auth/status': { setup_needed: true, user: null } });
    renderApp();
    expect(await screen.findByText('Make your admin profile')).toBeInTheDocument();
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
    const button = await screen.findByRole('button', { name: 'Make admin profile' });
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
    expect(screen.getByText('Profiles')).toBeInTheDocument();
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
    expect(screen.queryByText('Profiles')).not.toBeInTheDocument();
  });

  it('hides admin pages from users', async () => {
    mockFetch({ 'GET /api/auth/status': { setup_needed: false, user: { ...admin, is_admin: false } } });
    renderApp();
    await waitFor(() => expect(screen.getByText('My account')).toBeInTheDocument());
    expect(screen.queryByText('Profiles')).not.toBeInTheDocument();
    expect(screen.queryByText('Logs')).not.toBeInTheDocument();
    expect(screen.queryByText('Settings')).not.toBeInTheDocument();
  });

  it('sends users away from admin addresses', async () => {
    mockFetch({ 'GET /api/auth/status': { setup_needed: false, user: { ...admin, is_admin: false } } });
    renderApp('/users');
    expect(await screen.findByText('Welcome, Boss')).toBeInTheDocument();
  });

  it('switches between the dark and light themes and remembers it', async () => {
    mockFetch({ 'GET /api/auth/status': { setup_needed: false, user: admin } });
    renderApp();
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Switch to the light theme' }));
    expect(document.documentElement.dataset.theme).toBe('light');
    expect(localStorage.getItem('vault-theme')).toBe('light');
    await user.click(screen.getByRole('button', { name: 'Switch to the dark theme' }));
    expect(document.documentElement.dataset.theme).toBe('dark');
    expect(localStorage.getItem('vault-theme')).toBe('dark');
  });

  it('has a More page for phones that lists the admin pages and signs out', async () => {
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
    for (const name of ['My games', 'My account', 'Profiles', 'Settings', 'Logs']) {
      expect(within(main).getByRole('link', { name })).toBeInTheDocument();
    }
    const user = userEvent.setup();
    await user.click(within(main).getByRole('button', { name: 'Sign out' }));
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
    for (const name of ['Home', 'Timeline', 'Consoles', 'Search', 'My games', 'Profiles', 'Settings', 'Logs', 'My account']) {
      expect(within(menu).getByRole('link', { name })).toBeInTheDocument();
    }

    await user.keyboard('{Escape}');
    expect(screen.queryByRole('dialog', { name: 'Menu' })).not.toBeInTheDocument();
    expect(open).toHaveAttribute('aria-expanded', 'false');
    expect(open).toHaveFocus();
    expect(document.body.style.overflow).toBe('');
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
    expect(screen.queryByRole('dialog', { name: 'Menu' })).not.toBeInTheDocument();
    expect(await screen.findByRole('heading', { name: 'Change my password' })).toBeInTheDocument();
  });

  it('keeps focus inside the open menu', async () => {
    signedIn();
    renderApp();
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Open menu' }));
    const menu = screen.getByRole('dialog', { name: 'Menu' });
    const close = within(menu).getByRole('button', { name: 'Close menu' });
    const signOut = within(menu).getByRole('button', { name: 'Sign out' });
    expect(close).toHaveFocus();
    await user.tab({ shift: true });
    expect(signOut).toHaveFocus();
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

describe('api', () => {
  it('turns server errors into readable messages', async () => {
    mockFetch({ 'GET /api/x': () => reply(403, { detail: 'Only admins can do that.' }) });
    await expect(api('/x')).rejects.toEqual(new ApiError(403, 'Only admins can do that.'));
    mockFetch({ 'GET /api/y': () => reply(422, { detail: [{ msg: 'bad' }] }) });
    await expect(api('/y')).rejects.toThrow('Please check what you typed.');
  });
});
