import { describe, expect, it } from 'vitest';
import { formatDate, formatDay, formatMoment, formatSize, formatUnits, formatWhen, kindLabel, ordinal, runText } from './format.js';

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

describe('moments', () => {
  // Built from local parts, so the test reads the same in any time zone.
  const at = new Date(2026, 11, 29, 13, 4, 5);

  it('reads "Dec 29, 2026" and "1:04 PM" everywhere', () => {
    expect(formatDay(at)).toBe('Dec 29, 2026');
    expect(formatMoment(at)).toBe('Dec 29, 2026, 1:04 PM');
    expect(formatMoment(at.toISOString(), { seconds: true })).toBe('Dec 29, 2026, 1:04:05 PM');
  });

  it('says how long ago, or how soon, under a day away', () => {
    const now = at.getTime();
    expect(formatWhen(new Date(now - 20 * 1000), now)).toBe('just now');
    expect(formatWhen(new Date(now - 5 * 60 * 1000), now)).toBe('5 minutes ago');
    expect(formatWhen(new Date(now - 2 * 3600 * 1000), now)).toBe('2 hours ago');
    expect(formatWhen(new Date(now + 3 * 3600 * 1000), now)).toBe('in 3 hours');
    expect(formatWhen(new Date(now - 26 * 3600 * 1000), now)).toBe('Dec 28, 2026, 11:04 AM');
  });

  it('leaves missing or broken values empty', () => {
    expect(formatMoment(null)).toBe('');
    expect(formatDay('not a date')).toBe('');
    expect(formatWhen(undefined)).toBe('');
  });
});
