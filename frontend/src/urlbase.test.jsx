import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import App from './App.jsx';
import { api } from './api.js';
import { siteBase, withBase } from './base.js';

// The Vault under a sub-path: the server writes <base href="/vault/">, and
// every API call and download link starts with it.

function setBase(href) {
  document.querySelectorAll('base').forEach((b) => b.remove());
  if (href === null) return;
  const tag = document.createElement('base');
  tag.setAttribute('href', href);
  document.head.prepend(tag);
}

function reply(status, body) {
  return Promise.resolve({ ok: status >= 200 && status < 300, status, json: () => Promise.resolve(body) });
}

const boss = { id: 1, username: 'Boss', display_name: null, role: 'admin', is_admin: true, is_active: true, must_change_password: false };
const backup = {
  name: 'vault-20261227-120000-manual.zip',
  kind: 'manual',
  size: 3500000,
  created_at: '2026-12-27T12:00:00+00:00',
  version: '0.9.0',
  schema: 4,
  counts: { profiles: 1, marks: 2, games: 3 },
};

beforeEach(() => {
  localStorage.clear();
  localStorage.setItem('vault-theme', 'dark');
});

afterEach(() => setBase(null));

describe('the site root', () => {
  it('is empty at the root and the sub-path under one', () => {
    setBase(null);
    expect(siteBase()).toBe('');
    setBase('/');
    expect(withBase('/api/auth/status')).toBe('/api/auth/status');
    setBase('/vault/');
    expect(siteBase()).toBe('/vault');
    expect(withBase('/openapi.json')).toBe('/vault/openapi.json');
    setBase('/apps/vault');
    expect(siteBase()).toBe('/apps/vault');
  });

  it('ignores a <base> that points at another site', () => {
    setBase('https://example.com/');
    expect(siteBase()).toBe('');
    setBase('//example.com/');
    expect(siteBase()).toBe('');
  });

  it('puts the sub-path in front of every API call', async () => {
    setBase('/vault/');
    const fetchMock = vi.fn(() => reply(200, { ok: true }));
    vi.stubGlobal('fetch', fetchMock);
    await api('/system/health');
    expect(fetchMock.mock.calls[0][0]).toBe('/vault/api/system/health');
  });

  it('draws the pages from API calls and links under the sub-path', async () => {
    setBase('/vault/');
    const routes = {
      'GET /vault/api/auth/status': { setup_needed: false, user: boss },
      'GET /vault/api/backups': {
        backups: [backup],
        daily: true,
        keep: 7,
        next_daily: null,
        problem: null,
        folder: '/data/backups',
        kinds: { manual: 'Made by hand' },
        warning: 'Backups contain your keys and password hashes: keep them private.',
      },
    };
    const fetchMock = vi.fn((url, init = {}) => {
      const body = routes[`${init.method || 'GET'} ${url}`];
      return body ? reply(200, body) : reply(404, { detail: `no mock for ${url}` });
    });
    vi.stubGlobal('fetch', fetchMock);
    render(
      <MemoryRouter initialEntries={['/settings/backups']}>
        <App />
      </MemoryRouter>,
    );
    const download = await screen.findByRole('link', { name: /download/i });
    expect(download).toHaveAttribute('href', `/vault/api/backups/${backup.name}`);
    expect(fetchMock.mock.calls.every(([url]) => url.startsWith('/vault/api/'))).toBe(true);
  });
});
