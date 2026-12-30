import { describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import App from './App.jsx';
import { headingSkips } from './headings.testutil.js';

// My account: where you're signed in, signing one place out, and signing
// out everywhere.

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
const now = new Date().toISOString();
const places = [
  { id: 7, kind: 'web', label: 'Safari · iPhone', created_at: now, last_seen_at: now, current: false },
  { id: 5, kind: 'web', label: 'Firefox · Windows', created_at: now, last_seen_at: now, current: true },
  { id: 3, kind: 'phone', label: '', created_at: now, last_seen_at: now, current: false },
];

describe('Where you’re signed in', () => {
  it('lists each place, marks this one, and signs one place out', async () => {
    let left = places;
    const fetchMock = mockFetch({
      'GET /api/auth/status': { setup_needed: false, user: kid },
      'GET /api/auth/sign-ins': () => reply(200, { sign_ins: left }),
      'DELETE /api/auth/sign-ins/7': () => {
        left = places.filter((p) => p.id !== 7);
        return reply(204, null);
      },
    });
    renderAt('/account');
    const user = userEvent.setup();
    const section = await screen.findByRole('region', { name: 'Where you’re signed in' });
    const items = await within(section).findAllByRole('listitem');
    expect(items).toHaveLength(3);
    expect(headingSkips()).toEqual([]);
    expect(items[1]).toHaveTextContent('Firefox · Windows');
    expect(within(items[1]).getByText('This one')).toBeInTheDocument();
    expect(items[2]).toHaveTextContent('A phone');
    expect(items[0]).toHaveTextContent('Signed in just now · last used just now');

    await user.click(within(section).getByRole('button', { name: 'Sign out Safari · iPhone' }));
    await waitFor(() => expect(within(section).getAllByRole('listitem')).toHaveLength(2));
    expect(fetchMock.mock.calls.some(([u, i]) => u === '/api/auth/sign-ins/7' && i.method === 'DELETE')).toBe(true);
  });

  it('asks before signing out everywhere', async () => {
    const fetchMock = mockFetch({
      'GET /api/auth/status': { setup_needed: false, user: kid },
      'GET /api/auth/sign-ins': { sign_ins: places },
      'POST /api/auth/logout-everywhere': { ok: true },
    });
    renderAt('/account');
    const user = userEvent.setup();
    const section = await screen.findByRole('region', { name: 'Where you’re signed in' });
    await user.click(within(section).getByRole('button', { name: 'Sign out everywhere' }));
    expect(fetchMock.mock.calls.some(([u]) => u === '/api/auth/logout-everywhere')).toBe(false);
    const dialog = await screen.findByRole('alertdialog', { name: 'Sign out everywhere?' });
    expect(dialog).toHaveTextContent('Your password stays the same.');
    await user.click(within(dialog).getByRole('button', { name: 'Sign out everywhere' }));
    await waitFor(() => expect(fetchMock.mock.calls.some(([u, i]) => u === '/api/auth/logout-everywhere' && i.method === 'POST')).toBe(true));
  });
});
