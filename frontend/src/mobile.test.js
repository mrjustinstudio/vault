import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';

const css = readFileSync(resolve(process.cwd(), 'src/index.css'), 'utf8');

describe('phones', () => {
  it("don't zoom on a double tap but can still pinch-zoom", () => {
    expect(css).toMatch(/\*\s*\{\s*touch-action:\s*manipulation;/);
    expect(css).not.toMatch(/user-scalable/);
  });

  it("don't zoom into text boxes", () => {
    expect(css).toMatch(/font-size:\s*16px/);
  });

  it('give everything tappable 44px, on touch tablets too', () => {
    const touch = css.split('@media (max-width: 767px), (pointer: coarse)');
    expect(touch).toHaveLength(3);
    expect(touch[1]).toMatch(/button,\s*select,\s*\.field\s*\{\s*min-height:\s*44px;/);
    expect(touch[2]).toMatch(/\.tap,\s*a\.btn,\s*a\.btn-quiet\s*\{[^}]*min-height:\s*44px;/);
  });
});
