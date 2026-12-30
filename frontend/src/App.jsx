import { Suspense, useCallback, useEffect, useRef, useState } from 'react';
import { N, browserLanguage, currentLanguage, setLanguage, t, tp, useLanguage } from './i18n.js';
import { Link, NavLink, Navigate, Route, Routes, useLocation, useNavigate } from 'react-router';
import { api } from './api.js';
import AccountMenu, { Shortcuts } from './AccountMenu.jsx';
import { isTyping } from './keyboard.js';
import Logo from './Logo.jsx';
import { applyTheme, resolveTheme, savedChoice, storeChoice, watchSystemTheme } from './theme.js';
import {
  AccountIcon,
  ChevronIcon,
  CloseIcon,
  ConsolesIcon,
  HomeIcon,
  MenuIcon,
  MyGamesIcon,
  OwnIcon,
  ForYouIcon,
  ListsIcon,
  PlayIcon,
  UsersIcon,
  SearchIcon,
  SettingsIcon,
  InfoIcon,
  SystemIcon,
  TimelineIcon,
} from './icons.jsx';
import { savedSidebar, storeSidebar } from './sidebar.js';
import Setup from './pages/Setup.jsx';
import Login from './pages/Login.jsx';
import ChangePassword from './pages/ChangePassword.jsx';
import Home from './pages/Home.jsx';
import UpdateBanner from './UpdateBanner.jsx';
import { ConnectionBanner, ErrorCard, Loading, NotAllowed, ToastProvider } from './states.jsx';
import { UserContext } from './user.js';
import { lazyPage } from './lazyPage.js';
import PageLoadProblem from './PageLoadProblem.jsx';

// Each page's code loads when the page is first opened, so the first visit
// downloads only the app's frame and that page. The sign-in pages and Home
// come with the frame: they're what opens first.
const More = lazyPage(() => import('./pages/More.jsx'));
const Users = lazyPage(() => import('./pages/Users.jsx'));
const Logs = lazyPage(() => import('./pages/Logs.jsx'));
const Events = lazyPage(() => import('./pages/Events.jsx'));
const System = lazyPage(() => import('./pages/System.jsx'));
const Tasks = lazyPage(() => import('./pages/Tasks.jsx'));
const Updates = lazyPage(() => import('./pages/Updates.jsx'));
const Settings = lazyPage(() => import('./pages/Settings.jsx'));
const GeneralSettings = lazyPage(() => import('./pages/Settings.jsx').then((m) => ({ default: m.GeneralSettings })));
const Connections = lazyPage(() => import('./pages/Connections.jsx'));
const DataCard = lazyPage(() => import('./pages/DataCard.jsx'));
const Timeline = lazyPage(() => import('./pages/Timeline.jsx'));
const Consoles = lazyPage(() => import('./pages/Consoles.jsx'));
const ConsolePage = lazyPage(() => import('./pages/ConsolePage.jsx'));
const GamePage = lazyPage(() => import('./pages/GamePage.jsx'));
const Search = lazyPage(() => import('./pages/Search.jsx'));
const MyGames = lazyPage(() => import('./pages/MyGames.jsx'));
const Play = lazyPage(() => import('./pages/Play.jsx'));
const Own = lazyPage(() => import('./pages/Own.jsx'));
const Rate = lazyPage(() => import('./pages/Rate.jsx'));
const ForYou = lazyPage(() => import('./pages/ForYou.jsx'));
const Lists = lazyPage(() => import('./pages/Lists.jsx'));
const Import = lazyPage(() => import('./pages/Import.jsx'));
const Account = lazyPage(() => import('./pages/Account.jsx'));
const SeriesPage = lazyPage(() => import('./pages/SeriesPage.jsx'));
const Year = lazyPage(() => import('./pages/Year.jsx'));
const Company = lazyPage(() => import('./pages/Company.jsx'));
const Credits = lazyPage(() => import('./pages/Credits.jsx'));
const Privacy = lazyPage(() => import('./pages/Privacy.jsx'));
const NotFound = lazyPage(() => import('./pages/NotFound.jsx'));
const Backups = lazyPage(() => import('./pages/Backups.jsx'));
const Status = lazyPage(() => import('./pages/Status.jsx'));
const ApiKeys = lazyPage(() => import('./pages/ApiKeys.jsx'));

function Wordmark() {
  return (
    <span className="flex items-center gap-2 text-copper">
      <Logo />
      <span className="text-xl font-semibold tracking-tight text-ink">The Vault</span>
    </span>
  );
}

// Sign-in, setup and the first password: one main area with the page's
// title as its h1, like every other page.
function Shell({ title, children }) {
  return (
    <main className="flex min-h-screen items-center justify-center px-4">
      <div className="w-full max-w-sm">
        <div className="mb-6 flex justify-center">
          <Wordmark />
        </div>
        <div className="card">
          <h1 className="mb-4 text-lg font-medium">{title}</h1>
          {children}
        </div>
      </div>
    </main>
  );
}

// Every page in the menu, with the icon the narrow sidebar shows: each
// person's own pages first, then an Admin section only admins see
// (DESIGN-RULES.md, C1). ``badge`` is the count on System.
function menuLinks(user, badge = 0) {
  const main = [
    { to: '/', label: t('Home'), end: true, Icon: HomeIcon },
    { to: '/timeline', label: t('Timeline'), Icon: TimelineIcon },
    { to: '/consoles', label: t('Consoles'), Icon: ConsolesIcon },
    { to: '/search', label: t('Search'), Icon: SearchIcon },
    { to: '/lists', label: t('Lists'), Icon: ListsIcon },
    { to: '/own', label: t('Do we already own this?'), Icon: OwnIcon },
    { to: '/mine', label: t('My games'), Icon: MyGamesIcon },
    { to: '/play', label: t('What should we play?'), Icon: PlayIcon },
    { to: '/for-you', label: t('For you'), Icon: ForYouIcon },
    { to: '/account', label: t('My account'), Icon: AccountIcon },
  ];
  const admin = user.is_admin
    ? [
        { to: '/users', label: t('Users'), Icon: UsersIcon },
        { to: '/settings', label: t('Settings'), Icon: SettingsIcon },
        { to: '/system', label: t('System'), Icon: SystemIcon, badge },
      ]
    : [];
  return { main, admin };
}

// For admins: how many System things need a look (checks with a problem,
// plus a new version), asked when the app opens, every few minutes, and
// whenever a System page opens.
const BADGE_EVERY = 5 * 60 * 1000;
function useSystemBadge(isAdmin, pathname) {
  const [count, setCount] = useState(0);
  const onSystem = pathname.startsWith('/system');
  useEffect(() => {
    if (!isAdmin) return undefined;
    let live = true;
    const ask = () =>
      api('/system/badge')
        .then((b) => live && setCount(b.count))
        .catch(() => {});
    ask();
    const timer = setInterval(ask, BADGE_EVERY);
    return () => {
      live = false;
      clearInterval(timer);
    };
  }, [isAdmin, onSystem]);
  return isAdmin ? count : 0;
}

// One row of the menu: 44 px tall at least, so it's easy to tap.
const itemClass = (narrow, active = false) =>
  `flex min-h-[44px] w-full items-center gap-3 rounded-md text-sm ${narrow ? 'justify-center px-0' : 'px-3'} ${
    active ? 'bg-raised text-copper' : 'text-muted hover:bg-raised hover:text-ink'
  }`;

function Label({ narrow, children }) {
  return <span className={narrow ? 'sr-only' : 'truncate'}>{children}</span>;
}

function Badge({ count, narrow }) {
  if (!count) return null;
  const words = tp(count, '{n} thing needs a look', '{n} things need a look');
  if (narrow) {
    return (
      <span className="absolute right-3 top-2 h-2.5 w-2.5 rounded-full bg-copper" aria-hidden="true" title={words} />
    );
  }
  return (
    <span className="ml-auto rounded-full bg-copper px-2 text-xs font-semibold leading-5 text-oncopper" aria-hidden="true">
      {count}
    </span>
  );
}

function MenuList({ links, narrow, onPick }) {
  return (
    <ul className="space-y-1">
      {links.map(({ to, label, end, Icon, badge }) => {
        const spoken = badge ? tp(badge, '{label}, {n} thing needs a look', '{label}, {n} things need a look', { label }) : undefined;
        return (
          <li key={to}>
            <NavLink
              to={to}
              end={end}
              onClick={onPick}
              title={narrow ? spoken || label : undefined}
              aria-label={spoken}
              className={({ isActive }) => `${itemClass(narrow, isActive)} relative`}
            >
              <Icon />
              <Label narrow={narrow}>{label}</Label>
              <Badge count={badge} narrow={narrow} />
            </NavLink>
          </li>
        );
      })}
    </ul>
  );
}

function MenuItems({ links, narrow = false, onPick }) {
  return (
    <>
      <MenuList links={links.main} narrow={narrow} onPick={onPick} />
      {links.admin.length > 0 && (
        <div role="group" aria-labelledby={narrow ? undefined : 'menu-admin'} aria-label={narrow ? t('Admin') : undefined} className="mt-4">
          {narrow ? (
            <hr className="mx-2 mb-3 border-line" />
          ) : (
            <p id="menu-admin" className="mb-1 px-3 text-xs font-medium uppercase tracking-wider text-muted">
              {t('Admin')}
            </p>
          )}
          <MenuList links={links.admin} narrow={narrow} onPick={onPick} />
        </div>
      )}
    </>
  );
}

// The foot of the menu: where the facts come from. Who's signed in, the
// theme, the language and signing out are in the account menu at the top
// right (DESIGN-RULES.md, B1.4).
function MenuFoot({ narrow = false }) {
  return (
    <div className="space-y-1 border-t border-line p-2">
      <NavLink
        to="/credits"
        className={({ isActive }) => itemClass(narrow, isActive)}
        title={narrow ? t('Sources and credits') : undefined}
      >
        <InfoIcon />
        <Label narrow={narrow}>{t('Sources and credits')}</Label>
      </NavLink>
    </div>
  );
}

// The bar along the top. Phones: the menu button and the name. Wide screens:
// a search box. Both: the account menu at the right (DESIGN-RULES.md, B1.4).
function TopBar({ searchBox, menu, phoneMenu }) {
  const navigate = useNavigate();
  // The front page and the search page have their own big search box.
  const { pathname } = useLocation();
  const ownBox = pathname === '/' || pathname === '/search';
  const submit = (e) => {
    e.preventDefault();
    const q = String(new FormData(e.currentTarget).get('q') || '').trim();
    navigate(q ? `/search?q=${encodeURIComponent(q)}` : '/search');
  };
  return (
    <header className="sticky top-0 z-30 flex items-center gap-1 border-b border-line bg-panel px-2 py-1 md:gap-3 md:px-4">
      <div className="flex items-center gap-1 md:hidden">
        {phoneMenu}
        <Link to="/" aria-label={t('The Vault, home')} className="flex min-h-[44px] items-center">
          <Wordmark />
        </Link>
      </div>
      {!ownBox && (
        <form role="search" onSubmit={submit} className="hidden max-w-md flex-1 items-center md:flex">
          <input
            ref={searchBox}
            name="q"
            type="search"
            className="field"
            placeholder={t('Search games, consoles, series and companies')}
            aria-label={t('Search The Vault')}
            title={t('Search (press /)')}
          />
        </form>
      )}
      <div className="ml-auto">{menu}</div>
    </header>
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
        <Link to="/" aria-label={t('The Vault, home')} className="flex min-h-[44px] items-center text-copper">
          {narrow ? <Logo /> : <Wordmark />}
        </Link>
        <button
          type="button"
          className={`flex h-11 w-11 items-center justify-center rounded-md text-muted hover:bg-raised hover:text-ink ${
            narrow ? '' : 'ml-auto'
          }`}
          aria-label={narrow ? t('Expand sidebar') : t('Collapse sidebar')}
          aria-expanded={!narrow}
          aria-controls="vault-sidebar"
          title={narrow ? t('Expand sidebar') : t('Collapse sidebar')}
          onClick={onToggle}
        >
          <ChevronIcon direction={narrow ? 'right' : 'left'} />
        </button>
      </div>
      <nav id="vault-sidebar" aria-label={t('Main')} className="flex-1 overflow-y-auto px-2 pb-2">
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
        aria-label={t('Menu')}
        className="drawer-panel absolute inset-y-0 left-0 flex w-72 max-w-[85vw] flex-col overflow-y-auto border-r border-line bg-panel pb-[env(safe-area-inset-bottom)]"
      >
        {children}
      </div>
    </div>
  );
}

function VaultApp() {
  const [state, setState] = useState(null);
  const [error, setError] = useState(null);
  // System (the default), Light or Dark, and the theme that shows.
  const [themeChoice, setThemeChoice] = useState(savedChoice);
  const [theme, setTheme] = useState(() => resolveTheme(savedChoice()));
  const [narrow, setNarrow] = useState(savedSidebar);
  const [menuOpen, setMenuOpen] = useState(false);
  const menuButton = useRef(null);
  const location = useLocation();
  const badge = useSystemBadge(Boolean(state && state.user && state.user.is_admin), location.pathname);

  const refresh = useCallback(async () => {
    try {
      setState(await api('/auth/status'));
      setError(null);
    } catch (e) {
      setError(e);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  // The pages follow the signed-in person's language (My account), else
  // the browser's; the words draw again when it changes.
  useLanguage();
  const wanted = state?.user ? state.user.language || browserLanguage() : null;
  useEffect(() => {
    if (wanted && wanted !== currentLanguage()) setLanguage(wanted, { remember: true });
  }, [wanted]);

  useEffect(() => {
    applyTheme(theme);
  }, [theme]);

  // System follows the device while the page is open.
  useEffect(
    () => (themeChoice === 'system' ? watchSystemTheme(() => setTheme(resolveTheme('system'))) : undefined),
    [themeChoice],
  );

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

  const chooseTheme = (choice) => {
    setThemeChoice(choice);
    setTheme(storeChoice(choice));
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

  // ? opens the list of shortcuts and / goes to the search box, except
  // while typing in a box or with Ctrl, Alt or Cmd held.
  const [shortcuts, setShortcuts] = useState(false);
  const searchBox = useRef(null);
  const signedIn = Boolean(state?.user);
  useEffect(() => {
    if (!signedIn) return undefined;
    const onKey = (e) => {
      if (e.ctrlKey || e.metaKey || e.altKey || isTyping(e.target)) return;
      if (e.key === '?') {
        e.preventDefault();
        setShortcuts(true);
      } else if (e.key === '/') {
        // The bar's box, or the page's own on the front and search pages.
        const box = searchBox.current || document.querySelector('main input[type="search"]');
        if (box) {
          e.preventDefault();
          box.focus();
        }
      }
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [signedIn]);
  const closeShortcuts = useCallback(() => setShortcuts(false), []);

  if (error && !state) {
    return (
      <Shell title={t("Can't reach The Vault")}>
        <ErrorCard message={error.message} details={error.details} onRetry={refresh} className="border-0 p-0" />
      </Shell>
    );
  }
  if (!state) {
    return (
      <div className="mx-auto max-w-5xl p-8">
        <Loading />
      </div>
    );
  }

  if (state.setup_needed) {
    return (
      <Shell title={t('Make your admin account')}>
        <Setup onDone={refresh} />
      </Shell>
    );
  }
  const user = state.user;
  if (!user) {
    return (
      <Shell title={t('Sign in')}>
        <Login onDone={refresh} />
      </Shell>
    );
  }
  if (user.must_change_password) {
    return (
      <Shell title={t('Choose your own password')}>
        <p className="mb-4 text-sm text-muted">
          {t('Your password was set by an admin. Pick one only you know.')}
        </p>
        <ChangePassword onDone={refresh} />
      </Shell>
    );
  }

  const links = menuLinks(user, badge);
  const foot = (isNarrow) => <MenuFoot narrow={isNarrow} />;
  const accountMenu = (
    <AccountMenu
      user={user}
      themeChoice={themeChoice}
      onTheme={chooseTheme}
      onSignOut={signOut}
      onLanguage={refresh}
      onShortcuts={() => setShortcuts(true)}
    />
  );

  return (
    <UserContext.Provider value={user}>
    <div className="min-h-screen md:flex">
      <Sidebar links={links} narrow={narrow} onToggle={toggleSidebar} foot={foot} />

      <div className="min-w-0 flex-1">
        <ConnectionBanner />
        <TopBar
          searchBox={searchBox}
          menu={accountMenu}
          phoneMenu={
            <button
              ref={menuButton}
              type="button"
              className="flex h-11 w-11 items-center justify-center rounded-md text-ink hover:bg-raised"
              aria-label={t('Open menu')}
              aria-expanded={menuOpen}
              aria-controls="vault-menu"
              onClick={() => setMenuOpen(true)}
            >
              <MenuIcon />
            </button>
          }
        />

        <Drawer open={menuOpen} onClose={closeMenu} returnFocusTo={menuButton}>
          <div className="flex items-center gap-2 border-b border-line p-2 pl-3">
            <Wordmark />
            <button
              type="button"
              className="ml-auto flex h-11 w-11 items-center justify-center rounded-md text-muted hover:bg-raised hover:text-ink"
              aria-label={t('Close menu')}
              onClick={closeMenu}
            >
              <CloseIcon />
            </button>
          </div>
          <nav aria-label={t('Pages')} className="flex-1 p-2">
            <MenuItems links={links} onPick={closeMenu} />
          </nav>
          {foot(false)}
        </Drawer>

        <main className="mx-auto max-w-5xl px-4 pb-16 pt-6">
          {user.is_admin && <UpdateBanner />}
          <PageLoadProblem where={location.pathname}>
            <Suspense fallback={<Loading />}>
              <Routes>
                <Route path="/" element={<Home user={user} />} />
                <Route path="/more" element={<More user={user} />} />
                <Route path="/timeline" element={<Timeline />} />
                <Route path="/consoles" element={<Consoles />} />
                <Route path="/consoles/:slug" element={<ConsolePage />} />
                <Route path="/consoles/:slug/games/:game" element={<GamePage />} />
                <Route path="/search" element={<Search />} />
                <Route path="/series/:slug" element={<SeriesPage />} />
                <Route path="/years/:year" element={<Year />} />
                <Route path="/companies/:slug" element={<Company />} />
                <Route
                  path="/account"
                  element={<Account user={user} onDone={refresh} themeChoice={themeChoice} onThemeChoice={chooseTheme} />}
                />
                <Route path="/mine" element={<MyGames />} />
                <Route path="/play" element={<Play />} />
                <Route path="/own" element={<Own />} />
                <Route path="/rate" element={<Rate />} />
                <Route path="/for-you" element={<ForYou />} />
                <Route path="/lists" element={<Lists />} />
                <Route path="/import" element={<Import />} />
                <Route path="/credits" element={<Credits />} />
                <Route path="/privacy" element={<Privacy />} />
                {user.is_admin && <Route path="/users" element={<Users me={user} />} />}
                {user.is_admin && (
                  <Route path="/settings" element={<Settings />}>
                    <Route index element={<Navigate to="general" replace />} />
                    <Route
                      path="general"
                      element={<GeneralSettings themeChoice={themeChoice} onThemeChoice={chooseTheme} />}
                    />
                    <Route path="connections" element={<Connections />} />
                    <Route path="data" element={<DataCard />} />
                    <Route path="api" element={<ApiKeys />} />
                  </Route>
                )}
                {user.is_admin && (
                  <Route path="/system" element={<System />}>
                    <Route index element={<Navigate to="status" replace />} />
                    <Route path="status" element={<Status />} />
                    <Route path="tasks" element={<Tasks />} />
                    <Route path="backup" element={<Backups />} />
                    <Route path="updates" element={<Updates />} />
                    <Route path="events" element={<Events />} />
                    <Route path="logs" element={<Logs />} />
                  </Route>
                )}
                {/* Where these pages used to be. */}
                {user.is_admin && <Route path="/settings/backups" element={<Navigate to="/system/backup" replace />} />}
                {user.is_admin && <Route path="/settings/status" element={<Navigate to="/system/status" replace />} />}
                {user.is_admin && <Route path="/logs" element={<Navigate to="/system/logs" replace />} />}
                {/* Admin pages a member opens say so, rather than "not found". */}
                {!user.is_admin && <Route path="/users" element={<NotAllowed what={t('Users')} />} />}
                {!user.is_admin && <Route path="/settings/*" element={<NotAllowed what={t('Settings')} />} />}
                {!user.is_admin && <Route path="/system/*" element={<NotAllowed what={t('System')} />} />}
                {!user.is_admin && <Route path="/logs" element={<NotAllowed what={t('Logs')} />} />}
                <Route path="*" element={<NotFound />} />
              </Routes>
            </Suspense>
          </PageLoadProblem>
        </main>
      </div>
      {shortcuts && <Shortcuts onClose={closeShortcuts} />}
    </div>
    </UserContext.Provider>
  );
}

export default function App() {
  return (
    <ToastProvider>
      <VaultApp />
    </ToastProvider>
  );
}
