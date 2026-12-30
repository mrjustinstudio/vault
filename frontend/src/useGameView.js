import { useState } from 'react';

// Rows or covers for game lists, kept on this device.
const KEY = 'vault-game-view';

function savedView() {
  try {
    return localStorage.getItem(KEY) === 'posters' ? 'posters' : 'list';
  } catch {
    return 'list';
  }
}

export function useGameView() {
  const [view, setView] = useState(savedView);
  const choose = (next) => {
    setView(next);
    try {
      localStorage.setItem(KEY, next);
    } catch {
      // storage turned off: the choice lasts until the page closes
    }
  };
  return [view, choose];
}
