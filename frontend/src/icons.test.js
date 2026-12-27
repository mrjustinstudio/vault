import { existsSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';

// The tab icon and the home-screen icon: the files are in public/ (copied
// to the site's root when it's built) and the page points at them.
const root = process.cwd();
const html = readFileSync(resolve(root, 'index.html'), 'utf8');
const pub = (name) => resolve(root, 'public', name);

describe('icons', () => {
  it('has a favicon, with a picture fallback', () => {
    expect(html).toContain('<link rel="icon" href="/favicon.svg" type="image/svg+xml" />');
    expect(html).toContain('<link rel="icon" href="/favicon-32.png" sizes="32x32" type="image/png" />');
    expect(readFileSync(pub('favicon.svg'), 'utf8')).toMatch(/^<svg xmlns="http:\/\/www.w3.org\/2000\/svg"/);
    expect(existsSync(pub('favicon-32.png'))).toBe(true);
  });

  it('has a home-screen icon for phones', () => {
    expect(html).toContain('<link rel="apple-touch-icon" href="/apple-touch-icon.png" />');
    expect(html).toContain('<link rel="manifest" href="/manifest.json" />');
    const manifest = JSON.parse(readFileSync(pub('manifest.json'), 'utf8'));
    expect(manifest.name).toBe('The Vault');
    const sizes = manifest.icons.map((i) => i.sizes);
    expect(sizes).toEqual(expect.arrayContaining(['192x192', '512x512']));
    for (const icon of manifest.icons) {
      expect(existsSync(pub(icon.src.slice(1)))).toBe(true);
    }
    // A PNG starts with the same eight bytes every time.
    const png = readFileSync(pub('apple-touch-icon.png'));
    expect([...png.subarray(0, 8)]).toEqual([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);
    expect(png.readUInt32BE(16)).toBe(180);
  });
});
