import { beforeEach, describe, expect, it } from 'vitest';
import { resolveTheme, savedChoice, storeChoice, THEME_CHOICES } from './theme.js';

beforeEach(() => {
  localStorage.clear();
});

describe('theme', () => {
  it('offers System, Light and Dark, System first', () => {
    expect(THEME_CHOICES.map((c) => c.id)).toEqual(['system', 'light', 'dark']);
  });

  it('starts on System, and keeps an older Light or Dark choice', () => {
    expect(savedChoice()).toBe('system');
    localStorage.setItem('vault-theme', 'light');
    expect(savedChoice()).toBe('light');
    localStorage.setItem('vault-theme', 'purple');
    expect(savedChoice()).toBe('system');
  });

  it('turns System into the device setting', () => {
    expect(resolveTheme('system', true)).toBe('light');
    expect(resolveTheme('system', false)).toBe('dark');
    expect(resolveTheme('light', false)).toBe('light');
    expect(resolveTheme('dark', true)).toBe('dark');
  });

  it('keeps the choice and shows it', () => {
    expect(storeChoice('dark')).toBe('dark');
    expect(localStorage.getItem('vault-theme')).toBe('dark');
    expect(document.documentElement.dataset.theme).toBe('dark');
  });
});
