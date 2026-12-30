import { useEffect, useRef } from 'react';
import { NavLink, useLocation } from 'react-router';
import { t } from './i18n.js';

// Underline tabs, only on Settings-like pages (DESIGN-RULES.md, C4): one row
// along the top, each section its own page. On a narrow phone the row
// scrolls sideways inside itself, with the open section brought into view.
// Each section's label is an English key (marked with N()), drawn with t().
const tab = ({ isActive }) =>
  `-mb-px inline-flex min-h-[44px] items-center whitespace-nowrap border-b-2 px-4 text-sm transition-colors ${
    isActive ? 'border-copper text-copper' : 'border-transparent text-muted hover:text-ink'
  }`;

export default function SectionTabs({ label, sections }) {
  const row = useRef(null);
  const { pathname } = useLocation();
  useEffect(() => {
    row.current?.querySelector('[aria-current="page"]')?.scrollIntoView?.({ block: 'nearest', inline: 'nearest' });
  }, [pathname]);
  return (
    <nav ref={row} aria-label={label} className="overflow-x-auto">
      <ul className="flex min-w-max gap-1 border-b border-line">
        {sections.map((s) => (
          <li key={s.to}>
            <NavLink to={s.to} className={tab}>
              {t(s.label)}
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  );
}
