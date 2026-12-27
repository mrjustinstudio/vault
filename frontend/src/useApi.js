import { useEffect, useState } from 'react';
import { api } from './api.js';

// Read one API path for a page; reads again when the path changes.
export function useApi(path) {
  const [state, setState] = useState({ data: null, error: null, path: null });

  useEffect(() => {
    let live = true;
    api(path)
      .then((data) => live && setState({ data, error: null, path }))
      .catch((err) => live && setState({ data: null, error: err.message, path }));
    return () => {
      live = false;
    };
  }, [path]);

  // Until the new path answers, show nothing from the old one.
  if (state.path !== path) return { data: null, error: null };
  return { data: state.data, error: state.error };
}
