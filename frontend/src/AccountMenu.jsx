import { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router';
import { api, bootNow } from './api.js';
import { LANGUAGES, N, browserLanguage, setLanguage, t } from './i18n.js';
import {
  AccountIcon,
  CheckIcon,
  CloseIcon,
  DeviceThemeIcon,
  KeyboardIcon,
  LanguageIcon,
  MoonIcon,
  RestartIcon,
  SignOutIcon,
  SunIcon,
} from './icons.jsx';
import { useToast } from './toast.js';
import { useConfirm } from './useConfirm.jsx';

// The account menu behind the person icon at the top right, as in Radarr
// (DESIGN-RULES.md, B1.4): My account, Theme, Language; Keyboard shortcuts;
// Restart for admins; Sign out. The Vault runs in Docker, where Shut down
// would only start again, so there is no Shut down.

// The theme item shows the choice in use and steps through all three
// (A6.8): System, then Light, then Dark.
const THEME_STEPS = {
  system: { label: N('Theme: system'), hint: N('Switch to the light theme'), Icon: DeviceThemeIcon, next: 'light' },
  light: { label: N('Theme: light'), hint: N('Switch to the dark theme'), Icon: SunIcon, next: 'dark' },
  dark: { label: N('Theme: dark'), hint: N('Switch to the system theme'), Icon: MoonIcon, next: 'system' },
};

const ITEMS = '[role="menuitem"], [role="menuitemradio"]';

function Item({ icon: Icon, children, onClick, role = 'menuitem', checked, title, disabled }) {
  return (
    <button
      type="button"
      role={role}
      aria-checked={role === 'menuitemradio' ? Boolean(checked) : undefined}
      tabIndex={-1}
      title={title}
      disabled={disabled}
      onClick={onClick}
      className="flex min-h-[44px] w-full items-center gap-3 px-3 py-2 text-left text-sm text-ink hover:bg-raised focus:bg-raised focus:outline-none disabled:opacity-50"
    >
      {Icon ? <Icon /> : <span className="w-5 shrink-0" aria-hidden="true" />}
      <span className="min-w-0 flex-1 truncate">{children}</span>
      {role === 'menuitemradio' && checked && <CheckIcon />}
    </button>
  );
}

const Line = () => <div role="separator" className="my-1 border-t border-line" />;

export default function AccountMenu({ user, themeChoice, onTheme, onSignOut, onLanguage, onShortcuts }) {
  const [open, setOpen] = useState(false);
  const [languages, setLanguages] = useState(false);
  const [busy, setBusy] = useState(false);
  const [restarting, setRestarting] = useState(false);
  const button = useRef(null);
  const menu = useRef(null);
  const navigate = useNavigate();
  const toast = useToast();
  const [confirm, dialog] = useConfirm();

  const close = useCallback((refocus = true) => {
    setOpen(false);
    setLanguages(false);
    if (refocus) button.current?.focus();
  }, []);

  // The first item takes focus when the menu opens.
  useEffect(() => {
    if (open) menu.current?.querySelector(ITEMS)?.focus();
  }, [open]);

  // A click or tap outside closes it.
  useEffect(() => {
    if (!open) return undefined;
    const onDown = (e) => {
      if (!menu.current?.contains(e.target) && !button.current?.contains(e.target)) close(false);
    };
    document.addEventListener('mousedown', onDown);
    return () => document.removeEventListener('mousedown', onDown);
  }, [open, close]);

  // Arrows move, Home and End jump, Esc closes and goes back to the icon,
  // Tab leaves the menu.
  const onKeyDown = (e) => {
    const items = [...(menu.current?.querySelectorAll(ITEMS) || [])].filter((el) => !el.disabled);
    const at = items.indexOf(document.activeElement);
    const go = (i) => items[(i + items.length) % items.length]?.focus();
    if (e.key === 'ArrowDown') go(at + 1);
    else if (e.key === 'ArrowUp') go(at < 0 ? -1 : at - 1);
    else if (e.key === 'Home') go(0);
    else if (e.key === 'End') go(-1);
    else if (e.key === 'Escape') close();
    else if (e.key === 'Tab') close(false);
    else return;
    if (e.key !== 'Tab') e.preventDefault();
  };

  const pickLanguage = async (code) => {
    setBusy(true);
    try {
      await api('/me/language', { method: 'PUT', body: { language: code || null } });
      await setLanguage(code || browserLanguage());
      onLanguage?.();
      close();
    } catch (err) {
      toast.show(err.message, { kind: 'error' });
    } finally {
      setBusy(false);
    }
  };

  const restart = async () => {
    close(false);
    const yes = await confirm({
      title: t('Restart The Vault?'),
      text: t("The Vault stops and Docker starts it again. Pages can't reach it for a few seconds, then this page reloads by itself."),
      action: t('Restart'),
    });
    if (!yes) {
      button.current?.focus();
      return;
    }
    try {
      const answer = await api('/system/restart', { method: 'POST' });
      setRestarting({ boot: answer?.boot ?? null });
    } catch (err) {
      toast.show(err.message, { kind: 'error' });
      button.current?.focus();
    }
  };

  const theme = THEME_STEPS[themeChoice] || THEME_STEPS.system;
  const chosen = user.language || '';
  const name = user.display_name || user.username;

  return (
    <div className="relative">
      <button
        ref={button}
        type="button"
        className="flex h-11 w-11 items-center justify-center rounded-full text-muted hover:bg-raised hover:text-ink"
        aria-label={t('Account menu')}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? 'account-menu' : undefined}
        title={t('Account menu')}
        onClick={() => (open ? close(false) : setOpen(true))}
      >
        <AccountIcon />
      </button>

      {open && (
        <div
          ref={menu}
          id="account-menu"
          role="menu"
          aria-label={t('Account menu')}
          onKeyDown={onKeyDown}
          className="absolute right-0 z-40 mt-1 w-64 overflow-hidden rounded-md border border-line bg-panel py-1 shadow-lg"
        >
          <p className="truncate px-3 py-2 text-xs text-muted">
            {t('Signed in as {name}', { name })} · {user.is_admin ? t('Admin') : t('User')}
          </p>
          <Line />
          <Item icon={AccountIcon} onClick={() => { close(false); navigate('/account'); }}>
            {t('My account')}
          </Item>
          <Item icon={theme.Icon} title={t(theme.hint)} onClick={() => onTheme(theme.next)}>
            {t(theme.label)}
          </Item>
          <Item icon={LanguageIcon} onClick={() => setLanguages((v) => !v)}>
            {t('Language')}
          </Item>
          {languages && (
            <div role="group" aria-label={t('Language')} className="bg-base/40">
              <Item role="menuitemradio" checked={chosen === ''} disabled={busy} onClick={() => pickLanguage('')}>
                {t('Follow my browser')}
              </Item>
              {LANGUAGES.map((l) => (
                <Item key={l.code} role="menuitemradio" checked={chosen === l.code} disabled={busy} onClick={() => pickLanguage(l.code)}>
                  {l.name}
                </Item>
              ))}
            </div>
          )}
          <Line />
          <Item icon={KeyboardIcon} onClick={() => { close(false); onShortcuts(); }}>
            {t('Keyboard shortcuts')}
          </Item>
          {user.is_admin && (
            <>
              <Line />
              <Item icon={RestartIcon} onClick={restart}>
                {t('Restart')}
              </Item>
            </>
          )}
          <Line />
          <Item icon={SignOutIcon} onClick={() => { close(false); onSignOut(); }}>
            {t('Sign out')}
          </Item>
        </div>
      )}
      {dialog}
      {restarting && <Restarting from={restarting.boot} />}
    </div>
  );
}

// After Restart: "Restarting…" over the page until The Vault answers again,
// then the page reloads by itself.
const POLL_MS = 1500;
const GIVE_UP_MS = 120000;
const reloadPage = () => window.location.reload();

// ``from`` is the boot id of the process that was asked to restart: the page
// reloads once a different one answers (or the answer says to sign in again).
export function Restarting({ from, reload = reloadPage }) {
  const [late, setLate] = useState(false);

  useEffect(() => {
    let stopped = false;
    const started = Date.now();
    let timer;
    const check = async () => {
      if (stopped) return;
      const now = await bootNow();
      if (stopped) return;
      // The old process can answer for a while as it finishes what it was
      // doing; only a new boot id (or no id: signed out, or an older
      // version) means the new one is up.
      if (now.up && (now.boot === null || now.boot !== from)) {
        reload();
        return;
      }
      if (Date.now() - started > GIVE_UP_MS) setLate(true);
      timer = setTimeout(check, POLL_MS);
    };
    timer = setTimeout(check, POLL_MS);
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [from, reload]);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-base/90 p-4">
      <div role="status" aria-live="polite" className="card max-w-sm space-y-3 text-center">
        <p className="text-lg font-medium">{t('Restarting…')}</p>
        {late ? (
          <>
            <p className="text-sm text-muted">
              {t("The Vault hasn't come back yet. Check its container, then reload this page.")}
            </p>
            <button type="button" className="btn" onClick={reload}>
              {t('Reload')}
            </button>
          </>
        ) : (
          <p className="text-sm text-muted">{t('This page reloads by itself when The Vault is back.')}</p>
        )}
      </div>
    </div>
  );
}

// Every shortcut The Vault has. Opens from the menu, or with ? anywhere but
// in a text box.
const SHORTCUTS = [
  [['?'], N('Open this list')],
  [['/'], N('Go to the search box at the top')],
  [['Ctrl', 'S'], N('Save changes on a settings page')],
  [['Esc'], N('Close a menu or a dialog')],
];

export function Shortcuts({ onClose }) {
  const closeButton = useRef(null);
  useEffect(() => {
    const before = document.activeElement;
    closeButton.current?.focus();
    const onKey = (e) => {
      if (e.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('keydown', onKey);
      if (before && typeof before.focus === 'function') before.focus();
    };
  }, [onClose]);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" onMouseDown={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="shortcuts-title"
        className="card w-full max-w-md"
        onMouseDown={(e) => e.stopPropagation()}
      >
        <div className="mb-3 flex items-center gap-2">
          <h2 id="shortcuts-title" className="text-lg font-medium">
            {t('Keyboard shortcuts')}
          </h2>
          <button
            ref={closeButton}
            type="button"
            className="ml-auto flex h-11 w-11 items-center justify-center rounded-md text-muted hover:bg-raised hover:text-ink"
            aria-label={t('Close')}
            onClick={onClose}
          >
            <CloseIcon />
          </button>
        </div>
        <ul className="space-y-2">
          {SHORTCUTS.map(([keys, what]) => (
            <li key={what} className="flex items-center justify-between gap-3 text-sm">
              <span>{t(what)}</span>
              <span className="flex gap-1">
                {keys.map((k) => (
                  <kbd key={k} className="rounded-sm border border-line bg-raised px-1.5 py-0.5 font-mono text-xs">
                    {k}
                  </kbd>
                ))}
              </span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
