// The main journeys, run once per project (light, dark, phone size). Each
// project uses its own game, so the three runs don't meet on one mark.
import { expect, test } from '@playwright/test';
import { ADMIN, MEMBER, checkA11y, noDialogs, people } from './helpers.mjs';

const GAME = { light: 0, dark: 1, phone: 2 };
const TITLES = ['Star Lancer', 'Moss Knight', 'Copper Comet'];

test.describe('a member', () => {
  test.use({ storageState: MEMBER });

  test('opens a console, then a game, and marks it as on the shelf', async ({ page }, info) => {
    const n = GAME[info.project.name];
    await page.goto('/consoles');
    await expect(page.getByRole('heading', { level: 1 })).toContainText('consoles');
    await checkA11y(page, 'Consoles');

    await page.locator('a[href$="/consoles/nes"]').first().click();
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Nintendo Entertainment System');
    await expect(page.locator(`a[href$="/games/ci-nes-${n}"]`)).toBeVisible();
    await checkA11y(page, "a console's page");

    await page.locator(`a[href$="/games/ci-nes-${n}"]`).click();
    await expect(page.getByRole('heading', { level: 1 })).toHaveText(TITLES[n]);
    await checkA11y(page, "a game's page");

    const own = page.getByRole('button', { name: 'I own this' });
    await own.click();
    await expect(page.getByRole('group', { name: 'How do you have it?' })).toBeVisible();
    await checkA11y(page, 'the how-do-you-have-it question');
    await page.getByRole('button', { name: 'On the shelf' }).click();
    await expect(own).toHaveAttribute('aria-pressed', 'true');
    await expect(page.getByRole('group', { name: 'How you have it' }).getByRole('button', { name: 'On the shelf' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );

    // It's on their list.
    await page.goto('/mine');
    await expect(page.getByText(TITLES[n]).first()).toBeVisible();
    await checkA11y(page, 'My games');
  });

  test('searches for a game and opens it', async ({ page }) => {
    await page.goto('/search?q=Moss');
    await expect(page.getByRole('link', { name: /Moss Knight/ }).first()).toBeVisible();
    await checkA11y(page, 'Search');
    await page.getByRole('link', { name: /Moss Knight/ }).first().click();
    await expect(page.getByRole('heading', { level: 1 })).toContainText('Moss Knight');
  });

  test('a game whose name is HTML shows the name as text', async ({ page }) => {
    const dialogs = noDialogs(page);
    await page.goto('/consoles/nes/games/ci-nes-20');
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('<img src=x onerror="alert(1)"> Script Kitty');
    await page.goto('/search?q=Script%20Kitty');
    await expect(page.getByText('Script Kitty').first()).toBeVisible();
    await expect(page.locator('img[src="x"]')).toHaveCount(0);
    expect(dialogs).toEqual([]);
  });
});

test('a member signs in and out', async ({ page }) => {
  await page.goto('/');
  await page.getByLabel('User name').fill('ci-member');
  await page.getByLabel('Password', { exact: true }).fill(people().member);
  await page.getByRole('button', { name: 'Sign in' }).click();
  const menu = page.getByRole('button', { name: 'Account menu' });
  await expect(menu).toBeVisible();
  await checkA11y(page, 'the home page');
  await menu.click();
  await page.getByRole('menuitem', { name: 'Sign out' }).click();
  await expect(page.getByRole('button', { name: 'Sign in' })).toBeVisible();
});

test.describe('the admin', () => {
  test.use({ storageState: ADMIN });

  test('opens System > Status, Settings and Users', async ({ page }) => {
    await page.goto('/system/status');
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
    await checkA11y(page, 'System > Status');
    await page.goto('/settings');
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
    await checkA11y(page, 'Settings');
    await page.goto('/users');
    await expect(page.getByText('ci-member').first()).toBeVisible();
    await checkA11y(page, 'Users');
  });
});
