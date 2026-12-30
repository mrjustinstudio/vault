// The browser journeys of the quality checks (.github/workflows/quality.yml),
// against the throwaway copy start_copy.sh starts with --no-people.
//
// first-run makes the first admin on the setup page and a member who picks
// their own password, and saves both sign-ins in state/. The same journeys
// then run three times: light, dark, and at phone size. Every page they open
// is checked with axe (helpers.mjs). A problem axe finds fails its test but
// stops nothing: first-run only writes its pages' problems down, and its
// teardown, "first-run axe", fails on them after every journey has run.
//
// One at a time on purpose: every project shares one small database.
// No traces or videos: they would keep what was typed, passwords included.
import { defineConfig, devices } from '@playwright/test';

const journeys = { dependencies: ['first-run'], testIgnore: /first-run/ };

export default defineConfig({
  testDir: './journeys',
  outputDir: './results',
  fullyParallel: false,
  workers: 1,
  retries: 0,
  forbidOnly: true,
  timeout: 60_000,
  reporter: [['list'], ['html', { open: 'never', outputFolder: './report' }]],
  use: {
    baseURL: process.env.VAULT_URL || 'http://127.0.0.1:6809',
    trace: 'off',
    video: 'off',
    screenshot: 'only-on-failure',
  },
  projects: [
    { name: 'first-run', testMatch: /first-run\.spec\.mjs/, teardown: 'first-run axe' },
    { name: 'first-run axe', testMatch: /first-run-axe\.spec\.mjs/ },
    { name: 'light', ...journeys, use: { ...devices['Desktop Chrome'], colorScheme: 'light' } },
    { name: 'dark', ...journeys, use: { ...devices['Desktop Chrome'], colorScheme: 'dark' } },
    { name: 'phone', ...journeys, use: { ...devices['Pixel 7'], colorScheme: 'light' } },
  ],
});
