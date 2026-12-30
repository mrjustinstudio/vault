// Every page's states, the same in all our apps (DESIGN-RULES.md, A3):
// placeholders while loading, an empty state with the button that fills it,
// "not set up" in grey with the button that sets it up, an error card with
// Try again, "not allowed", the connection-lost banner and toasts.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router';
import { connection, healthy } from './api.js';
import { AlertIcon, CloseIcon, DoneIcon, InfoIcon, LockIcon, OfflineIcon } from './icons.jsx';
import { ToastContext } from './toast.js';
import { t } from './i18n.js';

// ---- Loading ----

function Bar({ className = '' }) {
  return <div className={`rounded-md bg-raised motion-safe:animate-pulse ${className}`} />;
}

// Pulsing shapes in the layout's own form: 'page' (a title and a card),
// 'cards' (a grid), 'rows' (a list) or 'card' (one card). After 5 seconds
// it adds "Still working…".
export function Loading({ shape = 'page', count = 3, label = t('Loading') }) {
  const [late, setLate] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setLate(true), 5000);
    return () => clearTimeout(timer);
  }, []);
  const n = Array.from({ length: count }, (_, i) => i);
  let body;
  if (shape === 'cards') {
    body = (
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
        {n.map((i) => (
          <div key={i} className="card space-y-2 p-3">
            <Bar className="h-28" />
            <Bar className="h-4 w-3/4" />
            <Bar className="h-3 w-1/2" />
          </div>
        ))}
      </div>
    );
  } else if (shape === 'rows') {
    body = (
      <div className="space-y-2">
        {n.map((i) => (
          <Bar key={i} className="h-12" />
        ))}
      </div>
    );
  } else if (shape === 'card') {
    body = (
      <div className="card space-y-3">
        <Bar className="h-5 w-1/3" />
        {n.map((i) => (
          <Bar key={i} className="h-4" />
        ))}
      </div>
    );
  } else {
    body = (
      <div className="space-y-4">
        <Bar className="h-3 w-24" />
        <Bar className="h-8 w-1/2" />
        <div className="card space-y-3">
          {n.map((i) => (
            <Bar key={i} className="h-4" />
          ))}
        </div>
      </div>
    );
  }
  return (
    <div role="status" aria-label={label} className="space-y-3">
      {body}
      {late && <p className="text-sm text-muted">{t('Still working…')}</p>}
    </div>
  );
}

// ---- Problems and gaps ----

// What went wrong in a plain sentence, Try again, and "Show details" for the
// technical text when there is any.
export function ErrorCard({ message, onRetry, details, className = '' }) {
  return (
    <div role="alert" className={`card space-y-3 ${className}`}>
      <p className="flex items-start gap-2 text-sm">
        <span className="text-danger">
          <AlertIcon />
        </span>
        <span>{message}</span>
      </p>
      {(onRetry || details) && (
        <div className="flex flex-wrap items-center gap-3">
          {onRetry && (
            <button type="button" className="btn-quiet" onClick={onRetry}>
              {t('Try again')}
            </button>
          )}
          {details && (
            <details className="text-sm text-muted">
              <summary className="tap cursor-pointer">{t('Show details')}</summary>
              <pre className="mt-1 whitespace-pre-wrap font-mono text-xs">{details}</pre>
            </details>
          )}
        </div>
      )}
    </div>
  );
}

// A small picture, one sentence of what goes here, and the button that
// fills it.
export function EmptyState({ icon: Icon, children, action }) {
  return (
    <div className="card flex flex-col items-center gap-3 py-8 text-center">
      {Icon && (
        <span className="flex h-12 w-12 items-center justify-center rounded-full bg-raised text-muted">
          <Icon />
        </span>
      )}
      <p className="max-w-prose text-sm text-muted">{children}</p>
      {action}
    </div>
  );
}

// Something that needs setting up: grey, never red, with a button straight
// to the settings that do it (only for people who can use it).
export function NotSetUp({ children, to, action = t('Set up'), className = '' }) {
  return (
    <div
      role="note"
      className={`flex flex-wrap items-center gap-x-3 gap-y-2 rounded-md border border-line bg-raised px-3 py-2 text-sm text-muted ${className}`}
    >
      <InfoIcon />
      <span className="min-w-0 flex-1">{children}</span>
      {to && (
        <Link to={to} className="btn-quiet bg-panel text-ink">
          {action}
        </Link>
      )}
    </div>
  );
}

// A page this person's role can't open: say so, never "not found".
export function NotAllowed({ what }) {
  return (
    <section className="card max-w-xl space-y-3" aria-labelledby="not-allowed-title">
      <span className="flex h-12 w-12 items-center justify-center rounded-full bg-raised text-muted">
        <LockIcon />
      </span>
      <h1 id="not-allowed-title" className="text-2xl font-semibold">
        {t('Only admins can open {what}', { what })}
      </h1>
      <p className="text-sm text-muted">{t('Your profile can browse and mark games. Ask an admin if you need something changed.')}</p>
      <Link to="/" className="btn-quiet inline-flex">
        {t('Go to the home page')}
      </Link>
    </section>
  );
}

// ---- Connection lost ----

const RETRY_MS = 5000;

// A banner across the top when The Vault's own server can't be reached.
// Pages keep what they last showed; it asks again every few seconds and
// goes away when the server answers.
export function ConnectionBanner() {
  const [lost, setLost] = useState(false);

  useEffect(() => {
    const onOffline = () => setLost(true);
    const onOnline = () => setLost(false);
    connection.addEventListener('offline', onOffline);
    connection.addEventListener('online', onOnline);
    return () => {
      connection.removeEventListener('offline', onOffline);
      connection.removeEventListener('online', onOnline);
    };
  }, []);

  useEffect(() => {
    if (!lost) return undefined;
    const timer = setInterval(() => healthy(), RETRY_MS);
    return () => clearInterval(timer);
  }, [lost]);

  if (!lost) return null;
  return (
    <div role="alert" className="sticky top-0 z-40 flex items-center gap-2 border-b border-danger bg-panel px-4 py-2 text-sm">
      <span className="text-danger">
        <OfflineIcon />
      </span>
      {t("Can't reach The Vault. Retrying…")}
    </div>
  );
}

// ---- Toasts ----

const SHOWN_FOR = 5000;

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([]);
  const next = useRef(1);
  const timers = useRef(new Map());

  const close = useCallback((id) => {
    clearTimeout(timers.current.get(id));
    timers.current.delete(id);
    setToasts((list) => list.filter((item) => item.id !== id));
  }, []);

  const show = useCallback(
    (text, { kind = 'done', undo } = {}) => {
      const id = next.current++;
      setToasts((list) => [...list.slice(-3), { id, text, kind, undo }]);
      if (kind !== 'error') timers.current.set(id, setTimeout(() => close(id), SHOWN_FOR));
      return id;
    },
    [close],
  );

  useEffect(() => {
    const all = timers.current;
    return () => all.forEach((timer) => clearTimeout(timer));
  }, []);

  const value = useMemo(() => ({ show, close }), [show, close]);
  return (
    <ToastContext.Provider value={value}>
      {children}
      <div
        aria-live="polite"
        className="pointer-events-none fixed inset-x-4 bottom-4 z-50 flex flex-col items-stretch gap-2 sm:left-auto sm:w-96"
      >
        {toasts.map((toast) => (
          <div
            key={toast.id}
            role={toast.kind === 'error' ? 'alert' : 'status'}
            className={`pointer-events-auto flex items-center gap-2 rounded-lg border bg-panel px-3 py-2 text-sm shadow-lg ${
              toast.kind === 'error' ? 'border-danger' : 'border-line'
            }`}
          >
            <span className={toast.kind === 'error' ? 'text-danger' : 'text-ok'}>{toast.kind === 'error' ? <AlertIcon /> : <DoneIcon />}</span>
            <span className="min-w-0 flex-1">{toast.text}</span>
            {toast.undo && (
              <button
                type="button"
                className="btn-quiet"
                onClick={() => {
                  close(toast.id);
                  toast.undo();
                }}
              >
                {t('Undo')}
              </button>
            )}
            <button type="button" className="tap rounded-md p-1 text-muted hover:text-ink" aria-label={t('Close')} onClick={() => close(toast.id)}>
              <CloseIcon />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}
