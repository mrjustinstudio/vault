import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, NavLink, Navigate, Route, Routes, useLocation } from 'react-router';
import { api } from './api.js';
import Logo from './Logo.jsx';
import { applyTheme, savedTheme, storeTheme } from './theme.js';
import {
  AccountIcon,
  ChevronIcon,
  CloseIcon,
  ConsolesIcon,
  HomeIcon,
  LogsIcon,
  MenuIcon,
  MoonIcon,
  MyGamesIcon,
  ProfilesIcon,
  SearchIcon,
  SettingsIcon,
  SignOutIcon,
  InfoIcon,
  SunIcon,
  TimelineIcon,
} from './icons.jsx';
import { savedSidebar, storeSidebar } from './sidebar.js';
import Setup from './pages/Setup.jsx';
import Login from './pages/Login.jsx';
import ChangePassword from './pages/ChangePassword.jsx';
import Home from './pages/Home.jsx';
import More from './pages/More.jsx';
import Users from './pages/Users.jsx';
import Logs from './pages/Logs.jsx';
import Settings, { GeneralSettings } from './pages/Settings.jsx';
import Connections from './pages/Connections.jsx';
import DataCard from './pages/DataCard.jsx';
import Timeline from './pages/Timeline.jsx';
import Consoles from './pages/Consoles.jsx';
import ConsolePage from './pages/ConsolePage.jsx';
import GamePage from './pages/GamePage.jsx';
import Search from './pages/Search.jsx';
import MyGames from './pages/MyGames.jsx';
import Account from './pages/Account.jsx';
import SeriesPage from './pages/SeriesPage.jsx';
import Year from './pages/Year.jsx';
import Company from './pages/Company.jsx';
import Credits from './pages/Credits.jsx';

function Wordmark() {
  return (
    <span className="flex items-center gap-2 text-copper">
      <Logo />
      <span className="text-xl font-semibold tracking-tight text-ink">The Vault</span>
    </span>
  );
}

function Shell({ title, children }) {
  return (
    <div className="flex min-h-screen items-center justify-center px-4">
      <div className="w-full max-w-sm">
        <div className="mb-6 flex justify-center">
          <Wordmark />
        </div>
        <div className="card">
          <h2 className="mb-4 text-lg font-medium">{title}</h2>
          {children}
        </div>
      </div>
    </div>
  );
}

// Every page in the menu, with the icon the narrow sidebar shows.
function menuLinks(user) {
  return [
    { to: '/', label: 'Home', end: true, Icon: HomeIcon },
    { to: '/timeline', label: 'Timeline', Icon: TimelineIcon },
    { to: '/consoles', label: 'Consoles', Icon: ConsolesIcon },
    { to: '/search', label: 'Search', Icon: SearchIcon },
    { to: '/mine', label: 'My games', Icon: MyGamesIcon },
    ...(user.is_admin
      ? [
          { to: '/users', label: 'Profiles', Icon: ProfilesIcon },
          { to: '/settings', label: 'Settings', Icon: SettingsIcon },
          { to: '/logs', label: 'Logs', Icon: LogsIcon },
        ]
      : []),
    { to: '/account', label: 'My account', Icon: AccountIcon },
  ];
}

// One row of the menu: 44 px tall at least, so it's easy to tap.
const itemClass = (narrow, active = false) =>
  `flex min-h-[44px] w-full items-center gap-3 rounded-md text-sm ${narrow ? 'justify-center px-0' : 'px-3'} ${
    active ? 'bg-raised text-copper' : 'text-muted hover:bg-raised hover:text-ink'
  }`;

function Label({ narrow, children }) {
  return <span className={narrow ? 'sr-only' : 'truncate'}>{children}</span>;
}

function MenuItems({ links, narrow = false, onPick }) {
  return (
    <ul className="space-y-1">
      {links.map(({ to, label, end, Icon }) => (
        <li key={to}>
          <NavLink
            to={to}
            end={end}
            onClick={onPick}
            title={narrow ? label : undefined}
            className={({ isActive }) => itemClass(narrow, isActive)}
          >
            <Icon />
            <Label narrow={narrow}>{label}</Label>
          </NavLink>
        </li>
      ))}
    </ul>
  );
}

function ThemeButton({ theme, onChange, narrow = false }) {
  const next = theme === 'dark' ? 'light' : 'dark';
  const label = next === 'light' ? 'Light theme' : 'Dark theme';
  return (
    <button
      type="button"
      className={itemClass(narrow)}
      onClick={() => onChange(next)}
      aria-label={next === 'light' ? 'Switch to the light theme' : 'Switch to the dark theme'}
      title={narrow ? label : undefined}
    >
      {next === 'light' ? <SunIcon /> : <MoonIcon />}
      <Label narrow={narrow}>{label}</Label>
    </button>
  );
}

// Who's signed in, the theme and signing out: the foot of the menu.
function MenuFoot({ user, theme, onTheme, onSignOut, narrow = false }) {
  const name = user.display_name || user.username;
  return (
    <div className="space-y-1 border-t border-line p-2">
      <p className={narrow ? 'sr-only' : 'truncate px-3 py-1 text-sm text-muted'}>Signed in as {name}</p>
      <ThemeButton theme={theme} onChange={onTheme} narrow={narrow} />
      <NavLink
        to="/credits"
        className={({ isActive }) => itemClass(narrow, isActive)}
        title={narrow ? 'Sources and credits' : undefined}
      >
        <InfoIcon />
        <Label narrow={narrow}>Sources and credits</Label>
      </NavLink>
      <button type="button" className={itemClass(narrow)} onClick={onSignOut} title={narrow ? 'Sign out' : undefined}>
        <SignOutIcon />
        <Label narrow={narrow}>Sign out</Label>
      </button>
    </div>
  );
}

// Wide screens: a sidebar that can shrink to a rail of icons.
function Sidebar({ links, narrow, onToggle, foot }) {
  return (
    <aside
      className={`sticky top-0 hidden h-screen shrink-0 flex-col border-r border-line bg-panel md:flex ${
        narrow ? 'w-[4.5rem]' : 'w-60'
      }`}
    >
      <div className={`flex items-center gap-2 p-3 ${narrow ? 'flex-col' : ''}`}>
        <Link to="/" aria-label="The Vault, home" className="flex min-h-[44px] items-center text-copper">
          {narrow ? <Logo /> : <Wordmark />}
        </Link>
        <button
          type="button"
          className={`flex h-11 w-11 items-center justify-center rounded-md text-muted hover:bg-raised hover:text-ink ${
            narrow ? '' : 'ml-auto'
          }`}
          aria-label={narrow ? 'Expand sidebar' : 'Collapse sidebar'}
          aria-expanded={!narrow}
          aria-controls="vault-sidebar"
          title={narrow ? 'Expand sidebar' : 'Collapse sidebar'}
          onClick={onToggle}
        >
          <ChevronIcon direction={narrow ? 'right' : 'left'} />
        </button>
      </div>
      <nav id="vault-sidebar" aria-label="Main" className="flex-1 overflow-y-auto px-2 pb-2">
        <MenuItems links={links} narrow={narrow} />
      </nav>
      {foot(narrow)}
    </aside>
  );
}

const FOCUSABLE = 'a[href], button:not([disabled]), input, select, textarea, [tabindex]:not([tabindex="-1"])';

// Phones: the menu slides in from the left over a dimmed page. Tapping the
// backdrop, Esc, the close button or a link closes it; while it's open,
// focus stays inside it and the page behind doesn't scroll.
function Drawer({ open, onClose, returnFocusTo, children }) {
  const panel = useRef(null);

  useEffect(() => {
    if (!open) return undefined;
    const before = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    const items = () => [...panel.current.querySelectorAll(FOCUSABLE)];
    items()[0]?.focus();
    const onKey = (e) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        onClose();
        return;
      }
      if (e.key !== 'Tab') return;
      const all = items();
      if (all.length === 0) return;
      const first = all[0];
      const last = all[all.length - 1];
      const inside = panel.current.contains(document.activeElement);
      if (e.shiftKey && (document.activeElement === first || !inside)) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && (document.activeElement === last || !inside)) {
        e.preventDefault();
        first.focus();
      }
    };
    document.addEventListener('keydown', onKey);
    const opener = returnFocusTo.current;
    return () => {
      document.removeEventListener('keydown', onKey);
      document.body.style.overflow = before;
      opener?.focus();
    };
  }, [open, onClose, returnFocusTo]);

  if (!open) return null;
  return (
    <div className="fixed inset-0 z-40 md:hidden">
      <div className="drawer-backdrop absolute inset-0 bg-black/60" data-testid="menu-backdrop" onClick={onClose} />
      <div
        ref={panel}
        id="vault-menu"
        role="dialog"
        aria-modal="true"
        aria-label="Menu"
        className="drawer-panel absolute inset-y-0 left-0 flex w-72 max-w-[85vw] flex-col overflow-y-auto border-r border-line bg-panel pb-[env(safe-area-inset-bottom)]"
      >
        {children}
      </div>
    </div>
  );
}

export default function App() {
  const [state, setState] = useState(null);
  const [error, setError] = useState(null);
  const [theme, setTheme] = useState(savedTheme);
  const [narrow, setNarrow] = useState(savedSidebar);
  const [menuOpen, setMenuOpen] = useState(false);
  const menuButton = useRef(null);
  const location = useLocation();

  const refresh = useCallback(async () => {
    try {
      setState(await api('/auth/status'));
      setError(null);
    } catch (e) {
      setError(e.message);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  useEffect(() => {
    applyTheme(theme);
  }, [theme]);

  // A new page closes the phone menu.
  useEffect(() => {
    setMenuOpen(false);
  }, [location.pathname, location.search]);

  // Turning a phone or widening the window past the phone size closes it too.
  useEffect(() => {
    if (!menuOpen || typeof window.matchMedia !== 'function') return undefined;
    const wide = window.matchMedia('(min-width: 768px)');
    const onChange = (e) => e.matches && setMenuOpen(false);
    wide.addEventListener?.('change', onChange);
    return () => wide.removeEventListener?.('change', onChange);
  }, [menuOpen]);

  const closeMenu = useCallback(() => setMenuOpen(false), []);

  const changeTheme = (next) => {
    storeTheme(next);
    setTheme(next);
  };

  const toggleSidebar = () => {
    storeSidebar(!narrow);
    setNarrow(!narrow);
  };

  const signOut = async () => {
    setMenuOpen(false);
    await api('/auth/logout', { method: 'POST' }).catch(() => {});
    refresh();
  };

  if (error && !state) {
    return (
      <Shell title="Can't reach The Vault">
        <p className="text-sm text-muted">{error}</p>
        <button className="btn mt-4" onClick={refresh}>Try again</button>
      </Shell>
    );
  }
  if (!state) return <p className="p-8 text-muted">Loading…</p>;

  if (state.setup_needed) {
    return (
      <Shell title="Make your admin profile">
        <Setup onDone={refresh} />
      </Shell>
    );
  }
  const user = state.user;
  if (!user) {
    return (
      <Shell title="Sign in">
        <Login onDone={refresh} />
      </Shell>
    );
  }
  if (user.must_change_password) {
    return (
      <Shell title="Choose your own password">
        <p className="mb-4 text-sm text-muted">
          Your password was set by an admin. Pick one only you know.
        </p>
        <ChangePassword onDone={refresh} />
      </Shell>
    );
  }

  const links = menuLinks(user);
  const foot = (isNarrow) => (
    <MenuFoot user={user} theme={theme} onTheme={changeTheme} onSignOut={signOut} narrow={isNarrow} />
  );

  return (
    <div className="min-h-screen md:flex">
      <Sidebar links={links} narrow={narrow} onToggle={toggleSidebar} foot={foot} />

      <div className="min-w-0 flex-1">
        {/* Phones: the name and the menu button along the top. */}
        <header className="sticky top-0 z-30 flex items-center gap-1 border-b border-line bg-panel px-2 py-1 md:hidden">
          <button
            ref={menuButton}
            type="button"
            className="flex h-11 w-11 items-center justify-center rounded-md text-ink hover:bg-raised"
            aria-label="Open menu"
            aria-expanded={menuOpen}
            aria-controls="vault-menu"
            onClick={() => setMenuOpen(true)}
          >
            <MenuIcon />
          </button>
          <Link to="/" aria-label="The Vault, home" className="flex min-h-[44px] items-center">
            <Wordmark />
          </Link>
        </header>

        <Drawer open={menuOpen} onClose={closeMenu} returnFocusTo={menuButton}>
          <div className="flex items-center gap-2 border-b border-line p-2 pl-3">
            <Wordmark />
            <button
              type="button"
              className="ml-auto flex h-11 w-11 items-center justify-center rounded-md text-muted hover:bg-raised hover:text-ink"
              aria-label="Close menu"
              onClick={closeMenu}
            >
              <CloseIcon />
            </button>
          </div>
          <nav aria-label="Pages" className="flex-1 p-2">
            <MenuItems links={links} onPick={closeMenu} />
          </nav>
          {foot(false)}
        </Drawer>

        <main className="mx-auto max-w-5xl px-4 pb-16 pt-6">
          <Routes>
            <Route path="/" element={<Home user={user} />} />
            <Route path="/more" element={<More user={user} onSignOut={signOut} />} />
            <Route path="/timeline" element={<Timeline />} />
            <Route path="/consoles" element={<Consoles />} />
            <Route path="/consoles/:slug" element={<ConsolePage />} />
            <Route path="/consoles/:slug/games/:game" element={<GamePage />} />
            <Route path="/search" element={<Search />} />
            <Route path="/series/:slug" element={<SeriesPage />} />
            <Route path="/years/:year" element={<Year />} />
            <Route path="/companies/:slug" element={<Company />} />
            <Route path="/account" element={<Account user={user} onDone={refresh} />} />
            <Route path="/mine" element={<MyGames />} />
            <Route path="/credits" element={<Credits />} />
            {user.is_admin && <Route path="/users" element={<Users me={user} />} />}
            {user.is_admin && (
              <Route path="/settings" element={<Settings />}>
                <Route index element={<Navigate to="general" replace />} />
                <Route path="general" element={<GeneralSettings />} />
                <Route path="connections" element={<Connections />} />
                <Route path="data" element={<DataCard />} />
              </Route>
            )}
            {user.is_admin && <Route path="/logs" element={<Logs />} />}
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </main>
      </div>
    </div>
  );
}
