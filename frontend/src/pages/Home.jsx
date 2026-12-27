import { useState } from 'react';
import { Link, useNavigate } from 'react-router';

export default function Home({ user }) {
  const [typed, setTyped] = useState('');
  const navigate = useNavigate();

  const search = (e) => {
    e.preventDefault();
    const q = typed.trim();
    navigate(q ? `/search?${new URLSearchParams({ q })}` : '/search');
  };

  return (
    <div className="space-y-6">
      <section className="card">
        <p className="shelfmark">Front hall</p>
        <h2 className="mt-1 text-2xl font-semibold">Welcome, {user.display_name || user.username}</h2>
        <p className="mt-2 text-sm text-muted">
          Every console on the timeline, and every game on its console&apos;s page.
        </p>
        <form role="search" onSubmit={search} className="mt-4 flex gap-2">
          <label className="flex-1">
            <span className="sr-only">Search The Vault</span>
            <input
              type="search"
              className="field"
              placeholder="Find a game, console, series or company"
              value={typed}
              onChange={(e) => setTyped(e.target.value)}
            />
          </label>
          <button type="submit" className="btn">
            Search
          </button>
        </form>
        <div className="mt-4 flex flex-wrap gap-2">
          <Link to="/timeline" className="btn-quiet">
            Open the timeline
          </Link>
          <Link to="/consoles" className="btn-quiet">
            Browse consoles
          </Link>
        </div>
      </section>
    </div>
  );
}
