import { useEffect, useState } from 'react';
import { Outlet } from 'react-router';
import SectionTabs from '../tabs.jsx';
import { api } from '../api.js';
import ThemeChoice from '../ThemeChoice.jsx';
import { Loading } from '../states.jsx';
import { useToast } from '../toast.js';
import SaveBar from '../SaveBar.jsx';
import { useUnsaved } from '../useUnsaved.jsx';
import { N, t } from '../i18n.js';

// Settings, split into sections like the other apps: a row of tabs along
// the top, each section its own page under /settings/<section>.

export const REGIONS = [
  { id: 'na', label: N('North America') },
  { id: 'eu', label: N('Europe') },
  { id: 'jp', label: N('Japan') },
];

export const SECTIONS = [
  { to: 'general', label: N('General') },
  { to: 'connections', label: N('Connections') },
  { to: 'data', label: N('Game data') },
  { to: 'api', label: N('API') },
];

export default function Settings() {
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">{t('Settings')}</h1>
      <SectionTabs label={t('Settings sections')} sections={SECTIONS} />
      <Outlet />
    </div>
  );
}

// Settings > General: light or dark on this device, which region's names
// and dates come first, and which version this server runs.
export function GeneralSettings({ themeChoice, onThemeChoice }) {
  const [region, setRegion] = useState(null);
  // What the server has, to tell whether anything changed.
  const [saved, setSaved] = useState(null);
  const [about, setAbout] = useState(null);
  const [error, setError] = useState(null);
  const toast = useToast();
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let live = true;
    api('/settings')
      .then((s) => {
        if (!live) return;
        setRegion(s.first_region);
        setSaved(s.first_region);
      })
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
    setError(null);
    try {
      const s = await api('/settings', { method: 'PUT', body: { first_region: region } });
      setRegion(s.first_region);
      setSaved(s.first_region);
      toast.show(t('Saved.'));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const dirty = region !== null && region !== saved;
  const leaving = useUnsaved(dirty);

  return (
    <div className="space-y-4">
      <SaveBar form="general-settings" dirty={dirty} busy={busy} />
      {onThemeChoice && <ThemeChoice choice={themeChoice} onChange={onThemeChoice} heading="h2" />}
      <form id="general-settings" onSubmit={save} className="card space-y-3" aria-labelledby="first-region">
        <h2 id="first-region" className="font-medium">
          {t('Region shown first')}
        </h2>
        <p className="text-sm text-muted">
          {t("A game's name and release date from this region come first; the others are listed under it.")}
        </p>
        {region === null && !error && <Loading shape="rows" count={1} />}
        {region !== null && (
          <fieldset className="flex flex-wrap gap-x-6 gap-y-1">
            <legend className="sr-only">{t('Region shown first')}</legend>
            {REGIONS.map((r) => (
              <label key={r.id} className="flex items-center gap-2 text-sm">
                <input type="radio" name="first_region" value={r.id} checked={region === r.id}
                  onChange={() => setRegion(r.id)} />
                {t(r.label)}
              </label>
            ))}
          </fieldset>
        )}
        {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      </form>
      {about && (
        <section className="card" aria-labelledby="about-server">
          <h2 id="about-server" className="font-medium">
            {t('About this server')}
          </h2>
          <p className="mt-2 text-sm text-muted">
            {about.app} {about.version}
          </p>
        </section>
      )}
      {leaving}
    </div>
  );
}
