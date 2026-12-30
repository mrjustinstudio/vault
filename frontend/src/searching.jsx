// What every search shows while it works, the same in all our apps. At
// once the last answer goes, a spinner and "Searching…" show in the box, and
// a line names the search; then pulsing placeholders shaped like the
// results, then a line when it takes long. With reduced motion on nothing
// moves, but the words stay.
import { t } from './i18n.js';

function Spinner() {
  return (
    <span
      aria-hidden="true"
      className="h-4 w-4 shrink-0 rounded-full border-2 border-line border-t-copper motion-safe:animate-spin"
    />
  );
}

// A search box that says when it's working. `onSearch` is Enter, or the
// phone keyboard's Search key. The words sit beside the label, not in it,
// so the box keeps its name.
export function SearchBox({ label, busy, onSearch, className = '', ...input }) {
  const submit = (e) => {
    e.preventDefault();
    onSearch();
  };
  return (
    <form onSubmit={submit} className={`relative ${className}`}>
      <label className="block">
        <span className="sr-only">{label}</span>
        <input type="search" enterKeyHint="search" className={`field ${busy ? 'pr-32' : ''}`} {...input} />
      </label>
      <span role="status" className="pointer-events-none absolute inset-y-0 right-3 flex items-center gap-2 text-sm">
        {busy && (
          <>
            <Spinner />
            {t('Searching…')}
          </>
        )}
      </span>
    </form>
  );
}

// Takes the place of results that are on their way. A search clears the
// last answer at once, so its placeholders hold their space unseen until
// they're due and nothing jumps. A list that's only filtered (no `words`)
// keeps its last rows until then instead.
export function Placeholders({ words, waiting, slow, children }) {
  return (
    <div className="space-y-2">
      {words ? <p className="text-sm">{t('Searching for “{words}”…', { words })}</p> : <p className="text-sm text-muted">{t('Loading…')}</p>}
      <p role="status" className={words && slow ? 'text-sm' : 'sr-only'}>
        {words && slow && t('Still looking. Some searches take a little longer.')}
      </p>
      {(words || waiting) && (
        <div
          aria-hidden="true"
          data-testid="placeholders"
          className={`space-y-2 ${waiting ? 'motion-safe:animate-pulse' : 'invisible'}`}
        >
          {children}
        </div>
      )}
    </div>
  );
}

function Bar({ className }) {
  return <span className={`block rounded-sm bg-line ${className}`} />;
}

const WIDTHS = ['w-2/5', 'w-3/5', 'w-1/2', 'w-1/3', 'w-3/5', 'w-2/5', 'w-1/2', 'w-1/4'];

// Rows like a list of games: a name and its tags, with room for a cover
// when the list has them.
export function RowPlaceholders({ covers = false }) {
  return (
    <div className="divide-y divide-line rounded-lg border border-line bg-panel">
      {WIDTHS.map((width, i) => (
        <div key={i} className="flex items-center gap-3 px-4 py-2.5">
          {covers && <Bar className="h-12 w-[34px] shrink-0" />}
          <div className="flex h-6 min-w-0 flex-1 items-center">
            <Bar className={`h-3.5 ${width}`} />
          </div>
          <Bar className="h-5 w-9 shrink-0" />
          <Bar className="h-5 w-7 shrink-0" />
        </div>
      ))}
    </div>
  );
}

// Lines like the log's.
export function LinePlaceholders() {
  return WIDTHS.map((width, i) => (
    <div key={i} className="flex h-4 items-center gap-2">
      <Bar className="h-2.5 w-28 shrink-0" />
      <Bar className={`h-2.5 ${width}`} />
    </div>
  ));
}
