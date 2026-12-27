import { Link } from 'react-router';

// Phones: everything that doesn't fit in the bottom bar.
export default function More({ user, onSignOut }) {
  const links = [
    { to: '/mine', label: 'My games' },
    { to: '/account', label: 'My account' },
    { to: '/credits', label: 'Sources and credits' },
    ...(user.is_admin
      ? [
          { to: '/users', label: 'Profiles' },
          { to: '/settings', label: 'Settings' },
          { to: '/logs', label: 'Logs' },
        ]
      : []),
  ];
  return (
    <div className="card max-w-md">
      <p className="shelfmark">Signed in as</p>
      <h2 className="mb-4 mt-1 text-lg font-medium">{user.display_name || user.username}</h2>
      <ul className="divide-y divide-line">
        {links.map((l) => (
          <li key={l.to}>
            <Link to={l.to} className="block py-3 text-ink hover:text-copper">
              {l.label}
            </Link>
          </li>
        ))}
      </ul>
      <button className="btn-quiet mt-4" onClick={onSignOut}>Sign out</button>
    </div>
  );
}
