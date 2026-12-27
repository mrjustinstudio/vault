import { useEffect, useState } from 'react';

// How long a search runs before placeholders take the results' place (so a
// quick answer doesn't flash them), and before it says it's still looking.
export const PLACEHOLDERS_MS = 150;
// A search shows for at least this long, so a quick one is still seen.
export const SHOWN_MS = 400;
export const SLOW_MS = 8000;

// True once `on` has held for `ms`. A new `key` starts the wait again.
function useAfter(on, ms, key) {
  const [passed, setPassed] = useState(null);
  useEffect(() => {
    if (!on) return undefined;
    const timer = setTimeout(() => setPassed(key), ms);
    return () => {
      clearTimeout(timer);
      setPassed(null);
    };
  }, [on, ms, key]);
  return on && passed === key;
}

// How far along a search is: `busy` while its answer is on the way, and
// for a moment at least; `waiting` when placeholders should show; `slow`
// when it's taking long. Each `key` is a search of its own. Without words
// (`search` false) it's only a list loading, which needn't show for long.
export function useSearching(working, key, search) {
  const shown = useAfter(search, SHOWN_MS, key);
  const busy = working || (search && !shown);
  const waiting = useAfter(busy, PLACEHOLDERS_MS, 'on');
  const slow = useAfter(busy, SLOW_MS, key);
  return { busy, waiting, slow };
}
