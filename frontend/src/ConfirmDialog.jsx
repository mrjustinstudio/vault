// The confirm dialog every app uses in place of the browser's own pop-up
// (DESIGN-RULES.md, A4): a title that names the action, one sentence of what
// happens, then Cancel and a red button named for the action. Esc, Cancel and
// a click outside close it; focus starts on Cancel, stays inside while it's
// open, and goes back where it was afterwards.
import { useEffect, useId, useRef } from 'react';
import { createPortal } from 'react-dom';
import { t } from './i18n.js';

const FOCUSABLE = 'a[href], button:not([disabled]), input, select, textarea, [tabindex]:not([tabindex="-1"])';

export default function ConfirmDialog({ title, children, action, busy = false, onCancel, onConfirm }) {
  const box = useRef(null);
  const cancel = useRef(null);
  // The latest handler, so a parent re-render doesn't move focus back.
  const onCancelRef = useRef(onCancel);
  useEffect(() => {
    onCancelRef.current = onCancel;
  }, [onCancel]);
  const titleId = useId();
  const textId = useId();

  useEffect(() => {
    const before = document.activeElement;
    const overflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    cancel.current?.focus();
    const onKey = (e) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        onCancelRef.current();
        return;
      }
      if (e.key !== 'Tab' || !box.current) return;
      const all = [...box.current.querySelectorAll(FOCUSABLE)];
      if (all.length === 0) return;
      const first = all[0];
      const last = all[all.length - 1];
      const inside = box.current.contains(document.activeElement);
      if (e.shiftKey && (document.activeElement === first || !inside)) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && (document.activeElement === last || !inside)) {
        e.preventDefault();
        first.focus();
      }
    };
    document.addEventListener('keydown', onKey, true);
    return () => {
      document.removeEventListener('keydown', onKey, true);
      document.body.style.overflow = overflow;
      if (before && document.contains(before)) before.focus();
    };
  }, []);

  return createPortal(
    <div
      className="fixed inset-0 z-50 flex items-end justify-center bg-black/60 p-4 sm:items-center"
      data-testid="dialog-backdrop"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onCancelRef.current();
      }}
    >
      <div
        ref={box}
        role="alertdialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={textId}
        className="card w-full max-w-md space-y-4 shadow-xl"
      >
        <h2 id={titleId} className="text-lg font-semibold">
          {title}
        </h2>
        <div id={textId} className="text-sm text-muted">
          {children}
        </div>
        <div className="flex flex-wrap justify-end gap-2">
          <button ref={cancel} type="button" className="btn-quiet" onClick={() => onCancelRef.current()}>
            {t('Cancel')}
          </button>
          <button type="button" className="btn-danger" disabled={busy} onClick={onConfirm}>
            {action}
          </button>
        </div>
      </div>
    </div>,
    document.body,
  );
}
