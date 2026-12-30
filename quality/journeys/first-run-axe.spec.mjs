// first-run's teardown: what axe found on the setup, sign-in and
// pick-your-own-password pages. It runs after every journey, so a problem on
// those pages fails the check without stopping the journeys that need
// first-run's sign-ins.
import fs from 'node:fs';
import { expect, test } from '@playwright/test';
import { FIRST_RUN_AXE } from './helpers.mjs';

test("axe found nothing on first-run's pages", () => {
  expect(fs.existsSync(FIRST_RUN_AXE), 'first-run checked its pages').toBe(true);
  const found = JSON.parse(fs.readFileSync(FIRST_RUN_AXE, 'utf8'));
  expect(Object.keys(found)).toEqual(['the setup page', 'the sign-in page', 'the pick-your-own-password page']);
  for (const [where, problems] of Object.entries(found)) {
    expect.soft(problems, `axe found problems on ${where}`).toEqual([]);
  }
});
