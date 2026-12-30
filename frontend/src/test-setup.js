import '@testing-library/jest-dom/vitest';
import { afterEach, vi } from 'vitest';
import { cleanup } from '@testing-library/react';
import { headingSkips } from './headings.testutil.js';

afterEach(() => {
  // Every page and state a test leaves on screen: headings go up one level
  // at a time (axe's heading-order check, in every unit test).
  const skips = headingSkips(document.body, { anyStart: true });
  cleanup();
  if (skips.length) throw new Error(`Headings skip a level: ${skips.join(', ')}`);
  vi.unstubAllGlobals();
});
