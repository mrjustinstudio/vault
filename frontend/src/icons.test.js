import { existsSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';

// The tab icon and the home-screen icon: the files are in public/ (copied
// to the site's root when it's built) and the page points at them.
const root = process.cwd();
const html = readFileSync(resolve(root, 'index.html'), 'utf8');
const pub = (name) => resolve(root, 'public', name);

const isPng = (name, size) => {
  const png = readFileSync(pub(name));
  return (
    png.subarray(0, 8).equals(Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a])) &&
    png.readUInt32BE(16) === size &&
    png.readUInt32BE(20) === size
  );
};

describe('icons', () => {
  it('has a favicon, with a picture fallback', () => {
    expect(html).toContain('<link rel="icon" href="/favicon.svg" type="image/svg+xml" />');
    expect(readFileSync(pub('favicon.svg'), 'utf8')).toMatch(/^<svg xmlns="http:\/\/www.w3.org\/2000\/svg"/);
  });

  it('has a light and a dark icon that follow the browser', () => {
    // favicon.svg holds both and switches by itself.
    const svg = readFileSync(pub('favicon.svg'), 'utf8');
    expect(svg).toContain('@media (prefers-color-scheme: dark)');
    expect(svg).toContain('<g class="light">');
    expect(svg).toContain('<g class="dark">');
    for (const mode of ['light', 'dark']) {
      const media = `media="(prefers-color-scheme: ${mode})"`;
      expect(html).toContain(`<link rel="icon" href="/icons/icon-${mode}.svg" type="image/svg+xml" ${media} />`);
      expect(html).toContain(
        `<link rel="icon" href="/icons/favicon-${mode}-32.png" sizes="32x32" type="image/png" ${media} />`,
      );
      expect(readFileSync(pub(`icons/icon-${mode}.svg`), 'utf8')).toMatch(/^<svg xmlns=/);
      expect(isPng(`icons/favicon-${mode}-32.png`, 32)).toBe(true);
      expect(isPng(`icons/icon-${mode}-192.png`, 192)).toBe(true);
      expect(isPng(`icons/icon-${mode}-512.png`, 512)).toBe(true);
    }
    // The browser's bar starts in the device's colors too.
    expect(html).toContain('<meta name="theme-color" content="#f3efe7" media="(prefers-color-scheme: light)" />');
    expect(html).toContain('<meta name="theme-color" content="#111316" media="(prefers-color-scheme: dark)" />');
  });

  it('has a home-screen icon for phones', () => {
    expect(html).toContain('<link rel="apple-touch-icon" href="/apple-touch-icon.png" />');
    expect(html).toContain('<link rel="manifest" href="/manifest.json" />');
    const manifest = JSON.parse(readFileSync(pub('manifest.json'), 'utf8'));
    expect(manifest.name).toBe('The Vault');
    const sizes = manifest.icons.map((i) => i.sizes);
    expect(sizes).toEqual(expect.arrayContaining(['192x192', '512x512']));
    // Relative to the manifest, so they work under a URL base too.
    expect(manifest.start_url).toBe('.');
    for (const icon of manifest.icons) {
      expect(icon.src.startsWith('/')).toBe(false);
      expect(existsSync(pub(icon.src))).toBe(true);
    }
    expect(manifest.icons.some((i) => i.purpose === 'maskable')).toBe(true);
    expect(isPng('apple-touch-icon.png', 180)).toBe(true);
  });
});
