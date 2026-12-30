import { randomBytes } from 'node:crypto';
import fs from 'node:fs';
import { fileURLToPath } from 'node:url';
import AxeBuilder from '@axe-core/playwright';
import { expect } from '@playwright/test';

const STATE = fileURLToPath(new URL('../state/', import.meta.url));
fs.mkdirSync(STATE, { recursive: true });
export const ADMIN = `${STATE}admin.json`;
export const MEMBER = `${STATE}member.json`;
const PEOPLE = `${STATE}people.json`;

// A fresh password for this run only. Never printed; kept in state/, which
// nothing uploads.
export function password() {
  return `ci ${randomBytes(18).toString('base64url')}`;
}

export function savePeople(people) {
  fs.writeFileSync(PEOPLE, JSON.stringify(people));
}

export function people() {
  return JSON.parse(fs.readFileSync(PEOPLE, 'utf8'));
}

// WCAG 2.2 A and AA, plus axe's own best practices, on the page as it is now.
// Nothing is turned off: a rule that's wrong for a page is fixed in the page.
export async function checkA11y(page, where) {
  const results = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice'])
    .analyze();
  const found = results.violations.map(
    (v) => `${v.id} (${v.impact}): ${v.help} at ${v.nodes.slice(0, 3).map((n) => n.target.join(' ')).join(' | ')}`,
  );
  expect(found, `axe found problems on ${where}`).toEqual([]);
}

// Fails the test if the page opens any dialog (alert, confirm) by itself.
export function noDialogs(page) {
  const seen = [];
  page.on('dialog', (d) => {
    seen.push(d.message());
    d.dismiss().catch(() => {});
  });
  return seen;
}
