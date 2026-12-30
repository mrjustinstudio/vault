import { createContext, useContext } from 'react';

// The signed-in profile, for pages that show admins something more (a
// "Set up" button) without passing it down by hand.
export const UserContext = createContext(null);

export function useUser() {
  return useContext(UserContext);
}
