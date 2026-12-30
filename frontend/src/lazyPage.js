import { lazy } from 'react';

// A page whose code loads when it is first opened (App.jsx). After an update
// the server has new file names, so a tab still on the old version can't
// load a page it hasn't opened yet: it reloads once to get the new version.
const RELOADED = 'thevault-reloaded-for-update';

export function lazyPage(load) {
  return lazy(() =>
    load().then(
      (module) => {
        try {
          sessionStorage.removeItem(RELOADED);
        } catch {
          // private browsing
        }
        return module;
      },
      (error) => {
        let tried = true;
        try {
          tried = sessionStorage.getItem(RELOADED) === '1';
          if (!tried) sessionStorage.setItem(RELOADED, '1');
        } catch {
          // private browsing: no reload loop is possible to guard, so don't reload
        }
        if (!tried) {
          window.location.reload();
          return new Promise(() => {});
        }
        throw error;
      },
    ),
  );
}
