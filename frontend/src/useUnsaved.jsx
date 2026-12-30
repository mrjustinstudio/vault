import { useEffect, useRef } from 'react';
import { useNavigate } from 'react-router';
import { siteBase } from './base.js';
import { useConfirm } from './useConfirm.jsx';
import { t } from './i18n.js';

// While a form has changes that aren't saved (DESIGN-RULES.md, B3.4):
// - a link to another page in The Vault asks first, in the shared dialog;
// - closing or reloading the tab gets the browser's own "Leave site?" box.
// The app's router can't hold back the browser's Back button, so that one
// leaves without asking.
//
// const dialog = useUnsaved(dirty); ...and render {dialog}.
export function useUnsaved(dirty) {
  const [confirm, dialog] = useConfirm();
  const navigate = useNavigate();
  const asking = useRef(false);

  useEffect(() => {
    if (!dirty) return undefined;
    const onBeforeUnload = (e) => {
      e.preventDefault();
      e.returnValue = '';
    };
    const onClick = async (e) => {
      if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      const a = e.target instanceof Element ? e.target.closest('a[href]') : null;
      if (!a || (a.target && a.target !== '_self') || a.hasAttribute('download')) return;
      const url = new URL(a.href, window.location.href);
      if (url.origin !== window.location.origin) return;
      const here = window.location.pathname + window.location.search;
      if (url.pathname + url.search === here) return;
      e.preventDefault();
      e.stopPropagation();
      if (asking.current) return;
      asking.current = true;
      const leave = await confirm({
        title: t('Leave without saving?'),
        text: t("Your changes on this page aren't saved yet."),
        action: t('Leave'),
      });
      asking.current = false;
      if (!leave) return;
      // The link's address already has the URL base; the router's paths don't.
      const base = siteBase();
      let to = url.pathname + url.search + url.hash;
      if (base && to.startsWith(`${base}/`)) to = to.slice(base.length);
      navigate(to);
    };
    window.addEventListener('beforeunload', onBeforeUnload);
    document.addEventListener('click', onClick, true);
    return () => {
      window.removeEventListener('beforeunload', onBeforeUnload);
      document.removeEventListener('click', onClick, true);
    };
  }, [dirty, confirm, navigate]);

  return dialog;
}
