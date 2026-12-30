import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import App from './App.jsx';

// System > Status, Tasks, Backup and Updates, Settings > API, and the admins'
// new-version line.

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

const boss = { id: 1, username: 'Boss', display_name: null, role: 'admin', is_admin: true, is_active: true, must_change_password: false };
const signedIn = { 'GET /api/auth/status': { setup_needed: false, user: boss } };

const backup = {
  name: 'vault-20261227-120000-manual.zip',
  kind: 'manual',
  size: 3500000,
  created_at: '2026-12-27T12:00:00+00:00',
  version: '0.9.0',
  schema: 2,
  counts: { profiles: 2, marks: 40, games: 41225 },
};
const listing = (backups) => ({
  backups,
  daily: true,
  keep: 7,
  next_daily: '2026-12-28T12:00:00+00:00',
  problem: null,
  folder: '/data/backups',
  kinds: {
    scheduled: 'Daily',
    manual: 'Made by hand',
    'before-restore': 'Before a restore',
    'before-upgrade': 'Before an upgrade',
    uploaded: 'Uploaded',
  },
  warning: 'Backups contain your keys and password hashes: keep them private.',
});

beforeEach(() => {
  localStorage.clear();
  localStorage.setItem('vault-theme', 'dark');
});

describe('Backups', () => {
  it('shows a backup from before an upgrade by its schema when 0.9.0 made the data', async () => {
    const before = { ...backup, name: 'vault-20261229-090000-before-upgrade.zip', kind: 'before-upgrade', version: null, schema: 0 };
    mockFetch({ ...signedIn, 'GET /api/backups': () => reply(200, listing([before])) });
    renderAt('/settings/backups');
    const row = within(await screen.findByRole('list', { name: 'Backups, newest first' })).getByRole('listitem');
    expect(within(row).getByText('Before an upgrade')).toBeInTheDocument();
    expect(within(row).getByText('Database schema 0')).toBeInTheDocument();
    expect(within(row).queryByText(/The Vault null/)).not.toBeInTheDocument();
  });

  it('makes a backup, says to keep it private, and offers download', async () => {
    let list = [];
    const fetchMock = mockFetch({
      ...signedIn,
      'GET /api/backups': () => reply(200, listing(list)),
      'POST /api/backups': () => {
        list = [backup];
        return reply(201, backup);
      },
    });
    renderAt('/settings/backups');
    expect(await screen.findByText(/No backups yet/)).toBeInTheDocument();
    expect(screen.getByText(/They contain your keys and password hashes/)).toBeInTheDocument();
    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: 'Back up now' }));
    expect(await screen.findByText('Backup made: 3.3 MB.')).toBeInTheDocument();
    const row = within(screen.getByRole('list', { name: 'Backups, newest first' })).getByRole('listitem');
    expect(within(row).getByText('Made by hand')).toBeInTheDocument();
    expect(within(row).getByText('The Vault 0.9.0')).toBeInTheDocument();
    expect(within(row).getByRole('link', { name: 'Download' })).toHaveAttribute('href', `/api/backups/${backup.name}`);
    expect(fetchMock).toHaveBeenCalledWith('/api/backups', expect.objectContaining({ method: 'POST' }));
  });

  it('asks before restoring, then restores', async () => {
    const fetchMock = mockFetch({
      ...signedIn,
      'GET /api/backups': listing([backup]),
      [`POST /api/backups/${backup.name}/restore`]: () =>
        reply(200, { restored: backup, backup_first: { ...backup, kind: 'before-restore' }, reading_again: ['games'] }),
    });
    renderAt('/settings/backups');
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Restore…' }));
    const ask = screen.getByRole('group', { name: /Restore the backup from/ });
    expect(within(ask).getByText(/first makes a backup of how everything is now/)).toBeInTheDocument();
    await user.click(within(ask).getByRole('button', { name: 'Restore this backup' }));
    expect(await screen.findByText(/reading the game lists and IGDB again/)).toBeInTheDocument();
    const call = fetchMock.mock.calls.find(([u]) => u === `/api/backups/${backup.name}/restore`);
    expect(JSON.parse(call[1].body)).toEqual({ confirm: true });
    expect(screen.getByRole('button', { name: 'Reload The Vault' })).toBeInTheDocument();
  });

  it('checks an uploaded file, then asks to restore it', async () => {
    const uploaded = { ...backup, name: 'vault-20261227-130000-uploaded.zip', kind: 'uploaded' };
    let list = [backup];
    const fetchMock = mockFetch({
      ...signedIn,
      'GET /api/backups': () => reply(200, listing(list)),
      'POST /api/backups/upload': () => {
        list = [uploaded, backup];
        return reply(201, uploaded);
      },
    });
    renderAt('/settings/backups');
    const user = userEvent.setup();
    const file = new File(['zip'], 'vault-backup.zip', { type: 'application/zip' });
    await user.upload(await screen.findByLabelText('Restore from a file…'), file);
    expect(await screen.findByRole('group', { name: /Restore the backup from/ })).toBeInTheDocument();
    const call = fetchMock.mock.calls.find(([u]) => u === '/api/backups/upload');
    expect(call[1].body).toBe(file);
  });

  it('deletes only after a second press, and saves the daily setting', async () => {
    const fetchMock = mockFetch({
      ...signedIn,
      'GET /api/backups': listing([backup]),
      [`DELETE /api/backups/${backup.name}`]: () => reply(204, null),
      'PUT /api/settings': (init) => reply(200, JSON.parse(init.body)),
    });
    renderAt('/settings/backups');
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Delete…' }));
    const ask = screen.getByRole('alertdialog', { name: 'Delete this backup?' });
    expect(ask).toHaveTextContent('deleted from the server for good');
    await user.click(within(ask).getByRole('button', { name: 'Delete backup' }));
    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(`/api/backups/${backup.name}`, expect.objectContaining({ method: 'DELETE' })),
    );
    const keep = screen.getByLabelText('How many daily backups to keep');
    await user.clear(keep);
    await user.type(keep, '14');
    await user.click(screen.getByLabelText('Make a backup every day'));
    await user.click(screen.getByRole('button', { name: 'Save changes' }));
    const put = fetchMock.mock.calls.find(([u, i]) => u === '/api/settings' && i.method === 'PUT');
    expect(JSON.parse(put[1].body)).toEqual({ backup_daily: 'off', backup_keep: 14 });
  });
});

const overview = (extra = {}) => ({
  version: '0.9.0',
  schema: 2,
  started_at: '2026-12-27T10:00:00+00:00',
  update: { enabled: true, current: '0.9.0', latest: null, available: false, checked_at: null, problem: null },
  sizes: { database: 40000000, pictures: 16000000, igdb_pictures: 200000000, backups: 7000000 },
  last_backup: backup,
  next_daily_backup: '2026-12-28T12:00:00+00:00',
  data: [
    { source: 'reference', title: 'Consoles, companies and series (Wikipedia and Wikidata)', rule: 'Every week', configured: true, running: false, last_ok_at: '2026-12-27T04:00:00+00:00', last_try: { at: '2026-12-27T04:00:00+00:00', ok: true, error: null }, next_at: '2027-01-03T04:00:00+00:00' },
    { source: 'library', title: "Arcadarr's library", rule: 'Every hour', configured: false, running: false, last_ok_at: null, last_try: null, next_at: null },
  ],
  checks: [
    { name: 'Database', ok: true, detail: 'Readable and writable.' },
    { name: 'Backups', ok: false, detail: 'The newest backup is 3 days old.' },
  ],
  ok: false,
  ...extra,
});

describe('Status', () => {
  it('shows the checks that need a look, with a way to fix each, and About', async () => {
    mockFetch({ ...signedIn, 'GET /api/system/overview': overview() });
    renderAt('/settings/status');
    // The old address goes on to System > Status.
    expect(await screen.findByText('1 check needs a look.')).toBeInTheDocument();
    expect(screen.getByRole('navigation', { name: 'System sections' })).toBeInTheDocument();
    expect(screen.getByText('The newest backup is 3 days old.')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Open Backup' })).toHaveAttribute('href', '/system/backup');
    expect(screen.getByText('The Vault 0.9.0 (database schema 2)')).toBeInTheDocument();
    expect(screen.getByText('191 MB')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Report a problem' })).toHaveAttribute('href', 'https://github.com/mrjustinstudio/vault/issues');
    expect(screen.getByRole('link', { name: 'thevaultdb.app' })).toHaveAttribute('href', 'https://thevaultdb.app');
  });

  it('copies the diagnostics and shows what was copied', async () => {
    const report = 'The Vault diagnostics\nVersion: 0.9.0\n';
    mockFetch({ ...signedIn, 'GET /api/system/overview': overview(), 'GET /api/system/diagnostics': { text: report } });
    renderAt('/system/status');
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Copy diagnostics' }));
    expect(await screen.findByText('Copied. Paste it into your problem report.')).toBeInTheDocument();
    expect(await navigator.clipboard.readText()).toBe(report);
    expect(screen.getByLabelText('Diagnostics')).toHaveValue(report);
  });

  it('shows the diagnostics to copy by hand when the browser won’t copy', async () => {
    mockFetch({ ...signedIn, 'GET /api/system/overview': overview(), 'GET /api/system/diagnostics': { text: 'Report' } });
    renderAt('/system/status');
    const user = userEvent.setup();
    vi.spyOn(navigator.clipboard, 'writeText').mockRejectedValue(new Error('Not allowed'));
    await user.click(await screen.findByRole('button', { name: 'Copy diagnostics' }));
    expect(await screen.findByText(/didn’t let The Vault copy it/)).toBeInTheDocument();
    const box = screen.getByLabelText('Diagnostics');
    expect(box).toHaveValue('Report');
    expect(box).toHaveFocus();
  });
});

describe('Tasks', () => {
  it('lists every job with how often, last and next run, and Run now or Set up', async () => {
    const fetchMock = mockFetch({
      ...signedIn,
      'GET /api/system/overview': overview(),
      'POST /api/system/update/check': { enabled: true, available: false },
    });
    renderAt('/system/tasks');
    const table = await screen.findByRole('table');
    expect(within(table).getByRole('rowheader', { name: 'Check for new versions' })).toBeInTheDocument();
    expect(within(table).getByRole('rowheader', { name: 'Daily backup' })).toBeInTheDocument();
    expect(within(table).getAllByText('Not set up').length).toBeGreaterThan(0);
    expect(within(table).getAllByRole('link', { name: /^Set up / }).length).toBeGreaterThan(0);
    const user = userEvent.setup();
    await user.click(within(table).getByRole('button', { name: 'Run Check for new versions now' }));
    expect(fetchMock.mock.calls.some(([u, i]) => u === '/api/system/update/check' && i.method === 'POST')).toBe(true);
    expect(await screen.findByText('Checked for new versions.')).toBeInTheDocument();
  });
});

describe('Updates', () => {
  const release = (version, extra = {}) => ({
    version,
    name: `The Vault ${version}`,
    url: `https://github.com/mrjustinstudio/vault/releases/tag/${version}`,
    published_at: '2027-01-02T03:04:05Z',
    notes: '## Added\n- A **poster** grid.\n- [Links](https://example.com) show as words.\n\n<script>alert(1)</script>',
    running: false,
    newer: false,
    ...extra,
  });

  it('lists every version with its notes, marks this one, and says how to install', async () => {
    mockFetch({
      ...signedIn,
      'GET /api/system/updates': {
        enabled: true,
        current: '0.9.0',
        available: true,
        latest: { version: 'v1.0.0' },
        checked_at: null,
        problem: null,
        releases: [release('v1.0.0', { newer: true }), release('v0.9.0', { running: true })],
      },
    });
    renderAt('/system/updates');
    expect(await screen.findByText('The Vault 1.0.0 is out.')).toBeInTheDocument();
    expect(screen.getByText("You're on this one")).toBeInTheDocument();
    expect(screen.getByText('New')).toBeInTheDocument();
    expect(screen.getAllByRole('heading', { name: 'Added' })).toHaveLength(2);
    expect(screen.getAllByText('poster')[0].tagName).toBe('STRONG');
    expect(screen.getAllByText('show as words.', { exact: false })[0]).toBeInTheDocument();
    // Nothing in the notes becomes HTML.
    expect(document.querySelector('script')).toBeNull();
    expect(screen.getAllByText('<script>alert(1)</script>')).toHaveLength(2);
    expect(screen.getByRole('link', { name: 'updating guide' })).toHaveAttribute('href', 'https://wiki.mrjustin.studio/vault/backups-and-updates');
  });

  it('turns the check off', async () => {
    const fetchMock = mockFetch({
      ...signedIn,
      'GET /api/system/updates': { enabled: true, current: '0.9.0', available: false, latest: null, checked_at: null, problem: null, releases: [] },
      'PUT /api/settings': (init) => reply(200, JSON.parse(init.body)),
    });
    renderAt('/system/updates');
    expect(await screen.findByText(/This is the newest version/)).toBeInTheDocument();
    const user = userEvent.setup();
    await user.click(screen.getByLabelText('Check GitHub once a day for a new version'));
    const put = fetchMock.mock.calls.find(([u, i]) => u === '/api/settings' && i.method === 'PUT');
    expect(JSON.parse(put[1].body)).toEqual({ update_check: 'off' });
  });
});

describe('New version line', () => {
  it('tells admins about a newer release, links What\'s new, until hidden', async () => {
    const latest = { version: 'v1.0.0', name: 'The Vault v1.0.0', url: 'https://github.com/mrjustinstudio/vault/releases/tag/v1.0.0' };
    mockFetch({ ...signedIn, 'GET /api/system/update': { enabled: true, current: '0.9.0', latest, available: true } });
    renderAt('/');
    expect(await screen.findByText(/The Vault v1.0.0 is out/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: "What's new" })).toHaveAttribute('href', '/system/updates');
    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: 'Hide' }));
    expect(screen.queryByText(/The Vault v1.0.0 is out/)).not.toBeInTheDocument();
    expect(localStorage.getItem('vault-update-dismissed')).toBe('v1.0.0');
  });
});

describe('API keys', () => {
  it('makes a key, shows it once, and revokes after a second press', async () => {
    let keys = [];
    const made = { id: 3, name: 'Dashboard', prefix: 'vault_AbCd', made_by: 'Boss', created_at: '2026-12-27T12:00:00+00:00', last_used_at: null };
    const fetchMock = mockFetch({
      ...signedIn,
      'GET /api/api-keys': () => reply(200, { keys, header: 'X-Api-Key' }),
      'POST /api/api-keys': () => {
        keys = [made];
        return reply(201, { ...made, key: 'vault_AbCdEfGh' });
      },
      'DELETE /api/api-keys/3': () => {
        keys = [];
        return reply(204, null);
      },
    });
    renderAt('/settings/api');
    expect(await screen.findByText(/No keys yet\./)).toBeInTheDocument();
    const user = userEvent.setup();
    await user.type(screen.getByLabelText('What will use it'), 'Dashboard');
    await user.click(screen.getByRole('button', { name: 'Make a key' }));
    expect(await screen.findByLabelText('The new key')).toHaveValue('vault_AbCdEfGh');
    expect(screen.getByText(/only time The Vault shows it/)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Done' }));
    expect(screen.queryByLabelText('The new key')).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Revoke…' }));
    await user.click(within(screen.getByRole('alertdialog', { name: 'Revoke this key?' })).getByRole('button', { name: 'Revoke key' }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith('/api/api-keys/3', expect.objectContaining({ method: 'DELETE' })));
    expect(await screen.findByText(/No keys yet\./)).toBeInTheDocument();
  });
});
