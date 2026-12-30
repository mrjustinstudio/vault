import { Link } from 'react-router';
import { t } from '../i18n.js';

// Phones: everything that doesn't fit in the bottom bar.
// Signing out is in the account menu at the top right (DESIGN-RULES.md, B1.4).
export default function More({ user }) {
  const links = [
    { to: '/mine', label: t('My games') },
    { to: '/account', label: t('My account') },
    { to: '/credits', label: t('Sources and credits') },
    ...(user.is_admin
      ? [
          { to: '/users', label: t('Users') },
          { to: '/settings', label: t('Settings') },
          { to: '/system', label: t('System') },
        ]
      : []),
  ];
  return (
    <div className="card max-w-md">
      <h1 className="text-2xl font-semibold">{t('More')}</h1>
      <p className="mb-4 mt-1 text-sm text-muted">{t('Signed in as {name}', { name: user.display_name || user.username })}</p>
      <ul className="divide-y divide-line">
        {links.map((l) => (
          <li key={l.to}>
            <Link to={l.to} className="block py-3 text-ink hover:text-copper">
              {l.label}
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
