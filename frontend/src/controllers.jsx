// Ratings drawn as five controllers (controllerShapes.js has the drawings).
// A counted controller is filled in copper; one not counted is an outline
// in the muted colour, so the two differ by shape as well as colour; a half
// is exactly the filled drawing's left half and the outline drawing's
// right half (two clipped copies, so neither shows on the other side). All of them are the same size, so nothing
// moves when the style changes.
import { useEffect, useId, useState } from 'react';
import { t } from './i18n.js';
import { SHAPES, controllersFor } from './controllerShapes.js';
import { nextRating } from './ratings.js';

// How far the outline reaches outside a drawing, on its 24 x 24 grid.
const RING = 2.6;
const VIEW = '-1 -1 26 26';

function Shapes({ list, ...paint }) {
  return list.map(([Tag, attrs], i) => <Tag key={i} {...attrs} {...paint} />);
}

// One controller: "full", "half" or "none". Hidden from screen readers:
// what it adds up to is said in words beside it.
export function Controller({ style = 'twin', state = 'full', size = 20, className = '' }) {
  const id = useId().replace(/:/g, '');
  const shape = SHAPES[style] || SHAPES.twin;
  const solid = `vc-solid-${id}`;
  const line = `vc-line-${id}`;
  const half = `vc-half-${id}`;
  const rest = `vc-rest-${id}`;
  return (
    <svg viewBox={VIEW} width={size} height={size} aria-hidden="true" focusable="false" className={`shrink-0 ${className}`}>
      <defs>
        <mask id={solid} maskUnits="userSpaceOnUse" x="-1" y="-1" width="26" height="26">
          <Shapes list={shape.body} fill="white" stroke="white" strokeWidth={RING} strokeLinejoin="round" />
          <Shapes list={shape.holes} fill="black" />
        </mask>
        <mask id={line} maskUnits="userSpaceOnUse" x="-1" y="-1" width="26" height="26">
          <Shapes list={shape.body} fill="white" stroke="white" strokeWidth={RING} strokeLinejoin="round" />
          <Shapes list={shape.body} fill="black" />
          <Shapes list={shape.holes} fill="none" stroke="white" strokeWidth={1} />
        </mask>
        <clipPath id={half}>
          <rect x="-1" y="-1" width="13" height="26" />
        </clipPath>
        <clipPath id={rest}>
          <rect x="12" y="-1" width="13" height="26" />
        </clipPath>
      </defs>
      {state !== 'full' && (
        <rect
          x="-1"
          y="-1"
          width="26"
          height="26"
          mask={`url(#${line})`}
          clipPath={state === 'half' ? `url(#${rest})` : undefined}
          className="fill-muted"
        />
      )}
      {state !== 'none' && (
        <rect
          x="-1"
          y="-1"
          width="26"
          height="26"
          mask={`url(#${solid})`}
          clipPath={state === 'half' ? `url(#${half})` : undefined}
          className="fill-copper"
        />
      )}
    </svg>
  );
}

// A rating to look at: five controllers, then the number. Screen readers
// hear "60 out of 100".
export function RatingShown({ rating, style, size = 16, number = true, className = '' }) {
  if (rating == null) return null;
  return (
    <span role="img" aria-label={t('{n} out of 100', { n: rating })} className={`inline-flex items-center gap-0.5 ${className}`}>
      {controllersFor(rating).map((state, i) => (
        <Controller key={i} style={style} state={state} size={size} />
      ))}
      {number && (
        <span aria-hidden="true" className="ml-1 font-mono text-xs text-muted">
          {rating}
        </span>
      )}
    </span>
  );
}

// Rate a game: tap one of five controllers for 20, 40, 60, 80 or 100, tap
// it again for the half below; the slider sets the exact number; Clear
// takes the rating away (no rating is not a zero). `onChange` gets the new
// number or null. Without `exact`, no slider (Rate games you know).
export function RatingPicker({ value, style, onChange, busy = false, exact = true, label }) {
  // Only while the slider moves: the number it shows before it is saved,
  // kept with the rating it started from, so a new rating ends it.
  const [moving, setMoving] = useState({ from: value, n: null });
  const draft = moving.from === value ? moving.n : null;
  const setDraft = (n) => setMoving({ from: value, n });
  const shown = draft ?? value;
  const choose = (next) => {
    setDraft(null);
    onChange(next);
  };
  // The slider saves a moment after it stops moving.
  useEffect(() => {
    if (draft == null || draft === value) return undefined;
    const timer = setTimeout(() => onChange(draft), 500);
    return () => clearTimeout(timer);
  }, [draft, value, onChange]);

  return (
    <div role="group" aria-label={label || t('Your rating')} className="space-y-2">
      <div className="flex flex-wrap items-center gap-x-1 gap-y-2">
        {controllersFor(shown ?? 0).map((state, i) => (
          <button
            key={i}
            type="button"
            className="tap inline-flex min-h-11 min-w-11 items-center justify-center rounded-md hover:bg-raised disabled:opacity-60"
            aria-label={t('Rate {n} out of 100', { n: nextRating(shown, i) })}
            disabled={busy}
            onClick={() => choose(nextRating(shown, i))}
          >
            <Controller style={style} state={shown == null ? 'none' : state} size={28} />
          </button>
        ))}
        <span aria-live="polite" className="ml-2 text-sm text-muted">
          {shown == null ? t('Not rated') : t('{n} out of 100', { n: shown })}
        </span>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        {exact && (
          <label className="flex items-center gap-2 text-sm">
            <span className="text-muted">{t('Exact number')}</span>
            <input
              type="range"
              min="0"
              max="100"
              step="1"
              value={shown ?? 0}
              disabled={busy}
              className="h-11 w-44 accent-copper"
              onChange={(e) => setDraft(Number(e.target.value))}
            />
          </label>
        )}
        {value != null && (
          <button type="button" className="btn-quiet" disabled={busy} onClick={() => choose(null)}>
            {t('Clear rating')}
          </button>
        )}
      </div>
    </div>
  );
}
