import { useEffect, useState } from 'react';
import { NavLink, Outlet } from 'react-router';
import { api } from '../api.js';

// Settings, split into sections like the other apps: a row of tabs along
// the top, each section its own page under /settings/<section>.

export const REGIONS = [
  { id: 'na', label: 'North America' },
  { id: 'eu', label: 'Europe' },
  { id: 'jp', label: 'Japan' },
];

export const SECTIONS = [
  { to: 'general', label: 'General' },
  { to: 'connections', label: 'Connections' },
  { to: 'data', label: 'Game data' },
];

const tab = ({ isActive }) =>
  `-mb-px inline-flex min-h-[44px] items-center whitespace-nowrap border-b-2 px-4 text-sm transition-colors ${
    isActive ? 'border-copper text-copper' : 'border-transparent text-muted hover:text-ink'
  }`;

export default function Settings() {
  return (
    <div className="space-y-6">
      <h2 className="text-2xl font-semibold">Settings</h2>
      {/* On a narrow phone the tabs scroll sideways inside their own row. */}
      <nav aria-label="Settings sections" className="overflow-x-auto">
        <ul className="flex min-w-max gap-1 border-b border-line">
          {SECTIONS.map((s) => (
            <li key={s.to}>
              <NavLink to={s.to} className={tab}>
                {s.label}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
      <Outlet />
    </div>
  );
}

// Settings > General: which region's names and dates come first, and which
// version this server runs.
export function GeneralSettings() {
  const [region, setRegion] = useState(null);
  const [about, setAbout] = useState(null);
  const [error, setError] = useState(null);
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let live = true;
    api('/settings')
      .then((s) => live && setRegion(s.first_region))
      .catch((err) => live && setError(err.message));
    api('/system/status')
      .then((s) => live && setAbout(s))
      .catch(() => {});
    return () => {
      live = false;
    };
  }, []);

  const save = async (e) => {
    e.preventDefault();
    setBusy(true);
    setSaved(false);
    setError(null);
    try {
      const s = await api('/settings', { method: 'PUT', body: { first_region: region } });
      setRegion(s.first_region);
      setSaved(true);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4">
      <form onSubmit={save} className="card space-y-3" aria-labelledby="first-region">
        <h3 id="first-region" className="font-medium">
          Region shown first
        </h3>
        <p className="text-sm text-muted">
          A game&apos;s name and release date from this region come first; the others are listed under it.
        </p>
        {region === null && !error && <p className="text-sm text-muted">Loading…</p>}
        {region !== null && (
          <fieldset className="flex flex-wrap gap-x-6 gap-y-1">
            <legend className="sr-only">Region shown first</legend>
            {REGIONS.map((r) => (
              <label key={r.id} className="flex items-center gap-2 text-sm">
                <input type="radio" name="first_region" value={r.id} checked={region === r.id}
                  onChange={() => setRegion(r.id)} />
                {r.label}
              </label>
            ))}
          </fieldset>
        )}
        {error && <p role="alert" className="text-sm text-danger">{error}</p>}
        {saved && <p role="status" className="text-sm text-ok">Saved.</p>}
        <button className="btn" disabled={busy || region === null}>Save</button>
      </form>
      {about && (
        <section className="card" aria-labelledby="about-server">
          <h3 id="about-server" className="font-medium">
            About this server
          </h3>
          <p className="mt-2 text-sm text-muted">
            {about.app} {about.version}
          </p>
        </section>
      )}
    </div>
  );
}
