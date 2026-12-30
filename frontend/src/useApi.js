import { useCallback, useEffect, useState } from 'react';
import { api, connection } from './api.js';

// Read one API path for a page; reads again when the path changes, when
// reload() is called, and when the server comes back after a lost
// connection. A failure gives its message, HTTP status (404 means "not
// found", 0 that the server couldn't be reached) and any technical details.
// Reading the same path again keeps what was shown until the answer comes.
export function useApi(path) {
  const [state, setState] = useState({ data: null, error: null, status: null, details: null, path: null });
  const [round, setRound] = useState(0);
  const reload = useCallback(() => setRound((n) => n + 1), []);

  useEffect(() => {
    let live = true;
    api(path)
      .then((data) => live && setState({ data, error: null, status: null, details: null, path }))
      .catch(
        (err) =>
          live &&
          setState((old) => ({
            data: old.path === path ? old.data : null,
            error: err.message,
            status: err.status ?? null,
            details: err.details ?? null,
            path,
          })),
      );
    return () => {
      live = false;
    };
  }, [path, round]);

  // Back online: read again what couldn't be read.
  const failed = state.path === path && state.status === 0;
  useEffect(() => {
    if (!failed) return undefined;
    connection.addEventListener('online', reload);
    return () => connection.removeEventListener('online', reload);
  }, [failed, reload]);

  // Until the new path answers, show nothing from the old one.
  if (state.path !== path) return { data: null, error: null, status: null, details: null, reload };
  return { data: state.data, error: state.error, status: state.status, details: state.details, reload };
}
