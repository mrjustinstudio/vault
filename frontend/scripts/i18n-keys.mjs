// The words a source file asks to translate: t('…'), N('…') and
// tp(count, '…', '…') with plain quotes ('…' or "…", not `…`). Used by
// i18n-check.mjs and the translation files' test. The same as Requestarr's.
const QUOTED = String.raw`(['"])((?:\\.|(?!\1)[^\\\n])*)\1`;
const SINGLE = new RegExp(String.raw`(?<![\w$.])(?:t|N)\(\s*` + QUOTED, 'g');
const PLURAL = new RegExp(
  String.raw`(?<![\w$.])tp\(\s*[^,()]+(?:\([^()]*\))?[^,()]*,\s*(['"])((?:\\.|(?!\1)[^\\\n])*)\1\s*,\s*(['"])((?:\\.|(?!\3)[^\\\n])*)\3`,
  'g',
);

function unquote(text) {
  return text.replace(/\\(.)/g, (_, c) => ({ n: '\n', t: '\t' })[c] ?? c);
}

export function keysIn(source) {
  const keys = [];
  for (const m of source.matchAll(SINGLE)) keys.push(unquote(m[2]));
  for (const m of source.matchAll(PLURAL)) keys.push(`${unquote(m[2])}|${unquote(m[4])}`);
  return keys;
}
