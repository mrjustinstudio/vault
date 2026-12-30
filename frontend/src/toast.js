import { createContext, useContext } from 'react';

// Toasts: small notes at the bottom right for things that finish ("Saved",
// "Backup made"). The provider and the notes themselves are in states.jsx.
export const ToastContext = createContext(null);

const NONE = { show: () => 0, close: () => {} };

// toast.show(text, { kind: 'done' | 'error', undo }) -> id. Done notes go
// after 5 seconds; errors stay until closed. `undo` adds an Undo button.
export function useToast() {
  return useContext(ToastContext) || NONE;
}
