// Whether a key press is someone typing in a box, where one-key shortcuts
// (? and /) must not fire.
export function isTyping(el) {
  if (!el) return false;
  const tag = el.tagName;
  return tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || Boolean(el.isContentEditable);
}
