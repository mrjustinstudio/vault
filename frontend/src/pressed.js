// A button that stays pressed while its choice is on: filters, tabs and
// view switches on the game lists.
export const pressed = (on) =>
  `rounded-md border px-3 py-1.5 text-sm ${on ? 'border-copper bg-raised text-ink' : 'border-line text-muted hover:text-ink'}`;
