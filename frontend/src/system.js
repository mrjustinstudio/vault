import { N } from './i18n.js';

// System: the same pages in every one of our apps (DESIGN-RULES.md, B4),
// each under /system/<section>. Labels are English keys: draw them with
// t(s.label).
export const SYSTEM_SECTIONS = [
  { to: 'status', label: N('Status') },
  { to: 'tasks', label: N('Tasks') },
  { to: 'backup', label: N('Backup') },
  { to: 'updates', label: N('Updates') },
  { to: 'events', label: N('Events') },
  { to: 'logs', label: N('Logs') },
];

// The website, the guides and the code, for "How to fix" and More info links.
export const WEBSITE = 'https://thevaultdb.app';
export const GUIDE = 'https://wiki.mrjustin.studio/vault';
export const SOURCE = 'https://github.com/mrjustinstudio/vault';
