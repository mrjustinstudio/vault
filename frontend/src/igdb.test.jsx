import { afterEach, describe, expect, it, vi } from 'vitest';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import App from './App.jsx';
import Connections from './pages/Connections.jsx';
import DataCard from './pages/DataCard.jsx';
import { playersLine, releaseLines, scoreLines } from './igdb.js';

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

afterEach(() => vi.unstubAllGlobals());

const details = {
  name: 'Mega Man',
  url: 'https://www.igdb.com/games/mega-man',
  how: 'name',
  summary: 'A robot fights robots.',
  storyline: 'Dr. Wily turns six robots bad.',
  first_release: '1987-12-17',
  scores: { critics: { score: 82, count: 4 }, players: { score: 77, count: 1 } },
  genres: ['Platform', 'Adventure'],
  themes: ['Science fiction'],
  modes: ['Single player'],
  perspectives: ['Side view'],
  developers: ['Capcom'],
  publishers: ['Capcom', 'Nintendo'],
  series: ['Mega Man'],
  releases: [
    { region: 'jp', date: 'Dec 17, 1987' },
    { region: 'na', date: 'Dec 1987' },
  ],
  players: { offline: 1, offline_coop: 0, online: 0, online_coop: 0 },
  videos: [{ name: 'Trailer', url: 'https://www.youtube.com/watch?v=dQw4w9WgXcQ' }],
  cover: { small: '/api/pictures/igdb/cover_small/co1abc.jpg', big: '/api/pictures/igdb/cover_big/co1abc.jpg' },
  screenshots: [
    { med: '/api/pictures/igdb/screenshot_med/sc1.jpg', big: '/api/pictures/igdb/screenshot_big/sc1.jpg' },
    { med: '/api/pictures/igdb/screenshot_med/sc2.jpg', big: '/api/pictures/igdb/screenshot_big/sc2.jpg' },
  ],
};

const megaMan = {
  slug: 'mega-man', title: 'Mega Man', variant: null,
  console: { slug: 'nes', name: 'Nintendo Entertainment System', short_name: 'NES' },
  other_names: [], regions: ['na', 'jp'], unlicensed: false, listed: true, source: 'No-Intro',
  mark: null, server: null, owned: false, wanted: false, request: null, server_games_mine: false,
  versions: [],
  igdb: details,
};

describe('IGDB on a game page', () => {
  it('groups related games from IGDB, linked to their pages', async () => {
    const snes = { slug: 'snes', name: 'Super Nintendo Entertainment System', short_name: 'SNES' };
    const nes = megaMan.console;
    mockFetch({
      ...signedIn,
      'GET /api/consoles/nes/games/mega-man': {
        ...megaMan,
        related: [
          { kind: 'remakes', games: [{ slug: 'mega-man-x', title: 'Mega Man X', variant: null, console: snes, cover: '/api/pictures/igdb/cover_small/cox.jpg' }] },
          { kind: 'similar', games: [{ slug: 'contra', title: 'Contra', variant: 'Rev 1', console: nes, cover: null }] },
        ],
      },
    });
    renderAt('/consoles/nes/games/mega-man');
    const section = await screen.findByRole('region', { name: 'Related games' });
    const remakes = within(section).getByRole('list', { name: 'Remakes' });
    expect(within(remakes).getByRole('link', { name: /Mega Man X/ })).toHaveAttribute('href', '/consoles/snes/games/mega-man-x');
    const similar = within(section).getByRole('list', { name: 'Similar games' });
    expect(within(similar).getByRole('link', { name: /Contra/ })).toHaveTextContent('Nintendo Entertainment System · Rev 1');
  });

  it('links makers and series to their pages, and the same game on other consoles', async () => {
    mockFetch({
      ...signedIn,
      'GET /api/consoles/nes/games/mega-man': {
        ...megaMan,
        igdb: { ...details, series: ['Mega Man', 'Rockman Classics'], links: { companies: { Capcom: 'capcom' }, series: { 'Mega Man': 'mega-man' } } },
        also_on: [
          { console: { slug: 'ps1', name: 'PlayStation', short_name: 'PS1' }, slug: 'mega-man', title: 'Mega Man', variant: null },
          { console: { slug: 'gb', name: 'Game Boy', short_name: 'GB' }, slug: 'mega-man-dr-wilys-revenge', title: "Mega Man: Dr. Wily's Revenge", variant: null },
        ],
      },
    });
    renderAt('/consoles/nes/games/mega-man');
    const developer = (await screen.findByText('Developer')).nextSibling;
    expect(within(developer).getByRole('link', { name: 'Capcom' })).toHaveAttribute('href', '/companies/capcom');
    const publishers = screen.getByText('Publishers').nextSibling;
    expect(publishers).toHaveTextContent('Capcom, Nintendo');
    expect(within(publishers).queryByRole('link', { name: 'Nintendo' })).not.toBeInTheDocument();
    const series = screen.getByText('Series').nextSibling;
    expect(within(series).getByRole('link', { name: 'Mega Man' })).toHaveAttribute('href', '/series/mega-man');
    expect(within(series).getByRole('link', { name: 'Rockman Classics' })).toHaveAttribute('href', '/search?q=Rockman%20Classics');
    const others = screen.getByRole('list', { name: 'The same game on other consoles' });
    expect(within(others).getByRole('link', { name: 'PlayStation' })).toHaveAttribute('href', '/consoles/ps1/games/mega-man');
    expect(within(others).getByRole('link', { name: 'Game Boy' }).parentElement).toHaveTextContent("Game Boy (Mega Man: Dr. Wily's Revenge)");
  });

  it('shows the details, cover, screenshots and trailers', async () => {
    mockFetch({ ...signedIn, 'GET /api/consoles/nes/games/mega-man': megaMan });
    renderAt('/consoles/nes/games/mega-man');
    expect(await screen.findByRole('heading', { name: 'Mega Man' })).toBeInTheDocument();
    expect(screen.getByRole('img', { name: 'Cover of Mega Man' })).toHaveAttribute('src', details.cover.big);
    expect(screen.getByText('A robot fights robots.')).toBeInTheDocument();
    expect(screen.getByText('Japan: Dec 17, 1987 · North America: Dec 1987')).toBeInTheDocument();
    expect(screen.getByText('Developer').nextSibling).toHaveTextContent('Capcom');
    expect(screen.getByText('Publishers').nextSibling).toHaveTextContent('Capcom, Nintendo');
    expect(screen.getByText('Platform, Adventure')).toBeInTheDocument();
    expect(screen.getByText('1 player')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Mega Man' })).toHaveAttribute('href', '/search?q=Mega%20Man');
    expect(screen.getByText('Critics 82 (4 reviews) · Players 77 (1 rating)')).toBeInTheDocument();
    const shots = screen.getByRole('region', { name: 'Screenshots' });
    expect(within(shots).getAllByRole('img')).toHaveLength(2);
    expect(within(shots).getByRole('link', { name: 'Screenshot 1 of Mega Man, larger' })).toHaveAttribute('href', details.screenshots[0].big);
    const trailer = screen.getByRole('link', { name: /Trailer/ });
    expect(trailer).toHaveAttribute('href', 'https://www.youtube.com/watch?v=dQw4w9WgXcQ');
    expect(trailer).toHaveAttribute('target', '_blank');
    expect(screen.getByRole('link', { name: 'IGDB.com' })).toHaveAttribute('href', details.url);
    expect(screen.getByText(/Details and pictures from/)).toBeInTheDocument();
  });

  it('goes without pictures while they are off, and says when IGDB names it differently', async () => {
    const plain = { ...megaMan, igdb: { ...details, cover: null, screenshots: [], how: 'other', name: 'Rockman' } };
    mockFetch({ ...signedIn, 'GET /api/consoles/nes/games/mega-man': plain });
    renderAt('/consoles/nes/games/mega-man');
    expect(await screen.findByText('A robot fights robots.')).toBeInTheDocument();
    expect(screen.queryByRole('img')).toBeNull();
    expect(screen.queryByRole('region', { name: 'Screenshots' })).toBeNull();
    expect(screen.getByText(/Details from/)).toHaveTextContent("where it's called Rockman");
  });

  it('says when the details were found by a similar name', async () => {
    const near = { ...megaMan, igdb: { ...details, how: 'near', name: 'Mega Man: The Robot Wars' } };
    mockFetch({ ...signedIn, 'GET /api/consoles/nes/games/mega-man': near });
    renderAt('/consoles/nes/games/mega-man');
    expect(await screen.findByText('A robot fights robots.')).toBeInTheDocument();
    expect(screen.getByText(/pictures from/)).toHaveTextContent('matched by a similar name: Mega Man: The Robot Wars.');
  });

  it('shows the page as before when IGDB has nothing', async () => {
    mockFetch({ ...signedIn, 'GET /api/consoles/nes/games/mega-man': { ...megaMan, igdb: null } });
    renderAt('/consoles/nes/games/mega-man');
    expect(await screen.findByRole('heading', { name: 'Mega Man' })).toBeInTheDocument();
    expect(screen.queryByText(/IGDB/)).toBeNull();
    expect(screen.queryByRole('heading', { name: 'About the game' })).toBeNull();
  });
});

describe('IGDB text', () => {
  it('says how many can play', () => {
    expect(playersLine({ players: { offline: 4, offline_coop: 2, online: 8, online_coop: 0 }, modes: [] })).toBe(
      '1–4 players, co-op for 2, 8 online',
    );
    expect(playersLine({ players: null, modes: ['Single player', 'Multiplayer'] })).toBe('Single player, Multiplayer');
  });

  it('writes scores and release dates', () => {
    expect(scoreLines({ critics: null, players: { score: 90, count: 2 } })).toEqual(['Players 90 (2 ratings)']);
    expect(scoreLines(null)).toEqual([]);
    expect(releaseLines([{ region: 'world', date: '1990' }, { region: 'Australia', date: 'Q4 1991' }, { region: null, date: 'TBD' }])).toEqual([
      'Worldwide: 1990',
      'Australia: Q4 1991',
      'TBD',
    ]);
  });
});

describe('IGDB covers in a game list', () => {
  it('puts a small cover beside each game that has one', async () => {
    const nes = {
      slug: 'nes', name: 'Nintendo Entertainment System', short_name: 'NES', kind: 'home', generation: 3,
      media: 'Cartridge', maker: { name: 'Nintendo', slug: 'nintendo' }, released: '1983-07-15', releases: [],
      discontinued: null, end_status: 'ended', units_sold: null, intro: null, wikipedia_url: null, picture: null,
      before: null, after: null, same_maker: [], games: { all: 2, na: 2, eu: 0, jp: 0, unlicensed: 0 },
    };
    const games = [
      { slug: 'mega-man', title: 'Mega Man', regions: ['na'], unlicensed: false, versions: 1, cover: '/api/pictures/igdb/cover_small/co1abc.jpg' },
      { slug: 'tetris', title: 'Tetris', regions: ['na'], unlicensed: false, versions: 1, cover: null },
    ];
    mockFetch({
      ...signedIn,
      'GET /api/consoles/nes': nes,
      'GET /api/consoles/nes/games?region=all': {
        console: { slug: 'nes', name: 'Nintendo Entertainment System', short_name: 'NES' },
        total: 2, offset: 0, limit: 100, letters: { M: 1, T: 1 }, counts: nes.games, games,
      },
    });
    const { container } = renderAt('/consoles/nes');
    const list = await screen.findByRole('region', { name: 'Games' });
    const mega = await within(list).findByRole('link', { name: /Mega Man/ });
    expect(mega.querySelector('img')).toHaveAttribute('src', games[0].cover);
    const tetris = within(list).getByRole('link', { name: /Tetris/ });
    expect(tetris.querySelector('img')).toBeNull();
    expect(tetris.querySelector('[aria-hidden="true"]')).not.toBeNull();
    expect(container.querySelectorAll('img[alt=""]')).toHaveLength(1);
  });
});

const none = { url: null, url_from: null, key_set: false, key_from: null, ready: false };
const noIgdb = { client_id: null, client_id_from: null, key_set: false, key_from: null, ready: false };

describe('IGDB on Settings', () => {
  it('saves the Twitch Client ID and secret without ever showing the secret', async () => {
    const saved = {
      arcadarr: none, requestarr: none, contact: { value: null, from: null },
      igdb: { client_id: 'abcdefghij0123456789klmnopqrst', client_id_from: 'page', key_set: true, key_from: 'page', ready: true },
      detail: 'Twitch took the Client ID and secret, and IGDB answered. Saved. Game details are loading now.',
    };
    const fetchMock = mockFetch({
      'GET /api/connections': { arcadarr: none, requestarr: none, contact: { value: null, from: null }, igdb: noIgdb },
      'PUT /api/connections/igdb': () => reply(200, saved),
    });
    render(<Connections />);
    const user = userEvent.setup();
    const card = await screen.findByRole('region', { name: 'IGDB (Twitch)' });
    const form = within(card).getByRole('form', { name: 'IGDB (Twitch) connection' });
    const id = within(form).getByLabelText('Client ID');
    expect(id).toHaveAttribute('type', 'text');
    expect(within(form).getByLabelText('Client secret')).toHaveAttribute('type', 'password');
    await user.type(id, 'abcdefghij0123456789klmnopqrst');
    await user.type(within(form).getByLabelText('Client secret'), 'pasted-secret-0123');
    await user.click(within(form).getByRole('button', { name: 'Save' }));
    expect(await within(card).findByRole('status')).toHaveTextContent('Game details are loading now.');
    expect(bodyOf(fetchMock, 'PUT', '/api/connections/igdb')).toEqual({
      client_id: 'abcdefghij0123456789klmnopqrst',
      client_secret: 'pasted-secret-0123',
    });
    expect(within(card).getByText('abcdefghij0123456789klmnopqrst')).toBeInTheDocument();
    expect(within(card).getByText('Saved (hidden)')).toBeInTheDocument();
    expect(screen.queryByText(/pasted-secret/)).toBeNull();
  });

  it('shows matches per console and switches pictures on', async () => {
    const counts = {
      consoles: 1, games: 700, matched: 650, igdb_games: 640,
      per_console: [
        { name: 'Nintendo Entertainment System', games: 700, matched: 650, near: 0, platforms: ['Nintendo Entertainment System', 'Family Computer'] },
        { name: 'Fairchild Channel F', games: 29, matched: 20, near: 17, platforms: ['Fairchild Channel F'] },
      ],
    };
    const run = { id: 3, started_at: '2026-12-12T20:00:00+00:00', finished_at: '2026-12-12T20:03:00+00:00', ok: true, stage: 'Done', counts, problems: [], error: null };
    let pictures = false;
    const status = () =>
      reply(200, {
        reference: { running: false, last: null, last_ok: null },
        igdb: { running: false, last: run, last_ok: run, igdb_set: true, pictures, cache: { files: pictures ? 2 : 0, bytes: pictures ? 51200 : 0 } },
        totals: { consoles: 66, companies: 0, series: 0, pictures: 0, games: 700, versions: 900, with_details: 650 },
        refresh_days: 7,
      });
    const fetchMock = mockFetch({
      'GET /api/data/status': status,
      'PUT /api/data/igdb/pictures': (init) => {
        pictures = JSON.parse(init.body).on;
        return reply(200, { pictures, cache: { files: 0, bytes: 0 } });
      },
    });
    render(<MemoryRouter><DataCard /></MemoryRouter>);
    const user = userEvent.setup();
    const card = await screen.findByRole('region', { name: 'Game details from IGDB' });
    expect(within(card).getByText('650 of 700 games have details')).toBeInTheDocument();
    expect(within(card).getByText(/650 of 700 \(IGDB: Nintendo Entertainment System, Family Computer\)/)).toBeInTheDocument();
    expect(within(card).getByText(/20 of 29, 17 by a similar name \(IGDB: Fairchild Channel F\)/)).toBeInTheDocument();
    const pics = screen.getByRole('region', { name: 'Pictures from IGDB' });
    expect(within(pics).getByText('Pictures are off.')).toBeInTheDocument();
    await user.click(within(pics).getByRole('button', { name: 'Turn pictures on' }));
    expect(bodyOf(fetchMock, 'PUT', '/api/data/igdb/pictures')).toEqual({ on: true });
    expect(await within(pics).findByText('Pictures are on.')).toBeInTheDocument();
    expect(within(pics).getByText('Saved here: 2 pictures, 50 KB')).toBeInTheDocument();
    expect(within(pics).getByRole('button', { name: 'Empty the picture cache' })).toBeInTheDocument();
  });
});
