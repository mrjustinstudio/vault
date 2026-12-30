// A release's notes as GitHub keeps them (Markdown from the changelog),
// drawn as plain headings, lists and paragraphs. Nothing in them becomes
// HTML: React writes every word as text, and links show as their words.
import { Fragment } from 'react';
import { parseNotes } from './notes.js';
import { t } from './i18n.js';

// **bold** and `code`; [words](address) keeps only the words.
function Inline({ text }) {
  const plain = text.replace(/\[([^\]]+)\]\([^)]*\)/g, '$1');
  const parts = plain.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return parts.map((part, i) => {
    if (/^\*\*[^*]+\*\*$/.test(part)) return <strong key={i}>{part.slice(2, -2)}</strong>;
    if (/^`[^`]+`$/.test(part)) {
      return (
        <code key={i} className="rounded-sm bg-raised px-1 font-mono text-xs">
          {part.slice(1, -1)}
        </code>
      );
    }
    return <Fragment key={i}>{part}</Fragment>;
  });
}

export default function ReleaseNotes({ markdown }) {
  const blocks = parseNotes(markdown);
  if (blocks.length === 0) return <p className="text-sm text-muted">{t('No notes for this version.')}</p>;
  return (
    <div className="max-w-[720px] space-y-2 text-sm">
      {blocks.map((b, i) => {
        if (b.kind === 'heading') {
          return (
            <h3 key={i} className="pt-1 font-medium">
              <Inline text={b.text} />
            </h3>
          );
        }
        if (b.kind === 'list') {
          return (
            <ul key={i} className="list-disc space-y-1 pl-5">
              {b.items.map((item, j) => (
                <li key={j}>
                  <Inline text={item} />
                </li>
              ))}
            </ul>
          );
        }
        return (
          <p key={i}>
            <Inline text={b.text} />
          </p>
        );
      })}
    </div>
  );
}
