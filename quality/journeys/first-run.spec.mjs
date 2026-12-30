// The first visit to a new copy, as a person makes it: the setup page with
// the code from the server's log, then a member the admin adds, who signs in
// and has to pick their own password before anything else.
import { expect, test } from '@playwright/test';
import fs from 'node:fs';
import { ADMIN, FIRST_RUN_AXE, MEMBER, checkA11y, password, savePeople } from './helpers.mjs';

test('the first admin is made on the setup page, and a new member picks their own password', async ({ page, browser }) => {
  const code = process.env.VAULT_SETUP_CODE;
  expect(code, 'start_copy.sh --no-people sets VAULT_SETUP_CODE').toBeTruthy();

  fs.rmSync(FIRST_RUN_AXE, { force: true });
  await page.goto('/');
  await expect(page.getByLabel('Setup code')).toBeVisible();
  await checkA11y(page, 'the setup page', { writeDown: true });
  const adminPassword = password();
  await page.getByLabel('Setup code').fill(code);
  await page.getByLabel('User name').fill('ci-admin');
  await page.getByLabel('Password', { exact: true }).fill(adminPassword);
  await page.getByLabel('Same password again').fill(adminPassword);
  await page.getByRole('button', { name: 'Make admin account' }).click();
  await expect(page.getByRole('button', { name: 'Account menu' })).toBeVisible();
  await page.context().storageState({ path: ADMIN });

  // The admin adds a member through the same API the Users page uses.
  const firstPassword = password();
  const memberPassword = password();
  const made = await page.request.post('/api/users', { data: { username: 'ci-member', password: firstPassword } });
  expect(made.status()).toBe(201);

  const context = await browser.newContext();
  const member = await context.newPage();
  await member.goto('/');
  await expect(member.getByRole('button', { name: 'Sign in' })).toBeVisible();
  await checkA11y(member, 'the sign-in page', { writeDown: true });
  await member.getByLabel('User name').fill('ci-member');
  await member.getByLabel('Password', { exact: true }).fill(firstPassword);
  await member.getByRole('button', { name: 'Sign in' }).click();
  await expect(member.getByLabel('New password', { exact: true })).toBeVisible();
  await checkA11y(member, 'the pick-your-own-password page', { writeDown: true });
  await member.getByLabel('Current password').fill(firstPassword);
  await member.getByLabel('New password', { exact: true }).fill(memberPassword);
  await member.getByLabel('New password again').fill(memberPassword);
  await member.getByRole('button', { name: 'Change password' }).click();
  await expect(member.getByRole('button', { name: 'Account menu' })).toBeVisible();
  await context.storageState({ path: MEMBER });
  await context.close();

  savePeople({ member: memberPassword });
});
