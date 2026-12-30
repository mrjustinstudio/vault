import { Suspense } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { lazyPage } from './lazyPage.js';
import PageLoadProblem from './PageLoadProblem.jsx';

// After an update the old page files are gone: a tab still on the old
// version reloads once, and if that doesn't help it says so.
describe('a page whose code is gone after an update', () => {
  const reload = vi.fn();
  beforeEach(() => {
    sessionStorage.clear();
    reload.mockReset();
    vi.stubGlobal('location', { ...window.location, reload });
    vi.spyOn(console, 'error').mockImplementation(() => {});
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  const show = (Page) =>
    render(
      <PageLoadProblem>
        <Suspense fallback={<p>Loading</p>}>
          <Page />
        </Suspense>
      </PageLoadProblem>,
    );

  it('reloads the tab once to get the new version', async () => {
    const Page = lazyPage(() => Promise.reject(new TypeError('Failed to fetch dynamically imported module')));
    show(Page);
    await vi.waitFor(() => expect(reload).toHaveBeenCalledTimes(1));
    expect(screen.getByText('Loading')).toBeInTheDocument();
  });

  it('says so, with Try again, when the reload did not help', async () => {
    sessionStorage.setItem('thevault-reloaded-for-update', '1');
    const Page = lazyPage(() => Promise.reject(new TypeError('Failed to fetch dynamically imported module')));
    show(Page);
    expect(await screen.findByRole('alert')).toHaveTextContent("This page couldn't load.");
    expect(reload).not.toHaveBeenCalled();
  });

  it('forgets the reload once a page loads', async () => {
    sessionStorage.setItem('thevault-reloaded-for-update', '1');
    const Page = lazyPage(() => Promise.resolve({ default: () => <p>The page</p> }));
    show(Page);
    expect(await screen.findByText('The page')).toBeInTheDocument();
    expect(sessionStorage.getItem('thevault-reloaded-for-update')).toBeNull();
  });
});
