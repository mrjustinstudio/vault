import { beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import App from './App.jsx';
import { headingSkips } from './headings.testutil.js';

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

const kid = { id: 2, username: 'kid', display_name: null, role: 'user', is_admin: false, is_active: true, must_change_password: false };
const signedIn = { 'GET /api/auth/status': { setup_needed: false, user: kid } };

const nesCard = {
  slug: 'nes', name: 'Nintendo Entertainment System', short_name: 'NES', kind: 'home', generation: 3,
  maker: 'Nintendo', released: '1983-07-15', start: 1983, end: 2003, end_status: 'ended', picture: '/api/pictures/3',
};
const gbCard = {
  slug: 'gb', name: 'Game Boy', short_name: 'GB', kind: 'handheld', generation: 4,
  maker: 'Nintendo', released: '1989', start: 1989, end: 1995, end_status: 'unknown', picture: null,
};
const ps5Card = {
  slug: 'ps5', name: 'PlayStation 5', short_name: 'PS5', kind: 'home', generation: 9,
  maker: 'Sony', released: '2020-11-12', start: 2020, end: 2026, end_status: 'on_sale', picture: null,
};
const mdCard = {
  slug: 'md', name: 'Mega Drive / Genesis', short_name: 'Genesis', kind: 'home', generation: 4,
  maker: 'Sega', released: null, start: null, end: null, end_status: null, picture: null,
};
const consoles = { consoles: [nesCard, gbCard, mdCard, ps5Card], first_year: 1983, last_year: 2026 };

beforeEach(() => {
  localStorage.clear();
  localStorage.setItem('vault-theme', 'dark');
});

describe('Timeline', () => {
  it('draws each console from launch to its end, and zooms', async () => {
    mockFetch({ ...signedIn, 'GET /api/consoles': consoles });
    renderAt('/timeline');
    const wide = await screen.findByRole('region', { name: 'Timeline, left to right' });
    const nes = within(wide).getByRole('link', { name: 'Nintendo Entertainment System, 1983 to 2003' });
    expect(nes).toHaveAttribute('href', '/consoles/nes');
    expect(nes.style.width).toBe('504px'); // 21 years at 24 px
    const gb = within(wide).getByRole('link', { name: 'Game Boy, 1989, end not known' });
    expect(gb.className).toContain('fade-end');
    expect(within(wide).getByRole('link', { name: 'PlayStation 5, 2020 to now' })).toBeInTheDocument();
    expect(within(wide).getByText('3rd generation')).toBeInTheDocument();

    const user = userEvent.setup();
    await user.click(within(wide).getByRole('button', { name: 'Zoom in' }));
    expect(nes.style.width).toBe('756px');

    const phone = screen.getByRole('region', { name: 'Timeline, by year' });
    expect(within(phone).getByRole('link', { name: '1985' })).toHaveAttribute('href', '/years/1985');
    expect(within(phone).getByRole('link', { name: 'Nintendo Entertainment System' })).toHaveAttribute('href', '/consoles/nes');
    expect(within(phone).getByRole('link', { name: 'NES ends' })).toBeInTheDocument();
    expect(within(phone).queryByRole('link', { name: 'GB ends' })).not.toBeInTheDocument();

    // Every console name on the phone view is a 44px tap target (.tap).
    for (const link of within(phone).getAllByRole('link')) expect(link.className).toContain('tap');

    const noDate = screen.getByRole('region', { name: 'No launch date yet' });
    const md = within(within(noDate).getByRole('list')).getByRole('link', { name: 'Mega Drive / Genesis' });
    expect(md).toHaveAttribute('href', '/consoles/md');
    expect(md.className).toContain('tap');
  });

  it('says in grey when nothing is loaded yet, and admins get the button to load it', async () => {
    const empty = { consoles: [], first_year: null, last_year: 2026 };
    mockFetch({ ...signedIn, 'GET /api/consoles': empty });
    const { unmount } = renderAt('/timeline');
    const note = await screen.findByRole('note');
    expect(note).toHaveTextContent(/isn.t loaded yet\. An admin loads it from Settings\./);
    expect(note.className).toContain('text-muted');
    expect(note.className).not.toContain('text-danger');
    expect(within(note).queryByRole('link')).not.toBeInTheDocument();
    unmount();

    mockFetch({ 'GET /api/auth/status': { setup_needed: false, user: { ...kid, role: 'admin', is_admin: true } }, 'GET /api/consoles': empty });
    renderAt('/consoles');
    const adminNote = await screen.findByRole('note');
    expect(within(adminNote).getByRole('link', { name: 'Load game data' })).toHaveAttribute('href', '/settings/data');
  });

  it('shows pulsing placeholders while loading, then an error card with Try again', async () => {
    let fail = true;
    let answer;
    const held = new Promise((resolve) => {
      answer = resolve;
    });
    mockFetch({
      ...signedIn,
      'GET /api/consoles': () => (fail ? held.then(() => reply(500, null)) : reply(200, { consoles: [nesCard], first_year: 1983, last_year: 2026 })),
    });
    renderAt('/consoles');
    await waitFor(() => expect(screen.getByRole('status', { name: 'Loading' })).toBeInTheDocument());
    expect(screen.getByRole('status', { name: 'Loading' }).querySelector('.motion-safe\\:animate-pulse')).not.toBeNull();
    answer();
    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('Something went wrong on the server. Try again in a moment.');
    expect(within(alert).getByText('Show details')).toBeInTheDocument();
    fail = false;
    await userEvent.setup().click(within(alert).getByRole('button', { name: 'Try again' }));
    expect(await screen.findByRole('link', { name: /Nintendo Entertainment System/ })).toBeInTheDocument();
  });

  it('treats a proxy\'s 502 as the server being away, and reads again when it is back', async () => {
    let down = true;
    const fn = vi.fn((url) => {
      if (url === '/api/auth/status') return reply(200, signedIn['GET /api/auth/status']);
      if (down) return reply(502, null);
      if (url === '/api/system/health') return reply(200, { ok: true });
      return reply(200, { consoles: [nesCard], first_year: 1983, last_year: 2026 });
    });
    vi.stubGlobal('fetch', fn);
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      renderAt('/consoles');
      expect(await screen.findByText(/Can.t reach The Vault\. Retrying/)).toBeInTheDocument();
      down = false;
      await vi.advanceTimersByTimeAsync(5000);
      expect(await screen.findByRole('link', { name: /Nintendo Entertainment System/ })).toBeInTheDocument();
      expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });

  it('shows a banner when the server can\'t be reached, and reads again when it is back', async () => {
    let down = true;
    const fn = vi.fn((url) => {
      if (url === '/api/auth/status') return reply(200, signedIn['GET /api/auth/status']);
      if (down) return Promise.reject(new TypeError('Failed to fetch'));
      if (url === '/api/system/health') return reply(200, { ok: true });
      return reply(200, { consoles: [nesCard], first_year: 1983, last_year: 2026 });
    });
    vi.stubGlobal('fetch', fn);
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      renderAt('/consoles');
      expect(await screen.findByText(/Can.t reach The Vault\. Retrying/)).toBeInTheDocument();
      expect(screen.getByText(/Can.t reach The Vault.s server/)).toBeInTheDocument();
      down = false;
      await vi.advanceTimersByTimeAsync(5000);
      expect(await screen.findByRole('link', { name: /Nintendo Entertainment System/ })).toBeInTheDocument();
      expect(screen.queryByText(/Retrying/)).not.toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });

  it('is in the phone menu', async () => {
    mockFetch(signedIn);
    renderAt('/');
    await userEvent.setup().click(await screen.findByRole('button', { name: 'Open menu' }));
    const menu = screen.getByRole('navigation', { name: 'Pages' });
    expect(within(menu).getByRole('link', { name: 'Timeline' })).toHaveAttribute('href', '/timeline');
    expect(within(menu).getByRole('link', { name: 'Consoles' })).toHaveAttribute('href', '/consoles');
  });
});

describe('Consoles', () => {
  it('lists every console by generation', async () => {
    mockFetch({ ...signedIn, 'GET /api/consoles': consoles });
    renderAt('/consoles');
    const third = await screen.findByRole('region', { name: '3rd generation' });
    expect(within(third).getByRole('link', { name: /Nintendo Entertainment System/ })).toHaveAttribute('href', '/consoles/nes');
    const fourth = screen.getByRole('region', { name: '4th generation' });
    expect(within(fourth).getByText('Nintendo · Handheld · 1989, end not known')).toBeInTheDocument();
    expect(within(fourth).getByText('Sega · Home console · Launch date not known')).toBeInTheDocument();
  });
});

describe('Console page', () => {
  const nes = {
    slug: 'nes', name: 'Nintendo Entertainment System', short_name: 'NES', kind: 'home', generation: 3,
    media: 'Cartridge', maker: { name: 'Nintendo', slug: 'nintendo' }, released: '1983-07-15',
    releases: [
      { region: 'na', name: 'North America', date: '1985-10-18' },
      { region: 'eu', name: 'Europe', date: '1986-09' },
      { region: 'jp', name: 'Japan', date: '1983-07-15' },
    ],
    discontinued: '2003-09-25', end_status: 'ended', units_sold: 61910000,
    intro: 'The Nintendo Entertainment System is an 8-bit home console.',
    wikipedia_url: 'https://en.wikipedia.org/wiki/Nintendo_Entertainment_System',
    picture: { url: '/api/pictures/3', artist: 'Evan-Amos', license: 'Public domain', license_url: null, page_url: 'https://commons.wikimedia.org/wiki/File:NES.jpg' },
    before: null,
    after: { slug: 'snes', name: 'Super Nintendo Entertainment System', short_name: 'SNES' },
    same_maker: [{ slug: 'gb', name: 'Game Boy', short_name: 'GB' }],
  };

  it('shows the facts, photo credit and history', async () => {
    mockFetch({ ...signedIn, 'GET /api/consoles/nes': nes });
    renderAt('/consoles/nes');
    expect(await screen.findByRole('heading', { name: 'Nintendo Entertainment System' })).toBeInTheDocument();
    expect(screen.getByText('3rd generation · Home console')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Nintendo' })).toHaveAttribute('href', '/companies/nintendo');
    expect(screen.getByText('Launched in North America')).toBeInTheDocument();
    expect(screen.getByText('Oct 18, 1985')).toBeInTheDocument();
    expect(screen.getByText('Sep 1986')).toBeInTheDocument();
    expect(screen.getByText('Sep 25, 2003')).toBeInTheDocument();
    expect(screen.getByText('61.9 million')).toBeInTheDocument();
    expect(screen.getByText('Cartridge')).toBeInTheDocument();
    expect(screen.getByAltText('The Nintendo Entertainment System')).toHaveAttribute('src', '/api/pictures/3');
    expect(screen.getByText(/Evan-Amos · Public domain/)).toBeInTheDocument();
    expect(screen.getByText(/8-bit home console/)).toBeInTheDocument();
    const wiki = screen.getByRole('link', { name: 'Wikipedia' });
    expect(wiki).toHaveAttribute('href', nes.wikipedia_url);
    expect(wiki).toHaveAttribute('rel', 'noopener noreferrer');
    expect(screen.getByRole('link', { name: 'CC BY-SA 4.0' })).toHaveAttribute(
      'href', 'https://creativecommons.org/licenses/by-sa/4.0/',
    );
    expect(screen.getByRole('link', { name: 'Came after: Super Nintendo Entertainment System' })).toHaveAttribute('href', '/consoles/snes');
    expect(screen.queryByText(/Came before/)).not.toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Game Boy' })).toHaveAttribute('href', '/consoles/gb');
  });

  it('says where a console was never sold, and offers launch games only with a day', async () => {
    const ws = {
      ...nes, slug: 'ws', name: 'WonderSwan', releases: [{ region: 'jp', name: 'Japan', date: '1999-03-04' }],
      not_sold: [{ region: 'na', name: 'North America' }, { region: 'eu', name: 'Europe' }],
      launch_day: false, games: { all: 5, na: 0, eu: 0, jp: 5, unlicensed: 0 },
    };
    mockFetch({ ...signedIn, 'GET /api/consoles/ws': ws, 'GET /api/consoles/ws/games?region=all': { console: ws, total: 0, offset: 0, limit: 100, letters: {}, counts: ws.games, games: [] } });
    renderAt('/consoles/ws');
    expect(await screen.findByText('Launched in Europe')).toBeInTheDocument();
    expect(screen.getAllByText('Never sold there')).toHaveLength(2);
    expect(screen.getByRole('link', { name: 'Best games' })).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Launch games' })).not.toBeInTheDocument();
  });

  it('keeps the first launch year when the only regional fact is never sold', async () => {
    const a5200 = {
      ...nes, slug: 'a5200', name: 'Atari 5200', released: '1982', releases: [],
      not_sold: [{ region: 'eu', name: 'Europe' }], launch_day: false,
    };
    mockFetch({ ...signedIn, 'GET /api/consoles/a5200': a5200 });
    renderAt('/consoles/a5200');
    expect(await screen.findByText('First launched')).toBeInTheDocument();
    expect(screen.getByText('Never sold there')).toBeInTheDocument();
  });

  it('links a photo credit to its license', async () => {
    const picture = { ...nes.picture, license: 'CC BY-SA 3.0', license_url: 'https://creativecommons.org/licenses/by-sa/3.0' };
    mockFetch({ ...signedIn, 'GET /api/consoles/nes': { ...nes, picture } });
    renderAt('/consoles/nes');
    expect(await screen.findByRole('link', { name: 'CC BY-SA 3.0' })).toHaveAttribute('href', picture.license_url);
    expect(screen.getByText(/Evan-Amos ·/)).toBeInTheDocument();
  });

  it('never makes a link of anything but a web address', async () => {
    const picture = { ...nes.picture, license: 'Odd license', license_url: 'javascript:alert(1)' };
    mockFetch({ ...signedIn, 'GET /api/consoles/nes': { ...nes, picture } });
    renderAt('/consoles/nes');
    expect(await screen.findByText('Odd license')).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Odd license' })).not.toBeInTheDocument();
  });

  it('copes with a console that has few facts', async () => {
    const md = {
      ...nes, slug: 'md', name: 'Mega Drive / Genesis', short_name: 'Genesis', generation: 4,
      maker: { name: 'Sega', slug: null }, released: null, releases: [], discontinued: null, end_status: null,
      units_sold: null, intro: null, wikipedia_url: null, picture: null, after: null, same_maker: [],
    };
    mockFetch({ ...signedIn, 'GET /api/consoles/md': md });
    renderAt('/consoles/md');
    expect(await screen.findByText('First launched')).toBeInTheDocument();
    expect(screen.getAllByText('Not known')).toHaveLength(2);
    expect(screen.queryByRole('link', { name: 'Sega' })).not.toBeInTheDocument();
    expect(screen.queryByText('History')).not.toBeInTheDocument();
  });

  it('says when there is no such console', async () => {
    mockFetch({ ...signedIn, 'GET /api/consoles/nope': () => reply(404, { detail: 'No such console.' }) });
    renderAt('/consoles/nope');
    expect(await screen.findByRole('heading', { name: 'Console not found' })).toBeInTheDocument();
  });
});

describe('Console game list', () => {
  const nesPage = {
    slug: 'nes', name: 'Nintendo Entertainment System', short_name: 'NES', kind: 'home', generation: 3,
    media: 'Cartridge', maker: { name: 'Nintendo', slug: 'nintendo' }, released: '1983-07-15', releases: [],
    discontinued: null, end_status: 'ended', units_sold: null, intro: null, wikipedia_url: null, picture: null,
    before: null, after: null, same_maker: [],
    games: { all: 3, na: 3, eu: 2, jp: 2, unlicensed: 1 },
  };
  const mega = { slug: 'mega-man', title: 'Mega Man', regions: ['na', 'eu', 'jp'], unlicensed: false, versions: 3 };
  const zelda = { slug: 'the-legend-of-zelda', title: 'The Legend of Zelda', regions: ['na', 'jp'], unlicensed: false, versions: 2 };
  const smb = { slug: 'super-mario-bros', title: 'Super Mario Bros.', regions: ['na', 'eu', 'jp'], unlicensed: false, versions: 2 };
  const tetris = { slug: 'tetris', title: 'Tetris', regions: ['na'], unlicensed: true, versions: 1 };
  const page = (games, total, letters, extra = {}) => ({
    console: { slug: 'nes', name: 'Nintendo Entertainment System', short_name: 'NES' },
    total, offset: 0, limit: 100, letters, counts: nesPage.games, games, ...extra,
  });
  const letters = { L: 1, M: 1, S: 1 };

  it('pages through a console\'s games by region, letter and search', async () => {
    const fetchMock = mockFetch({
      ...signedIn,
      'GET /api/consoles/nes': nesPage,
      'GET /api/consoles/nes/games?region=all': page([zelda, mega], 3, letters),
      'GET /api/consoles/nes/games?region=all&offset=2': page([smb], 3, letters),
      'GET /api/consoles/nes/games?region=eu': page([mega, smb], 2, { M: 1, S: 1 }),
      'GET /api/consoles/nes/games?region=all&letter=M': page([mega], 1, letters),
      'GET /api/consoles/nes/games?region=all&unlicensed=true': page([zelda, mega, smb, tetris], 4, { ...letters, T: 1 }),
      'GET /api/consoles/nes/games?region=all&q=zel': page([zelda], 1, { L: 1 }),
      'GET /api/consoles/nes/games?region=all&q=nothing': page([], 0, {}),
    });
    renderAt('/consoles/nes');
    const user = userEvent.setup();
    const list = await screen.findByRole('region', { name: 'Games' });
    expect(within(list).getByText('3 released, plus 1 unlicensed')).toBeInTheDocument();
    expect(await within(list).findByRole('link', { name: /Mega Man/ })).toHaveAttribute('href', '/consoles/nes/games/mega-man');
    expect(within(list).getByText('3 games')).toBeInTheDocument();
    expect(within(list).getByRole('button', { name: 'All 3' })).toHaveAttribute('aria-pressed', 'true');

    await user.click(within(list).getByRole('button', { name: 'Show more (1 left)' }));
    expect(await within(list).findByRole('link', { name: /Super Mario Bros\./ })).toBeInTheDocument();
    expect(within(list).queryByRole('button', { name: /Show more/ })).not.toBeInTheDocument();

    await user.click(within(list).getByRole('button', { name: 'Europe 2' }));
    expect(await within(list).findByText('2 games')).toBeInTheDocument();
    expect(within(list).queryByRole('link', { name: /Zelda/ })).not.toBeInTheDocument();

    await user.click(within(list).getByRole('button', { name: 'All 3' }));
    await user.click(await within(list).findByRole('button', { name: 'M, 1' }));
    expect(await within(list).findByText('1 game')).toBeInTheDocument();
    expect(within(list).getByRole('button', { name: 'M, 1' })).toHaveAttribute('aria-pressed', 'true');

    await user.click(within(list).getByRole('button', { name: 'All' }));
    await user.click(within(list).getByRole('checkbox', { name: 'Show unlicensed games' }));
    const tetrisLink = await within(list).findByRole('link', { name: /Tetris/ });
    expect(within(tetrisLink).getByText('Unl')).toBeInTheDocument();
    await user.click(within(list).getByRole('checkbox', { name: 'Show unlicensed games' }));

    await user.type(within(list).getByRole('searchbox', { name: "Search this console's games" }), 'zel');
    expect(await within(list).findByText('1 game')).toBeInTheDocument();
    expect(within(list).getByRole('link', { name: /The Legend of Zelda/ })).toBeInTheDocument();
    await user.clear(within(list).getByRole('searchbox'));
    await user.type(within(list).getByRole('searchbox'), 'nothing');
    expect(await within(list).findByText('Nothing found for “nothing”.')).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith('/api/consoles/nes/games?region=all&q=nothing', expect.anything());
  });

  it('says when a console has no game list yet', async () => {
    mockFetch({ ...signedIn, 'GET /api/consoles/nes': { ...nesPage, games: { all: 0, na: 0, eu: 0, jp: 0, unlicensed: 0 } } });
    renderAt('/consoles/nes');
    expect(await screen.findByText('No game list for this console yet.')).toBeInTheDocument();
    expect(screen.queryByRole('region', { name: 'Games' })).not.toBeInTheDocument();
  });
});

describe('Game page', () => {
  const megaMan = {
    slug: 'mega-man', title: 'Mega Man',
    console: { slug: 'nes', name: 'Nintendo Entertainment System', short_name: 'NES' },
    other_names: [{ region: 'jp', title: 'Rockman' }],
    regions: ['na', 'eu', 'jp'], unlicensed: false, listed: true, source: 'No-Intro',
    versions: [
      { name: 'Mega Man (USA)', title: 'Mega Man', regions: ['USA'], areas: ['na'], languages: [], revision: null, serial: 'NES-MN-USA', size: 131088, discs: 1, unlicensed: false, list: 'NES' },
      { name: 'Mega Man (Europe) (Rev 1)', title: 'Mega Man', regions: ['Europe'], areas: ['eu'], languages: ['En', 'Fr'], revision: 'Rev 1', serial: null, size: 131088, discs: 1, unlicensed: false, list: 'NES' },
    ],
  };

  it('shows its names and versions', async () => {
    mockFetch({ ...signedIn, 'GET /api/consoles/nes/games/mega-man': megaMan });
    renderAt('/consoles/nes/games/mega-man');
    expect(await screen.findByRole('heading', { name: 'Mega Man' })).toBeInTheDocument();
    const back = screen.getByRole('link', { name: 'Nintendo Entertainment System' });
    expect(back).toHaveAttribute('href', '/consoles/nes');
    expect(back.className).toContain('tap'); // 44px on phones
    expect(screen.getByText('Rockman')).toBeInTheDocument();
    expect(screen.getByText('North America, Europe, Japan')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Versions (2)' })).toBeInTheDocument();
    expect(screen.getByText('USA · Serial NES-MN-USA · 128 KB')).toBeInTheDocument();
    expect(screen.getByText('Europe · Languages: En, Fr · Rev 1 · 128 KB')).toBeInTheDocument();
    expect(screen.getByText('From the No-Intro list.')).toBeInTheDocument();
    expect(screen.queryByText(/older game list/)).not.toBeInTheDocument();
  });

  it('marks a game a newer list dropped, and an unlicensed one', async () => {
    const tetris = {
      ...megaMan, slug: 'tetris', title: 'Tetris', variant: 'Capcom Town', other_names: [], regions: [], unlicensed: true, listed: false,
      source: 'Redump',
      versions: [{ ...megaMan.versions[0], name: 'Tetris (Korea) (Disc 1)', regions: ['Korea'], serial: null, discs: 2, size: null, unlicensed: true }],
    };
    mockFetch({ ...signedIn, 'GET /api/consoles/nes/games/tetris': tetris });
    renderAt('/consoles/nes/games/tetris');
    expect(await screen.findByText(/older game list had this game/)).toBeInTheDocument();
    expect(screen.getByText('Capcom Town')).toBeInTheDocument();
    expect(screen.getByText('Other regions only')).toBeInTheDocument();
    expect(screen.getByText("Sold without the console maker's license")).toBeInTheDocument();
    expect(screen.getByText('Korea · 2 discs · Unlicensed')).toBeInTheDocument();
  });

  it('says when there is no such game', async () => {
    mockFetch({ ...signedIn, 'GET /api/consoles/nes/games/nope': () => reply(404, { detail: 'No such game.' }) });
    renderAt('/consoles/nes/games/nope');
    expect(await screen.findByRole('heading', { name: 'Game not found' })).toBeInTheDocument();
  });
});

describe('Year page', () => {
  it('shows what happened that year and steps to the next', async () => {
    mockFetch({
      ...signedIn,
      'GET /api/years/1985': {
        year: 1985, first_year: 1983, last_year: 2026, launched: [],
        arrived: [{ console: { slug: 'nes', name: 'Nintendo Entertainment System', short_name: 'NES' }, region: 'na', name: 'North America', date: '1985-10-18' }],
        ended: [], on_sale: [{ slug: 'nes', name: 'Nintendo Entertainment System', short_name: 'NES' }],
      },
      'GET /api/years/1986': { year: 1986, first_year: 1983, last_year: 2026, launched: [], arrived: [], ended: [], on_sale: [] },
    });
    renderAt('/years/1985');
    expect(await screen.findByRole('heading', { name: '1985' })).toBeInTheDocument();
    expect(screen.getByText('came to North America')).toBeInTheDocument();
    expect(screen.getByText('Oct 18, 1985')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: '1984' })).toHaveAttribute('href', '/years/1984');
    const user = userEvent.setup();
    await user.click(screen.getByRole('link', { name: '1986' }));
    expect(await screen.findByText('Nothing recorded for 1986 yet.')).toBeInTheDocument();
  });

  it('stops at the first year', async () => {
    mockFetch({
      ...signedIn,
      'GET /api/years/1983': { year: 1983, first_year: 1983, last_year: 2026, launched: [nesCard], arrived: [], ended: [], on_sale: [] },
    });
    renderAt('/years/1983');
    const launched = await screen.findByRole('region', { name: 'First launched in 1983' });
    expect(within(launched).getByRole('link', { name: /Nintendo Entertainment System/ })).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: '1982' })).not.toBeInTheDocument();
  });
});

describe('Company page', () => {
  it('shows the facts, consoles and game series', async () => {
    mockFetch({
      ...signedIn,
      'GET /api/companies/nintendo': {
        slug: 'nintendo', name: 'Nintendo', country: 'Japan', founded: '1889-09-23',
        wikipedia_url: 'https://en.wikipedia.org/wiki/Nintendo',
        logo: { url: '/api/pictures/9', artist: 'Nintendo', license: 'PD-textlogo', license_url: null, page_url: null },
        consoles: [nesCard],
        series: [{ slug: 'super-mario', name: 'Super Mario', started: '1985', role: 'Made and published', wikipedia_url: 'https://en.wikipedia.org/wiki/Super_Mario' }],
      },
    });
    renderAt('/companies/nintendo');
    expect(await screen.findByRole('heading', { name: 'Nintendo' })).toBeInTheDocument();
    expect(screen.getByText('Japan · Founded Sep 23, 1889')).toBeInTheDocument();
    expect(screen.getByAltText('Nintendo logo')).toHaveAttribute('src', '/api/pictures/9');
    expect(screen.getByRole('link', { name: /Nintendo Entertainment System/ })).toHaveAttribute('href', '/consoles/nes');
    expect(screen.getByRole('link', { name: 'Super Mario' })).toHaveAttribute('href', '/series/super-mario');
    expect(screen.getByText('· Made and published')).toBeInTheDocument();
  });
});

describe('Search', () => {
  const found = {
    q: 'mario',
    consoles: [],
    companies: [{ slug: 'nintendo', name: 'Nintendo', country: 'Japan' }],
    series: [{ slug: 'super-mario', name: 'Super Mario', started: '1985' }],
    games: [
      { slug: 'super-mario-bros', title: 'Super Mario Bros.', console: { slug: 'nes', name: 'Nintendo Entertainment System', short_name: 'NES' }, regions: ['na', 'jp'] },
      { slug: 'super-mario-land', title: 'Super Mario Land', console: { slug: 'gb', name: 'Game Boy', short_name: 'GB' }, regions: ['na'] },
    ],
    games_total: 120,
  };

  it('finds games, series and companies as you type, and keeps the search in the address', async () => {
    const fetchMock = mockFetch({
      ...signedIn,
      'GET /api/search?q=mario': found,
      'GET /api/search?q=famicom': {
        q: 'famicom', companies: [], series: [], games: [], games_total: 0,
        consoles: [{ slug: 'nes', name: 'Nintendo Entertainment System', short_name: 'NES', kind: 'home', generation: 3, maker: 'Nintendo' }],
      },
      'GET /api/search?q=zzzz': { q: 'zzzz', consoles: [], companies: [], series: [], games: [], games_total: 0 },
    });
    renderAt('/search');
    const user = userEvent.setup();
    expect(await screen.findByText('Type at least two letters.')).toBeInTheDocument();
    const box = screen.getByRole('searchbox', { name: 'Search The Vault' });
    expect(box).toHaveFocus();
    await user.type(box, 'mario');
    const games = await screen.findByRole('region', { name: 'Games (120)' });
    expect(within(games).getByRole('link', { name: /Super Mario Bros\./ })).toHaveAttribute('href', '/consoles/nes/games/super-mario-bros');
    expect(within(games).getByText('GB')).toHaveAttribute('title', 'Game Boy');
    expect(screen.getByText('The closest 2 of 120. Add a word to narrow it down.')).toBeInTheDocument();
    expect(within(screen.getByRole('region', { name: 'Series' })).getByRole('link', { name: /Super Mario/ })).toHaveAttribute('href', '/series/super-mario');
    expect(within(screen.getByRole('region', { name: 'Companies' })).getByRole('link', { name: /Nintendo/ })).toHaveAttribute('href', '/companies/nintendo');
    expect(screen.queryByRole('region', { name: 'Consoles' })).not.toBeInTheDocument();

    await user.clear(box);
    await user.type(box, 'famicom');
    const consolesFound = await screen.findByRole('region', { name: 'Consoles' });
    expect(within(consolesFound).getByRole('link', { name: /Nintendo Entertainment System/ })).toHaveAttribute('href', '/consoles/nes');

    await user.clear(box);
    await user.type(box, 'zzzz');
    expect(await screen.findByText('Nothing found for “zzzz”.')).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith('/api/search?q=zzzz', expect.anything());
  });

  it('opens with a search from the address', async () => {
    mockFetch({ ...signedIn, 'GET /api/search?q=mario': found });
    renderAt('/search?q=mario');
    expect(await screen.findByRole('region', { name: 'Games (120)' })).toBeInTheDocument();
    expect(screen.getByRole('searchbox')).toHaveValue('mario');
  });

  it('is in the menus', async () => {
    mockFetch(signedIn);
    renderAt('/');
    expect(within(await screen.findByRole('navigation', { name: 'Main' })).getByRole('link', { name: 'Search' })).toHaveAttribute('href', '/search');
    await userEvent.setup().click(screen.getByRole('button', { name: 'Open menu' }));
    expect(within(screen.getByRole('navigation', { name: 'Pages' })).getByRole('link', { name: 'Search' })).toHaveAttribute('href', '/search');
  });
});

describe('Series page', () => {
  const mario = {
    slug: 'super-mario', name: 'Super Mario', started: '1985', wikipedia_url: 'https://en.wikipedia.org/wiki/Super_Mario',
    developer: { slug: 'nintendo', name: 'Nintendo' }, publisher: null, match: 'super mario',
    games_total: 3, games_shown: 3,
    consoles: [
      { console: { slug: 'nes', name: 'Nintendo Entertainment System', short_name: 'NES' }, games: [{ slug: 'super-mario-bros', title: 'Super Mario Bros.', regions: ['na', 'eu', 'jp'] }] },
      { console: { slug: 'gb', name: 'Game Boy', short_name: 'GB' }, games: [
        { slug: 'super-mario-land', title: 'Super Mario Land', regions: ['na'] },
        { slug: 'super-mario-land-2', title: 'Super Mario Land 2', regions: ['na'] },
      ] },
    ],
  };

  it('shows who makes it and its games console by console', async () => {
    mockFetch({ ...signedIn, 'GET /api/series/super-mario': mario });
    renderAt('/series/super-mario');
    expect(await screen.findByRole('heading', { name: 'Super Mario' })).toBeInTheDocument();
    expect(screen.getByText('1985')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Nintendo' })).toHaveAttribute('href', '/companies/nintendo');
    expect(screen.getByText('Not known')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Wikipedia' })).toHaveAttribute('href', mario.wikipedia_url);
    expect(screen.getByText('3 games have “Super Mario” in the title, oldest console first.')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Game Boy' })).toHaveAttribute('href', '/consoles/gb');
    expect(screen.getByRole('link', { name: /Super Mario Land 2/ })).toHaveAttribute('href', '/consoles/gb/games/super-mario-land-2');
  });

  it('tags owned, wanted and requested games like every list', async () => {
    const [nes, gb] = mario.consoles;
    const tagged = {
      ...mario,
      consoles: [
        { ...nes, games: [{ ...nes.games[0], owned: true, mark: 'own' }] },
        { ...gb, games: [{ ...gb.games[0], wanted: true, mark: 'want', request: { status: 'approved', note: null } }, gb.games[1]] },
      ],
    };
    mockFetch({ ...signedIn, 'GET /api/series/super-mario': tagged });
    renderAt('/series/super-mario');
    const bros = await screen.findByRole('link', { name: /Super Mario Bros\./ });
    expect(within(bros).getByText('Owned')).toBeInTheDocument();
    const land = screen.getByRole('link', { name: /^Super Mario Land(?! 2)/ });
    expect(within(land).getByText('Wanted')).toBeInTheDocument();
    expect(within(land).getByText('Approved')).toHaveAttribute('title', 'Requestarr approved it. Arcadarr will look for it.');
    expect(within(screen.getByRole('link', { name: /Super Mario Land 2/ })).queryByText('Owned')).not.toBeInTheDocument();
  });

  it('says when no game matches yet', async () => {
    mockFetch({ ...signedIn, 'GET /api/series/metroid': { ...mario, slug: 'metroid', name: 'Metroid', games_total: 0, games_shown: 0, consoles: [] } });
    renderAt('/series/metroid');
    expect(await screen.findByText('No game has “Metroid” in its title yet.')).toBeInTheDocument();
  });

  it('says when there is no such series', async () => {
    mockFetch({ ...signedIn, 'GET /api/series/nope': () => reply(404, { detail: 'No such series.' }) });
    renderAt('/series/nope');
    expect(await screen.findByRole('heading', { name: 'Series not found' })).toBeInTheDocument();
  });
});

describe('Home search', () => {
  it('sends a search from the front hall to the search page', async () => {
    mockFetch({
      ...signedIn,
      'GET /api/search?q=zelda': { q: 'zelda', consoles: [], companies: [], series: [], games: [], games_total: 0 },
    });
    renderAt('/');
    const user = userEvent.setup();
    const form = await screen.findByRole('search');
    await user.type(within(form).getByRole('searchbox', { name: 'Search The Vault' }), 'zelda');
    await user.click(within(form).getByRole('button', { name: 'Search' }));
    expect(await screen.findByText('Nothing found for “zelda”.')).toBeInTheDocument();
    expect(screen.getByRole('searchbox', { name: 'Search The Vault' })).toHaveValue('zelda');
  });
});

describe('Owned and wanted', () => {
  const nesPage = {
    slug: 'nes', name: 'Nintendo Entertainment System', short_name: 'NES', kind: 'home', generation: 3,
    media: 'Cartridge', maker: { name: 'Nintendo', slug: 'nintendo' }, released: '1983-07-15', releases: [],
    discontinued: null, end_status: 'ended', units_sold: null, intro: null, wikipedia_url: null, picture: null,
    before: null, after: null, same_maker: [],
    games: { all: 688, na: 688, eu: 200, jp: 400, unlicensed: 0 },
  };
  const none = { mark: null, server: null, owned: false, wanted: false };
  const mega = { slug: 'mega-man', title: 'Mega Man', regions: ['na', 'eu', 'jp'], unlicensed: false, versions: 3, ...none, server: 'owned', owned: true };
  const zelda = { slug: 'the-legend-of-zelda', title: 'The Legend of Zelda', regions: ['na', 'jp'], unlicensed: false, versions: 2, ...none, mark: 'want', wanted: true };
  const smb = { slug: 'super-mario-bros', title: 'Super Mario Bros.', regions: ['na'], unlicensed: false, versions: 2, ...none, server: 'owned' };
  const page = (games, total, mine) => ({
    console: { slug: 'nes', name: 'Nintendo Entertainment System', short_name: 'NES' },
    total, offset: 0, limit: 100, letters: { L: 1, M: 1, S: 1 }, counts: nesPage.games, mine, games,
  });
  const mine = { all: 412, na: 400, eu: 12, jp: 30 };

  it('tags each game and filters to yours, the missing ones or your wishlist', async () => {
    const fetchMock = mockFetch({
      ...signedIn,
      'GET /api/consoles/nes': nesPage,
      'GET /api/consoles/nes/games?region=all': page([zelda, mega, smb], 3, mine),
      'GET /api/consoles/nes/games?region=all&show=mine': page([mega], 412, mine),
      'GET /api/consoles/nes/games?region=all&show=wanted': page([zelda], 1, mine),
    });
    renderAt('/consoles/nes');
    const user = userEvent.setup();
    const list = await screen.findByRole('region', { name: 'Games' });
    const row = (name) => within(list).getByRole('link', { name: new RegExp(name) });
    await waitFor(() => expect(row('Mega Man')).toBeInTheDocument());
    expect(within(row('Mega Man')).getByText('Owned')).toHaveAttribute('title', "In the server's library, counted as yours");
    expect(within(row('The Legend of Zelda')).getByText('Wanted')).toBeInTheDocument();
    expect(within(row('Super Mario Bros.')).getByText('Server')).toHaveAttribute('title', "In Arcadarr's library on the server");
    expect(list).toHaveTextContent('You have 412 of 688.');

    await user.click(within(list).getByRole('button', { name: 'Mine' }));
    expect(await within(list).findByText('412 games')).toBeInTheDocument();
    await user.click(within(list).getByRole('button', { name: 'Wanted' }));
    expect(await within(list).findByText('1 game')).toBeInTheDocument();
    await user.click(within(list).getByRole('button', { name: 'Europe 200' }));
    expect(fetchMock).toHaveBeenCalledWith('/api/consoles/nes/games?region=eu&show=wanted', expect.anything());
  });

  it('shows the games as covers when asked, and remembers it', async () => {
    const withPoster = { ...mega, cover: '/api/pictures/igdb/cover_small/co1.jpg', poster: '/api/pictures/igdb/cover_big/co1.jpg' };
    const asked = { ...zelda, request: { status: 'pending', note: null } };
    mockFetch({
      ...signedIn,
      'GET /api/consoles/nes': nesPage,
      'GET /api/consoles/nes/games?region=all': page([asked, withPoster, smb], 3, mine),
    });
    const { unmount } = renderAt('/consoles/nes');
    const user = userEvent.setup();
    const list = await screen.findByRole('region', { name: 'Games' });
    await waitFor(() => expect(within(list).getByRole('link', { name: /Mega Man/ })).toBeInTheDocument());
    expect(within(list).getByRole('button', { name: 'List' })).toHaveAttribute('aria-pressed', 'true');
    await user.click(within(list).getByRole('button', { name: 'Posters' }));
    expect(within(list).getByRole('button', { name: 'Posters' })).toHaveAttribute('aria-pressed', 'true');
    expect(localStorage.getItem('vault-game-view')).toBe('posters');

    const tile = (name) => within(list).getByRole('link', { name: new RegExp(name) });
    expect(tile('Mega Man').querySelector('img')).toHaveAttribute('src', '/api/pictures/igdb/cover_big/co1.jpg');
    // One tag on the corner: the request first, then owned, wanted or server.
    expect(within(tile('Mega Man')).getByText('Owned')).toBeInTheDocument();
    expect(within(tile('The Legend of Zelda')).getByText('Asked')).toHaveAttribute('title', 'Asked for in Requestarr. Waiting for approval.');
    expect(within(tile('The Legend of Zelda')).queryByText('Wanted')).not.toBeInTheDocument();
    expect(within(tile('Super Mario Bros.')).getByText('NA')).toBeInTheDocument();
    // No cover: the name stands in its place.
    expect(tile('Super Mario Bros.').querySelector('img')).toBeNull();

    unmount();
    renderAt('/consoles/nes');
    const again = await screen.findByRole('region', { name: 'Games' });
    await waitFor(() => expect(within(again).getByRole('button', { name: 'Posters' })).toHaveAttribute('aria-pressed', 'true'));
  });

  it('filters by play status and tags each game with yours', async () => {
    const playing = { ...zelda, play: { status: 'playing', started_on: null, finished_on: null } };
    const fetchMock = mockFetch({
      ...signedIn,
      'GET /api/consoles/nes': nesPage,
      'GET /api/consoles/nes/games?region=all': page([playing, mega, smb], 3, mine),
      'GET /api/consoles/nes/games?region=all&play=playing': page([playing], 1, mine),
    });
    renderAt('/consoles/nes');
    const user = userEvent.setup();
    const list = await screen.findByRole('region', { name: 'Games' });
    const row = await within(list).findByRole('link', { name: /The Legend of Zelda/ });
    expect(within(row).getByText('Playing')).toHaveAttribute('title', 'Your play status');
    await user.selectOptions(within(list).getByLabelText('Play status'), 'playing');
    expect(await within(list).findByText('1 game')).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith('/api/consoles/nes/games?region=all&play=playing', expect.anything());
  });

  const megaPage = {
    slug: 'mega-man', title: 'Mega Man', variant: null,
    console: { slug: 'nes', name: 'Nintendo Entertainment System', short_name: 'NES' },
    other_names: [], regions: ['na'], unlicensed: false, listed: true, source: 'No-Intro', versions: [],
    ...none, server: 'owned', server_games_mine: false,
  };

  it('lets you mark a game as yours or wanted', async () => {
    localStorage.setItem('vault-own-form', 'none');
    const fetchMock = mockFetch({
      ...signedIn,
      'GET /api/consoles/nes/games/mega-man': megaPage,
      'PUT /api/consoles/nes/games/mega-man/mark': (init) => {
        const { mark } = JSON.parse(init.body);
        return reply(200, { mark, server: 'owned', owned: mark === 'own', wanted: mark === 'want' });
      },
    });
    renderAt('/consoles/nes/games/mega-man');
    const user = userEvent.setup();
    const own = await screen.findByRole('button', { name: 'I own this' });
    const want = screen.getByRole('button', { name: 'I want this' });
    expect(screen.getByText("It's on the server, in Arcadarr's library.")).toBeInTheDocument();
    expect(own).toHaveAttribute('aria-pressed', 'false');
    await user.click(own);
    await waitFor(() => expect(own).toHaveAttribute('aria-pressed', 'true'));
    await user.click(want);
    await waitFor(() => expect(want).toHaveAttribute('aria-pressed', 'true'));
    expect(own).toHaveAttribute('aria-pressed', 'false');
    await user.click(want);
    await waitFor(() => expect(want).toHaveAttribute('aria-pressed', 'false'));
    const bodies = fetchMock.mock.calls.filter(([, i]) => i && i.method === 'PUT').map(([, i]) => JSON.parse(i.body).mark);
    expect(bodies).toEqual(['own', 'want', null]);
  });

  it('asks once whether it is on the shelf or a file, then remembers', async () => {
    localStorage.removeItem('vault-own-form');
    const fetchMock = mockFetch({
      ...signedIn,
      'GET /api/consoles/nes/games/mega-man': megaPage,
      'PUT /api/consoles/nes/games/mega-man/mark': (init) => {
        const { mark, form } = JSON.parse(init.body);
        return reply(200, { mark, form: mark === 'own' ? form : null, server: 'owned', owned: mark === 'own', wanted: mark === 'want' });
      },
    });
    const { unmount } = renderAt('/consoles/nes/games/mega-man');
    const user = userEvent.setup();
    const own = await screen.findByRole('button', { name: 'I own this' });
    await user.click(own);
    // Nothing is sent until the question is answered.
    const ask = screen.getByRole('group', { name: 'How do you have it?' });
    expect(headingSkips()).toEqual([]);
    expect(fetchMock.mock.calls.some(([, i]) => i && i.method === 'PUT')).toBe(false);
    await user.click(within(ask).getByRole('button', { name: 'On the shelf' }));
    await waitFor(() => expect(own).toHaveAttribute('aria-pressed', 'true'));
    const how = screen.getByRole('group', { name: 'How you have it' });
    expect(within(how).getByRole('button', { name: 'On the shelf' })).toHaveAttribute('aria-pressed', 'true');
    expect(localStorage.getItem('vault-own-form')).toBe('shelf');
    // Changing it is a tap, and becomes the next answer.
    await user.click(within(how).getByRole('button', { name: 'A file' }));
    await waitFor(() => expect(within(how).getByRole('button', { name: 'A file' })).toHaveAttribute('aria-pressed', 'true'));
    expect(localStorage.getItem('vault-own-form')).toBe('file');
    await user.click(own);
    await waitFor(() => expect(own).toHaveAttribute('aria-pressed', 'false'));
    expect(screen.queryByRole('group', { name: 'How you have it' })).not.toBeInTheDocument();

    // The next game isn't asked: the last answer goes with it.
    unmount();
    renderAt('/consoles/nes/games/mega-man');
    const again = await screen.findByRole('button', { name: 'I own this' });
    await user.click(again);
    await waitFor(() => expect(again).toHaveAttribute('aria-pressed', 'true'));
    expect(screen.queryByRole('group', { name: 'How do you have it?' })).not.toBeInTheDocument();
    const bodies = fetchMock.mock.calls.filter(([, i]) => i && i.method === 'PUT').map(([, i]) => JSON.parse(i.body));
    expect(bodies).toEqual([
      { mark: 'own', form: 'shelf' },
      { mark: 'own', form: 'file' },
      { mark: null },
      { mark: 'own', form: 'file' },
    ]);
  });

  it("Don't say marks it with nothing said, and isn't asked again", async () => {
    localStorage.removeItem('vault-own-form');
    const fetchMock = mockFetch({
      ...signedIn,
      'GET /api/consoles/nes/games/mega-man': megaPage,
      'PUT /api/consoles/nes/games/mega-man/mark': (init) => reply(200, { ...JSON.parse(init.body), server: 'owned', owned: true, wanted: false }),
    });
    renderAt('/consoles/nes/games/mega-man');
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'I own this' }));
    await user.click(screen.getByRole('button', { name: "Don't say" }));
    await waitFor(() => expect(screen.getByRole('button', { name: 'I own this' })).toHaveAttribute('aria-pressed', 'true'));
    expect(localStorage.getItem('vault-own-form')).toBe('none');
    const put = fetchMock.mock.calls.find(([, i]) => i && i.method === 'PUT');
    expect(JSON.parse(put[1].body)).toEqual({ mark: 'own', form: null });
  });

  it('keeps a play status with its days, apart from own and want', async () => {
    const fetchMock = mockFetch({
      ...signedIn,
      'GET /api/consoles/nes/games/mega-man': { ...megaPage, play: null },
      'PUT /api/consoles/nes/games/mega-man/play': (init) => {
        const body = JSON.parse(init.body);
        return reply(200, { ...none, server: 'owned', play: body.status ? body : null });
      },
    });
    renderAt('/consoles/nes/games/mega-man');
    const user = userEvent.setup();
    const group = await screen.findByRole('group', { name: 'Play status' });
    await user.click(within(group).getByRole('button', { name: 'Playing' }));
    await waitFor(() => expect(within(group).getByRole('button', { name: 'Playing' })).toHaveAttribute('aria-pressed', 'true'));
    const started = screen.getByLabelText('Started');
    expect(screen.queryByLabelText('Finished')).not.toBeInTheDocument();
    await user.type(started, '2026-12-01');
    await user.click(screen.getByRole('button', { name: 'Save days' }));
    expect(await screen.findByText('Saved.')).toBeInTheDocument();

    await user.click(within(group).getByRole('button', { name: 'Finished' }));
    await waitFor(() => expect(screen.getByLabelText('Finished')).toBeInTheDocument());
    await user.click(within(group).getByRole('button', { name: 'Finished' }));
    await waitFor(() => expect(screen.queryByLabelText('Started')).not.toBeInTheDocument());

    const bodies = fetchMock.mock.calls.filter(([u]) => u.endsWith('/play')).map(([, i]) => JSON.parse(i.body));
    expect(bodies).toEqual([
      { status: 'playing', started_on: null, finished_on: null },
      { status: 'playing', started_on: '2026-12-01', finished_on: null },
      { status: 'finished', started_on: '2026-12-01', finished_on: null },
      { status: null, started_on: null, finished_on: null },
    ]);
    // Own and want were never touched.
    expect(fetchMock.mock.calls.some(([u]) => u.endsWith('/mark'))).toBe(false);
  });

  it('says when the server library counts as yours', async () => {
    mockFetch({ ...signedIn, 'GET /api/consoles/nes/games/mega-man': { ...megaPage, owned: true, server_games_mine: true } });
    renderAt('/consoles/nes/games/mega-man');
    expect(await screen.findByText("It's in the server's library, which counts as yours.")).toBeInTheDocument();
  });

  it('lists your games and your wishlist, console by console', async () => {
    const nes = { slug: 'nes', name: 'Nintendo Entertainment System', short_name: 'NES' };
    const ps1 = { slug: 'ps1', name: 'PlayStation', short_name: 'PS1' };
    const owned = {
      list: 'own', console: null, total: 2, offset: 0, limit: 100, server_games_mine: true, mark_counts: { own: 2, want: 0 },
      consoles: [{ ...nes, count: 1 }, { ...ps1, count: 1 }],
      games: [
        { slug: 'mega-man', title: 'Mega Man', variant: null, console: nes, regions: ['na'], ...none, server: 'owned', owned: true },
        { slug: 'final-fantasy-vii', title: 'Final Fantasy VII', variant: null, console: ps1, regions: ['na', 'jp'], ...none, mark: 'own', owned: true },
      ],
    };
    const fetchMock = mockFetch({
      ...signedIn,
      'GET /api/me/games?list=own': owned,
      'GET /api/me/games?list=own&console=ps1': { ...owned, console: 'ps1', total: 1, games: [owned.games[1]] },
      'GET /api/me/games?list=want': { ...owned, list: 'want', total: 0, consoles: [], games: [] },
    });
    renderAt('/mine');
    const user = userEvent.setup();
    expect(await screen.findByRole('heading', { name: 'My games' })).toBeInTheDocument();
    expect(await screen.findByRole('link', { name: /Final Fantasy VII/ })).toHaveAttribute('href', '/consoles/ps1/games/final-fantasy-vii');
    expect(screen.getByText(/count as yours/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'All 2' })).toHaveAttribute('aria-pressed', 'true');
    await user.click(screen.getByRole('button', { name: 'PS1 1' }));
    await waitFor(() => expect(screen.queryByRole('link', { name: /Mega Man/ })).not.toBeInTheDocument());
    expect(fetchMock).toHaveBeenCalledWith('/api/me/games?list=own&console=ps1', expect.anything());
    // Owned carries its count; an empty list shows none.
    expect(screen.getByRole('button', { name: 'Owned 2' })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Wanted' }));
    expect(await screen.findByText('Nothing here yet. Open a game and press “I want this”.')).toBeInTheDocument();
  });

  it('turns counting the server games as yours on and off', async () => {
    let mineNow = false;
    const fetchMock = mockFetch({
      'GET /api/auth/status': () => reply(200, { setup_needed: false, user: { ...kid, server_games_mine: mineNow } }),
      'PUT /api/me/server-games': (init) => {
        mineNow = JSON.parse(init.body).mine;
        return reply(200, { ...kid, server_games_mine: mineNow });
      },
    });
    renderAt('/account');
    const user = userEvent.setup();
    const box = await screen.findByRole('checkbox', { name: "Count the games in the server's library as mine" });
    expect(box).not.toBeChecked();
    await user.click(box);
    await waitFor(() => expect(box).toBeChecked());
    expect(fetchMock).toHaveBeenCalledWith('/api/me/server-games', expect.objectContaining({ method: 'PUT' }));
    expect(screen.getByRole('heading', { name: 'Change my password' })).toBeInTheDocument();
  });

  it('turns picking games together on, off to start, and says what it gives away', async () => {
    let on = false;
    const fetchMock = mockFetch({
      'GET /api/auth/status': () => reply(200, { setup_needed: false, user: { ...kid, pick_together: on } }),
      'PUT /api/me/pick-together': (init) => {
        on = JSON.parse(init.body).on;
        return reply(200, { pick_together: on });
      },
    });
    renderAt('/account');
    const user = userEvent.setup();
    const box = await screen.findByRole('checkbox', { name: 'Others here can pick games with you' });
    expect(box).not.toBeChecked();
    expect(screen.getByText(/“What should we play\?” and For you, they could then work out which games you own or have finished/)).toBeInTheDocument();
    await user.click(box);
    await waitFor(() => expect(box).toBeChecked());
    expect(JSON.parse(fetchMock.mock.calls.find(([u]) => u === '/api/me/pick-together')[1].body)).toEqual({ on: true });
  });

  it('is in the menus', async () => {
    mockFetch(signedIn);
    renderAt('/');
    const main = await screen.findByRole('navigation', { name: 'Main' });
    expect(within(main).getByRole('link', { name: 'My games' })).toHaveAttribute('href', '/mine');
    expect(within(main).getByRole('link', { name: 'My account' })).toHaveAttribute('href', '/account');
  });
});

describe('Asking Requestarr', () => {
  const none = { mark: null, server: null, owned: false, wanted: false, request: null };
  const zeldaPage = {
    slug: 'the-legend-of-zelda', title: 'The Legend of Zelda', variant: null,
    console: { slug: 'nes', name: 'Nintendo Entertainment System', short_name: 'NES' },
    other_names: [], regions: ['na'], unlicensed: false, listed: true, source: 'No-Intro', versions: [],
    ...none, server_games_mine: true,
  };

  it('shows how the request stands after "I want this"', async () => {
    mockFetch({
      ...signedIn,
      'GET /api/consoles/nes/games/the-legend-of-zelda': zeldaPage,
      'PUT /api/consoles/nes/games/the-legend-of-zelda/mark': () =>
        reply(200, { ...none, mark: 'want', wanted: true, request: { status: 'pending', note: null } }),
    });
    renderAt('/consoles/nes/games/the-legend-of-zelda');
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'I want this' }));
    expect(await screen.findByText('Asked for in Requestarr. Waiting for approval.')).toBeInTheDocument();
  });

  it('gives Requestarr\'s reasons', async () => {
    mockFetch({
      ...signedIn,
      'GET /api/consoles/nes/games/the-legend-of-zelda': {
        ...zeldaPage, mark: 'want', wanted: true, request: { status: 'declined', note: 'We have the Japanese one.' },
      },
      'GET /api/consoles/nes/games/mega-man': {
        ...zeldaPage, slug: 'mega-man', title: 'Mega Man', mark: 'want', wanted: true,
        request: { status: null, note: "You've reached your limit of 5 games a week." },
      },
    });
    renderAt('/consoles/nes/games/the-legend-of-zelda');
    expect(await screen.findByText('Requestarr declined it: We have the Japanese one.')).toBeInTheDocument();
    cleanup();
    renderAt('/consoles/nes/games/mega-man');
    expect(await screen.findByText("You've reached your limit of 5 games a week.")).toBeInTheDocument();
  });

  it('tags wanted games with their request in My games', async () => {
    const nes = { slug: 'nes', name: 'Nintendo Entertainment System', short_name: 'NES' };
    mockFetch({
      ...signedIn,
      'GET /api/me/games?list=own': { list: 'own', console: null, total: 0, offset: 0, limit: 100, server_games_mine: false, consoles: [], games: [] },
    });
    renderAt('/mine');
    const user = userEvent.setup();
    await screen.findByText(/Nothing here yet/);
    mockFetch({
      ...signedIn,
      'GET /api/me/games?list=want': {
        list: 'want', console: null, total: 1, offset: 0, limit: 100, server_games_mine: false,
        consoles: [{ ...nes, count: 1 }],
        games: [{ slug: 'the-legend-of-zelda', title: 'The Legend of Zelda', variant: null, console: nes, regions: ['na'], ...none, mark: 'want', wanted: true, request: { status: 'approved', note: null } }],
      },
    });
    await user.click(screen.getByRole('button', { name: 'Wanted' }));
    const row = await screen.findByRole('link', { name: /The Legend of Zelda/ });
    expect(within(row).getByText('Approved')).toHaveAttribute('title', 'Requestarr approved it. Arcadarr will look for it.');
    expect(within(row).getByText('Wanted')).toBeInTheDocument();
  });
});

describe('Ratings', () => {
  const nes = { slug: 'nes', name: 'Nintendo Entertainment System', short_name: 'NES' };
  const none = { mark: null, form: null, server: null, owned: false, wanted: false, request: null };
  const megaPage = {
    slug: 'mega-man', title: 'Mega Man', variant: null, console: nes,
    other_names: [], regions: ['na'], unlicensed: false, listed: true, source: 'No-Intro', versions: [],
    ...none, play: null, house: { rating: 82, people: 2 }, server_games_mine: false,
  };

  it('rates a game on its page, beside Our house, and keeps a rated game Played', async () => {
    let play = null;
    const fetchMock = mockFetch({
      ...signedIn,
      'GET /api/consoles/nes/games/mega-man': megaPage,
      'PUT /api/consoles/nes/games/mega-man/rating': (init) => {
        const { rating } = JSON.parse(init.body);
        play = rating == null ? (play && { ...play, rating: null }) : { status: play?.status || 'played', started_on: null, finished_on: null, rating };
        return reply(200, { ...none, play });
      },
      'PUT /api/consoles/nes/games/mega-man/play': (init) => {
        const body = JSON.parse(init.body);
        play = body.status ? { ...body, rating: play?.rating ?? null } : play?.rating != null ? { status: 'played', started_on: null, finished_on: null, rating: play.rating } : null;
        return reply(200, { ...none, play });
      },
    });
    renderAt('/consoles/nes/games/mega-man');
    const rating = await screen.findByRole('group', { name: 'Your rating' });
    expect(within(rating).getByText('Not rated')).toBeInTheDocument();
    // Your rating is a section of its own: an h2 under the game's h1, never an h3.
    expect(screen.getByRole('heading', { name: 'Your rating', level: 2 })).toBeInTheDocument();
    expect(headingSkips()).toEqual([]);
    expect(screen.getByText('Our house:')).toBeInTheDocument();
    expect(screen.getByRole('img', { name: '82 out of 100' })).toBeInTheDocument();
    expect(screen.getByText('from 2 people')).toBeInTheDocument();

    const user = userEvent.setup();
    await user.click(within(rating).getByRole('button', { name: 'Rate 80 out of 100' }));
    expect(await within(rating).findByText('80 out of 100')).toBeInTheDocument();
    expect(bodyOf(fetchMock, 'PUT', '/api/consoles/nes/games/mega-man/rating')).toEqual({ rating: 80 });
    // Rating it marked it Played.
    const status = screen.getByRole('group', { name: 'Play status' });
    expect(within(status).getByRole('button', { name: 'Played' })).toHaveAttribute('aria-pressed', 'true');
    // Taking Played away keeps it, and says why.
    await user.click(within(status).getByRole('button', { name: 'Played' }));
    expect(await screen.findByText('A rated game counts as played. Clear the rating to take it off.')).toBeInTheDocument();
    expect(within(status).getByRole('button', { name: 'Played' })).toHaveAttribute('aria-pressed', 'true');
    await user.click(within(rating).getByRole('button', { name: 'Clear rating' }));
    expect(await within(rating).findByText('Not rated')).toBeInTheDocument();
  });

  it('lists rated games best first with their controllers, and points to quick rating', async () => {
    const rated = {
      list: 'rated', console: null, total: 1, offset: 0, limit: 100, server_games_mine: false,
      mark_counts: { own: 0, want: 0 }, play_counts: { played: 1 }, rated_count: 1,
      consoles: [{ ...nes, count: 1 }],
      games: [{ slug: 'mega-man', title: 'Mega Man', variant: null, console: nes, regions: ['na'], ...none, play: { status: 'played', started_on: null, finished_on: null, rating: 90 } }],
    };
    mockFetch({
      ...signedIn,
      'GET /api/me/games?list=own': { ...rated, list: 'own', total: 0, games: [], consoles: [] },
      'GET /api/me/games?list=rated': rated,
    });
    renderAt('/mine');
    const user = userEvent.setup();
    const lists = await screen.findByRole('group', { name: 'Which list' });
    expect(screen.getByRole('link', { name: 'Rate games you know' })).toHaveAttribute('href', '/rate');
    await waitFor(() => expect(within(lists).getByRole('button', { name: /Rated/ })).toHaveTextContent('1'));
    await user.click(within(lists).getByRole('button', { name: /Rated/ }));
    expect(await screen.findByRole('img', { name: '90 out of 100' })).toBeInTheDocument();
  });

  it('picks how ratings are drawn and whether they are shared', async () => {
    let me = { ...kid, controller_style: null, share_ratings: false };
    const fetchMock = mockFetch({
      'GET /api/auth/status': () => reply(200, { setup_needed: false, user: me }),
      'PUT /api/me/controller-style': (init) => {
        me = { ...me, controller_style: JSON.parse(init.body).style };
        return reply(200, { controller_style: me.controller_style });
      },
      'PUT /api/me/share-ratings': (init) => {
        me = { ...me, share_ratings: JSON.parse(init.body).on };
        return reply(200, { share_ratings: me.share_ratings });
      },
    });
    renderAt('/account');
    const user = userEvent.setup();
    expect(await screen.findByRole('radio', { name: 'Match the console' })).toBeChecked();
    await user.click(screen.getByRole('radio', { name: 'Three-handled pad' }));
    await waitFor(() => expect(screen.getByRole('radio', { name: 'Three-handled pad' })).toBeChecked());
    expect(bodyOf(fetchMock, 'PUT', '/api/me/controller-style')).toEqual({ style: 'three' });
    await user.click(screen.getByRole('checkbox', { name: 'Share my ratings with everyone here' }));
    await waitFor(() => expect(screen.getByRole('checkbox', { name: 'Share my ratings with everyone here' })).toBeChecked());
    expect(bodyOf(fetchMock, 'PUT', '/api/me/share-ratings')).toEqual({ on: true });
  });

  it('rates well-known games quickly and skips the unplayed ones', async () => {
    const game = (slug, title) => ({ slug, title, variant: null, console: nes, cover: null, play: null });
    let skipped = 0;
    let games = [game('tetris', 'Tetris'), game('zelda', 'The Legend of Zelda')];
    const fetchMock = mockFetch({
      ...signedIn,
      'GET /api/consoles': { consoles: [{ slug: 'nes', name: 'Nintendo Entertainment System', short_name: 'NES' }] },
      'GET /api/rate/known': () => reply(200, { consoles: [nes], skipped, games }),
      'PUT /api/consoles/nes/games/tetris/rating': () => reply(200, { ...none, play: { status: 'played', started_on: null, finished_on: null, rating: 100 } }),
      'PUT /api/consoles/nes/games/zelda/hide': () => {
        skipped = 1;
        return reply(204, null);
      },
      'DELETE /api/rate/skipped': () => {
        skipped = 0;
        return reply(200, { brought_back: 1 });
      },
    });
    renderAt('/rate');
    expect(await screen.findByRole('heading', { name: 'Rate games you know' })).toBeInTheDocument();
    const list = await screen.findByRole('list', { name: 'Games to rate' });
    expect(headingSkips()).toEqual([]);
    expect(screen.getByText('Games from NES.')).toBeInTheDocument();
    const user = userEvent.setup();
    const tetris = within(list).getByRole('group', { name: 'Your rating for Tetris' });
    await user.click(within(tetris).getByRole('button', { name: 'Rate 100 out of 100' }));
    expect(await within(tetris).findByText('100 out of 100')).toBeInTheDocument();
    expect(await screen.findByText(/You rated 1 game here/)).toBeInTheDocument();

    games = [game('tetris', 'Tetris'), game('zelda', 'The Legend of Zelda')];
    const zeldaCard = within(list).getByRole('link', { name: 'The Legend of Zelda' }).closest('li');
    await user.click(within(zeldaCard).getByRole('button', { name: "I haven't played it" }));
    await waitFor(() => expect(within(list).queryByRole('link', { name: 'The Legend of Zelda' })).not.toBeInTheDocument());
    expect(bodyOf(fetchMock, 'PUT', '/api/consoles/nes/games/zelda/hide')).toEqual({ kind: 'skip' });

    // Picking consoles keeps them in the address.
    await user.click(screen.getByRole('button', { name: 'Pick consoles' }));
    expect(within(screen.getByRole('group', { name: 'Consoles' })).getByRole('button', { name: 'NES' })).toHaveAttribute('aria-pressed', 'true');
  });
});

describe('For you', () => {
  const nes = { slug: 'nes', name: 'Nintendo Entertainment System', short_name: 'NES' };
  const none = { mark: null, form: null, server: null, owned: false, wanted: false, request: null, play: null };
  const zelda = {
    slug: 'zelda-2', title: 'Zelda II', variant: null, console: nes, cover: null, ...none, server: 'owned',
    reason: { kind: 'rated', rating: 95, why: 'series', name: 'The Legend of Zelda', game: { slug: 'zelda', title: 'The Legend of Zelda', variant: null, console: nes } },
  };
  const metroid = {
    slug: 'metroid', title: 'Metroid', variant: null, console: nes, cover: null, ...none,
    reason: { kind: 'rated', rating: 90, why: 'similar', name: null, game: { slug: 'zelda', title: 'The Legend of Zelda', variant: null, console: nes } },
  };
  const answer = (games, more = {}) => ({ kind: 'for_you', enough: true, rated: 12, needed: 5, total: games.length, offset: 0, limit: 24, with: [], set_aside: 0, games, ...more });
  const people = { pick_together: true, own_switch_needed: false, people: [] };

  it('suggests games with why, and Not for me takes one away', async () => {
    const fetchMock = mockFetch({
      ...signedIn,
      'GET /api/play/people': people,
      'GET /api/suggestions?kind=for_you&limit=24&offset=0': answer([zelda]),
      'GET /api/suggestions?kind=worth&limit=24&offset=0': answer([metroid], { kind: 'worth' }),
      'PUT /api/consoles/nes/games/zelda-2/hide': () => reply(204, null),
      'PUT /api/consoles/nes/games/metroid/mark': () => reply(200, { ...none, mark: 'want', wanted: true }),
    });
    renderAt('/for-you');
    expect(await screen.findByRole('heading', { name: 'For you' })).toBeInTheDocument();
    const list = await screen.findByRole('list', { name: 'Suggestions' });
    expect(within(list).getByText('Because you gave The Legend of Zelda 95 · the same series: The Legend of Zelda')).toBeInTheDocument();
    expect(headingSkips()).toEqual([]);
    const user = userEvent.setup();
    await user.click(within(list).getByRole('button', { name: 'Not for me' }));
    await waitFor(() => expect(screen.queryByRole('link', { name: 'Zelda II' })).not.toBeInTheDocument());
    expect(bodyOf(fetchMock, 'PUT', '/api/consoles/nes/games/zelda-2/hide')).toEqual({ kind: 'not_for_me' });
    expect(screen.getByRole('button', { name: 'Bring back games I said weren’t for me (1)' })).toBeInTheDocument();

    await user.click(within(screen.getByRole('group', { name: 'Which suggestions' })).getByRole('button', { name: 'Worth looking for' }));
    expect(await screen.findByText('Because you gave The Legend of Zelda 90 · IGDB calls them similar')).toBeInTheDocument();
    const want = screen.getByRole('button', { name: 'I want this' });
    await user.click(want);
    await waitFor(() => expect(want).toHaveAttribute('aria-pressed', 'true'));
    expect(bodyOf(fetchMock, 'PUT', '/api/consoles/nes/games/metroid/mark')).toEqual({ mark: 'want' });
    const nav = screen.getAllByRole('navigation')[0];
    expect(within(nav).getByRole('link', { name: 'For you' })).toHaveAttribute('href', '/for-you');
  });

  it('says when there are too few ratings, and points to quick rating', async () => {
    mockFetch({
      ...signedIn,
      'GET /api/play/people': people,
      'GET /api/suggestions?kind=for_you&limit=24&offset=0': answer([{ ...zelda, reason: { kind: 'liked', score: 88 } }], { enough: false, rated: 2 }),
    });
    renderAt('/for-you');
    expect(await screen.findByText(/Rate at least 5 games and these become yours\. You’ve rated 2\./)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Rate games you know' })).toHaveAttribute('href', '/rate');
    expect(screen.getByText('Players rate it 88 on IGDB.')).toBeInTheDocument();
    expect(screen.getByText(/Until then, these are the games players rate best\./)).toBeInTheDocument();
  });

  it('with too few ratings and nothing to show, promises no list', async () => {
    mockFetch({
      ...signedIn,
      'GET /api/play/people': people,
      'GET /api/suggestions?kind=for_you&limit=24&offset=0': answer([], { enough: false, rated: 2 }),
    });
    renderAt('/for-you');
    expect(await screen.findByText(/Rate at least 5 games and these become yours\./)).toBeInTheDocument();
    expect(screen.getByText('Nothing to suggest here yet.')).toBeInTheDocument();
    expect(screen.queryByText(/Until then/)).toBeNull();
  });
});

describe('Lists', () => {
  const snes = { slug: 'snes', name: 'Super Nintendo', short_name: 'SNES' };
  const none = { mark: null, form: null, server: null, owned: false, wanted: false, request: null, play: null };
  const game = (slug, title, more = {}) => ({
    slug, title, variant: null, console: snes, cover: null, year: 1990, score: null, genres: [], themes: [], ...none, ...more,
  });
  const choices = {
    kinds: ['best', 'launch', 'japan', 'four'],
    min_ratings: [0, 10, 25, 50, 100],
    consoles: [{ ...snes, launch: { na: '1991-08', eu: '1992-04-11', jp: '1990-11-21' } }],
  };
  const page = (kind, games) => ({ kind, console: null, total: games.length, offset: 0, limit: 50, games });

  it('shows the best games and changes the ratings minimum', async () => {
    const fetchMock = mockFetch({
      ...signedIn,
      'GET /api/lists': choices,
      'GET /api/lists/best?limit=50&offset=0&have=all&min_ratings=10': page('best', [game('chrono', 'Chrono Trigger', { score: 93 })]),
      'GET /api/lists/best?limit=50&offset=0&have=all&min_ratings=50': page('best', []),
    });
    renderAt('/lists');
    expect(await screen.findByRole('heading', { name: 'Lists' })).toBeInTheDocument();
    const list = await screen.findByRole('list', { name: 'Lists' });
    expect(within(list).getByRole('link', { name: 'Chrono Trigger' })).toHaveAttribute('href', '/consoles/snes/games/chrono');
    expect(headingSkips()).toEqual([]);
    expect(within(list).getByText('Score 93')).toBeInTheDocument();
    const user = userEvent.setup();
    await user.selectOptions(screen.getByLabelText('Rated by at least'), '50 people');
    expect(await screen.findByText('No games on this list.')).toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([url]) => String(url).includes('min_ratings=50'))).toBe(true);
    const nav = screen.getAllByRole('navigation')[0];
    expect(within(nav).getByRole('link', { name: 'Lists' })).toHaveAttribute('href', '/lists');
  });

  it('shows launch games with their days, for a console from its page link', async () => {
    mockFetch({
      ...signedIn,
      'GET /api/lists': choices,
      'GET /api/lists/launch?limit=50&offset=0&have=all&console=snes': page('launch', [
        game('mario', 'Super Mario World', { launch: [{ region: 'jp', day: '1990-11-21' }] }),
      ]),
    });
    renderAt('/lists?l=launch&c=snes');
    expect(await screen.findByRole('link', { name: 'Super Mario World' })).toBeInTheDocument();
    expect(screen.getByText(/^Japan: Nov 21, 1990$/)).toBeInTheDocument();
    expect(await screen.findByText(/^Super Nintendo came out: /)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Launch games' })).toHaveAttribute('aria-pressed', 'true');
  });

  it('shows a game on several consoles once, with the others beside it', async () => {
    const consoles = [
      { slug: 'snes', name: 'Super Nintendo', short_name: 'SNES', game: 'quest' },
      { slug: 'gba', name: 'Game Boy Advance', short_name: 'GBA', game: 'quest-advance' },
    ];
    mockFetch({
      ...signedIn,
      'GET /api/lists': choices,
      'GET /api/lists/best?limit=50&offset=0&have=all&min_ratings=10': page('best', [
        game('quest', 'Quest', { score: 90, consoles }),
        game('alone', 'Alone', { score: 80, consoles: [consoles[0]] }),
      ]),
    });
    renderAt('/lists');
    const list = await screen.findByRole('list', { name: 'Lists' });
    expect(within(list).getByRole('link', { name: 'GBA' })).toHaveAttribute('href', '/consoles/gba/games/quest-advance');
    expect(within(list).getAllByText(/Also on/)).toHaveLength(1);
  });
});
