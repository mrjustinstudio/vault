// Words and small sums for ratings, apart from the drawings
// (controllers.jsx), so pages can share them.
import { N, labels } from './i18n.js';

export const STYLE_LABEL = labels({
  stick: N('Joystick'),
  keypad: N('Keypad and disc'),
  flat: N('Flat pad'),
  rounded: N('Rounded pad'),
  three: N('Three-handled pad'),
  twin: N('Pad with side-by-side sticks'),
  offset: N('Pad with offset sticks'),
  remote: N('Motion remote'),
  handheld: N('Handheld'),
  keyboard: N('Keyboard and mouse'),
});

// The rating a controller gives when tapped: its whole 20, or the half
// below that when it already shows its whole (tap again for the half).
export function nextRating(current, index) {
  const whole = (index + 1) * 20;
  return current === whole ? whole - 10 : whole;
}
