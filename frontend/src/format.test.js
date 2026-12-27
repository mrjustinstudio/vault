import { describe, expect, it } from 'vitest';
import { formatDate, formatSize, formatUnits, kindLabel, ordinal, runText } from './format.js';

describe('format', () => {
  it('shows dates as precisely as they are known', () => {
    expect(formatDate('1983-07-15')).toBe('Jul 15, 1983');
    expect(formatDate('1986-09')).toBe('Sep 1986');
    expect(formatDate('1989')).toBe('1989');
    expect(formatDate(null)).toBe('');
  });

  it('shows units sold in words people use', () => {
    expect(formatUnits(61910000)).toBe('61.9 million');
    expect(formatUnits(155000000)).toBe('155 million');
    expect(formatUnits(2000000)).toBe('2 million');
    expect(formatUnits(850000)).toBe('850,000');
    expect(formatUnits(null)).toBe('');
  });

  it('names generations and kinds', () => {
    expect([1, 2, 3, 4, 9, 11, 12, 13, 21].map(ordinal)).toEqual([
      '1st', '2nd', '3rd', '4th', '9th', '11th', '12th', '13th', '21st',
    ]);
    expect(kindLabel('handheld')).toBe('Handheld');
    expect(kindLabel('odd')).toBe('odd');
  });

  it("says how long a console ran, and when that isn't known", () => {
    expect(runText({ start: 1983, end: 2003, end_status: 'ended' })).toBe('1983 to 2003');
    expect(runText({ start: 1995, end: 1995, end_status: 'ended' })).toBe('1995');
    expect(runText({ start: 2020, end: 2026, end_status: 'on_sale' })).toBe('2020 to now');
    expect(runText({ start: 1989, end: 1995, end_status: 'unknown' })).toBe('1989, end not known');
    expect(runText({ start: null })).toBe('Launch date not known');
  });
});

describe('formatSize', () => {
  it('reads like a file size', () => {
    expect(formatSize(40976)).toBe('40 KB');
    expect(formatSize(700000100)).toBe('668 MB');
    expect(formatSize(4700000000)).toBe('4.4 GB');
    expect(formatSize(512)).toBe('512 bytes');
    expect(formatSize(null)).toBe('');
  });
});
