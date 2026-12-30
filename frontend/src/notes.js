// A release's notes as GitHub keeps them (Markdown from the changelog), cut
// into headings, lists and paragraphs for ReleaseNotes.jsx to draw.

// Blocks: { kind: 'heading' | 'list' | 'para', text | items }.
export function parseNotes(markdown) {
  const blocks = [];
  let para = null;
  let list = null;
  const close = () => {
    para = null;
    list = null;
  };
  for (const raw of String(markdown || '').replace(/\r\n?/g, '\n').split('\n')) {
    const line = raw.trimEnd();
    if (!line.trim()) {
      close();
      continue;
    }
    const heading = line.match(/^#{1,6}\s+(.*)$/);
    if (heading) {
      close();
      blocks.push({ kind: 'heading', text: heading[1].trim() });
      continue;
    }
    const item = line.match(/^\s*[-*+]\s+(.*)$/);
    if (item) {
      para = null;
      if (!list) {
        list = { kind: 'list', items: [] };
        blocks.push(list);
      }
      list.items.push(item[1].trim());
      continue;
    }
    if (list && /^\s+\S/.test(line)) {
      // A wrapped line of the item above.
      list.items[list.items.length - 1] += ` ${line.trim()}`;
      continue;
    }
    list = null;
    if (para) para.text += ` ${line.trim()}`;
    else {
      para = { kind: 'para', text: line.trim() };
      blocks.push(para);
    }
  }
  return blocks;
}
