import { useEffect } from 'react';
import { t } from './i18n.js';

// The one save model (DESIGN-RULES.md, B3.4): a page's Save changes sits in
// its toolbar, greyed out and reading "No changes" until something changes.
// Ctrl+S (Cmd+S on a Mac) saves too. ``form`` is the id of the form it sends.
export default function SaveBar({ form, dirty, busy = false, children }) {
  useEffect(() => {
    if (!dirty || busy) return undefined;
    const onKey = (e) => {
      if ((e.ctrlKey || e.metaKey) && !e.altKey && e.key.toLowerCase() === 's') {
        e.preventDefault();
        document.getElementById(form)?.requestSubmit();
      }
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [dirty, busy, form]);

  return (
    <div className="flex flex-wrap items-center justify-end gap-2">
      {children}
      <button type="submit" form={form} className="btn" disabled={!dirty || busy}>
        {busy ? t('Saving…') : dirty ? t('Save changes') : t('No changes')}
      </button>
    </div>
  );
}
