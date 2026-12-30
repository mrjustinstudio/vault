import { describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Controller, RatingPicker, RatingShown } from './controllers.jsx';
import { SHAPES, STYLE_IDS, controllersFor, styleFor, styleForConsole } from './controllerShapes.js';
import { STYLE_LABEL, nextRating } from './ratings.js';

describe('rating controllers', () => {
  it('shows a rating as five controllers to the nearest half', () => {
    expect(controllersFor(60)).toEqual(['full', 'full', 'full', 'none', 'none']);
    expect(controllersFor(70)).toEqual(['full', 'full', 'full', 'half', 'none']);
    expect(controllersFor(0)).toEqual(['none', 'none', 'none', 'none', 'none']);
    expect(controllersFor(100)).toEqual(['full', 'full', 'full', 'full', 'full']);
    expect(controllersFor(84)).toEqual(['full', 'full', 'full', 'full', 'none']);
    expect(controllersFor(null)).toEqual([]);
  });

  it('gives 20 a controller, and the half below on a second tap', () => {
    expect(nextRating(null, 2)).toBe(60);
    expect(nextRating(60, 2)).toBe(50);
    expect(nextRating(50, 2)).toBe(60);
    expect(nextRating(73, 0)).toBe(20);
  });

  it('matches each console, or the person’s own pick', () => {
    expect(styleForConsole('a2600')).toBe('stick');
    expect(styleForConsole('n64')).toBe('three');
    expect(styleForConsole('gba')).toBe('handheld');
    expect(styleForConsole({ slug: 'new-thing', kind: 'handheld' })).toBe('handheld');
    expect(styleForConsole({ slug: 'new-pc', kind: 'computer' })).toBe('keyboard');
    // Sticks side by side for PlayStation, offset for Xbox, GameCube and
    // Dreamcast; Switch and Wii U are handhelds.
    for (const slug of ['ps1', 'ps2', 'ps3', 'ps4', 'ps5']) expect(styleForConsole(slug)).toBe('twin');
    for (const slug of ['xbox', 'xbox360', 'xboxone', 'xboxseries', 'gamecube', 'dreamcast']) {
      expect(styleForConsole(slug)).toBe('offset');
    }
    for (const slug of ['switch', 'switch2', 'wiiu']) expect(styleForConsole(slug)).toBe('handheld');
    expect(styleForConsole({ slug: 'new-thing', kind: 'home' })).toBe('twin');
    expect(styleForConsole(null)).toBe('twin');
    expect(styleFor({ controller_style: 'flat' }, 'n64')).toBe('flat');
    expect(styleFor({ controller_style: null }, 'n64')).toBe('three');
    expect(styleFor({ controller_style: 'gone' }, 'wii')).toBe('remote');
    // Every drawing has a name, and every name a drawing.
    expect(Object.keys(STYLE_LABEL).sort()).toEqual([...STYLE_IDS].sort());
    for (const id of STYLE_IDS) expect(SHAPES[id].body.length).toBeGreaterThan(0);
    expect(STYLE_IDS).toHaveLength(10);
    expect(STYLE_LABEL.twin).toBe('Pad with side-by-side sticks');
    expect(STYLE_LABEL.offset).toBe('Pad with offset sticks');
  });

  it('draws every direction pad as one outline, so its outline has no lines crossing inside', () => {
    // A pad is one path of twelve straight sides (eleven drawn, z closes the
    // last), never two rectangles laid across each other. Seven styles have one.
    const pads = STYLE_IDS.flatMap((id) => SHAPES[id].holes.filter(([tag, a]) => tag === 'path' && /h.*v.*h.*v/.test(a.d)));
    expect(pads).toHaveLength(7);
    for (const [, a] of pads) {
      expect(a.d.match(/[hv]/g)).toHaveLength(11);
      expect(a.d.endsWith('z')).toBe(true);
    }
    const twin = SHAPES.twin.holes.find(([tag]) => tag === 'path');
    expect(twin[1].d).toBe('M5.2 7.65h1.4v1.25h1.25v1.4h-1.25v1.25h-1.4v-1.25h-1.25v-1.4h1.25z');
  });

  it('says a shown rating in words', () => {
    render(<RatingShown rating={60} style="flat" />);
    expect(screen.getByRole('img', { name: '60 out of 100' })).toBeInTheDocument();
  });

  it('rates with a tap, a second tap for the half, and clears', async () => {
    const onChange = vi.fn();
    const { rerender } = render(<RatingPicker value={null} style="twin" onChange={onChange} />);
    expect(screen.getByText('Not rated')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Clear rating' })).not.toBeInTheDocument();
    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: 'Rate 60 out of 100' }));
    expect(onChange).toHaveBeenLastCalledWith(60);

    rerender(<RatingPicker value={60} style="twin" onChange={onChange} />);
    expect(screen.getByText('60 out of 100')).toBeInTheDocument();
    // The third controller now offers its half.
    await user.click(screen.getByRole('button', { name: 'Rate 50 out of 100' }));
    expect(onChange).toHaveBeenLastCalledWith(50);
    await user.click(screen.getByRole('button', { name: 'Clear rating' }));
    expect(onChange).toHaveBeenLastCalledWith(null);
    expect(screen.getByRole('slider', { name: 'Exact number' })).toHaveValue('60');
  });

  it('saves the exact number a moment after the slider stops', async () => {
    vi.useFakeTimers();
    try {
      const onChange = vi.fn();
      render(<RatingPicker value={40} style="twin" onChange={onChange} />);
      const slider = screen.getByRole('slider', { name: 'Exact number' });
      const { fireEvent } = await import('@testing-library/react');
      fireEvent.change(slider, { target: { value: '73' } });
      expect(screen.getByText('73 out of 100')).toBeInTheDocument();
      expect(onChange).not.toHaveBeenCalled();
      vi.advanceTimersByTime(600);
      expect(onChange).toHaveBeenCalledWith(73);
    } finally {
      vi.useRealTimers();
    }
  });

  it('has no slider when it is only for quick rating', () => {
    render(<RatingPicker value={80} style="twin" onChange={() => {}} exact={false} />);
    expect(screen.queryByRole('slider')).not.toBeInTheDocument();
  });
});

describe('a half controller', () => {
  it('is the filled left half and the outline right half, never one over the other', () => {
    for (const style of STYLE_IDS) {
      const { container, unmount } = render(<Controller style={style} state="half" />);
      const outline = container.querySelector('rect.fill-muted');
      const filled = container.querySelector('rect.fill-copper');
      const clipOf = (el) => container.querySelector(`clipPath[id="${el.getAttribute('clip-path').slice(5, -1)}"] rect`);
      expect(clipOf(filled).getAttribute('x')).toBe('-1');
      expect(clipOf(filled).getAttribute('width')).toBe('13');
      expect(clipOf(outline).getAttribute('x')).toBe('12');
      expect(clipOf(outline).getAttribute('width')).toBe('13');
      unmount();
    }
    // Full and empty ones aren't cut.
    const { container } = render(<Controller state="none" />);
    expect(container.querySelector('rect.fill-muted').getAttribute('clip-path')).toBeNull();
  });
});
