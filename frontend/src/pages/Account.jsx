import { useState } from 'react';
import { Link } from 'react-router';
import { api } from '../api.js';
import { withBase } from '../base.js';
import ConfirmDialog from '../ConfirmDialog.jsx';
import { LANGUAGES, browserLanguage, setLanguage, t } from '../i18n.js';
import { SOURCE } from '../system.js';
import ThemeChoice from '../ThemeChoice.jsx';
import ChangePassword from './ChangePassword.jsx';
import SignIns from './SignIns.jsx';
import { Controller } from '../controllers.jsx';
import { STYLE_LABEL } from '../ratings.js';
import { STYLE_IDS } from '../controllerShapes.js';

// Your own settings: light or dark on this device, your language, your
// password, whether the server's games are yours, whether others can pick
// games with you, and your data: take it, or delete it.

// The language the pages come in, saved on the account so it follows the
// person to every device. Empty follows the browser's.
function Language({ user, onDone }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const choose = async (code) => {
    setBusy(true);
    setError(null);
    try {
      await api('/me/language', { method: 'PUT', body: { language: code || null } });
      await setLanguage(code || browserLanguage());
      onDone?.();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="card max-w-sm space-y-3" aria-labelledby="language-title">
      <h2 id="language-title" className="text-lg font-medium">{t('Language')}</h2>
      <p className="text-sm text-muted">
        {t("The Vault's pages come in this language on every device you sign in on. Names of games, consoles and companies stay as they are.")}
      </p>
      <select className="field" aria-label={t('Language')} value={user.language || ''} disabled={busy}
        onChange={(e) => choose(e.target.value)}>
        <option value="">{t('Follow my browser')}</option>
        {LANGUAGES.map((l) => (
          <option key={l.code} value={l.code} lang={l.code}>{l.name}</option>
        ))}
      </select>
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      <p className="text-xs text-muted">
        {t('The Spanish, French, German and Portuguese (Brazil) words were translated by machine, so some may be off. Fixes are welcome: {guide}.', {
          guide: (
            <a href={`${SOURCE}/blob/main/TRANSLATING.md`} className="text-copper underline underline-offset-2 hover:decoration-2">{t('how to help translate')}</a>
          ),
        })}
      </p>
    </section>
  );
}

function ServerGames({ user, onDone }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const change = async (mine) => {
    setBusy(true);
    setError(null);
    try {
      await api('/me/server-games', { method: 'PUT', body: { mine } });
      await onDone();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="card max-w-sm space-y-2" aria-labelledby="server-games">
      <h2 id="server-games" className="text-lg font-medium">
        {t('Games on the server')}
      </h2>
      <label className="flex items-start gap-2 text-sm">
        <input
          type="checkbox"
          className="mt-1"
          checked={Boolean(user.server_games_mine)}
          disabled={busy}
          onChange={(e) => change(e.target.checked)}
        />
        <span>{t("Count the games in the server's library as mine")}</span>
      </label>
      <p className="text-xs text-muted">{t('When this is off, they show as “Server” instead of “Owned”.')}</p>
      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
    </section>
  );
}

// Picking together: off until the person turns it on (api/play.py). The
// words say plainly what it gives away.
function PickTogether({ user, onDone }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const change = async (on) => {
    setBusy(true);
    setError(null);
    try {
      await api('/me/pick-together', { method: 'PUT', body: { on } });
      await onDone();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="card max-w-sm space-y-2" aria-labelledby="pick-together">
      <h2 id="pick-together" className="text-lg font-medium">
        {t('Picking games together')}
      </h2>
      <label className="flex min-h-11 items-start gap-2 text-sm">
        <input
          type="checkbox"
          className="mt-1 size-5"
          checked={Boolean(user.pick_together)}
          disabled={busy}
          onChange={(e) => change(e.target.checked)}
        />
        <span>{t('Others here can pick games with you')}</span>
      </label>
      <p className="text-xs text-muted">
        {t('On “What should we play?” and For you, they could then work out which games you own or have finished. Turning it off counts at once.')}
      </p>
      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
    </section>
  );
}

// How this person's ratings are drawn, and whether everyone here sees them
// in "Our house". Each drawing is shown as it would look.
function Ratings({ user, onDone }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const send = async (path, body) => {
    setBusy(true);
    setError(null);
    try {
      await api(path, { method: 'PUT', body });
      await onDone();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };
  const chosen = user.controller_style || '';
  const choices = [['', t('Match the console'), 'twin'], ...STYLE_IDS.map((id) => [id, STYLE_LABEL[id], id])];

  return (
    <section className="card max-w-xl space-y-3" aria-labelledby="ratings-title">
      <h2 id="ratings-title" className="text-lg font-medium">
        {t('Ratings')}
      </h2>
      <fieldset className="space-y-2">
        <legend className="text-sm text-muted">{t('Draw my ratings with')}</legend>
        <div className="grid gap-1 sm:grid-cols-2">
          {choices.map(([id, name, look]) => (
            <label key={id || 'match'} className="flex min-h-11 items-center gap-3 rounded-md px-2 hover:bg-raised">
              <input
                type="radio"
                name="controller-style"
                className="size-5"
                checked={chosen === id}
                disabled={busy}
                onChange={() => send('/me/controller-style', { style: id || null })}
              />
              <span className="inline-flex items-center gap-0.5" aria-hidden="true">
                {id ? (
                  <>
                    <Controller style={look} size={22} />
                    <Controller style={look} state="half" size={22} />
                  </>
                ) : (
                  <>
                    <Controller style="flat" size={22} />
                    <Controller style="handheld" size={22} />
                  </>
                )}
              </span>
              <span className="text-sm">{name}</span>
            </label>
          ))}
        </div>
        <p className="text-xs text-muted">{t('“Match the console” draws an old joystick for an old console, a handheld for a handheld, and so on.')}</p>
      </fieldset>
      <label className="flex min-h-11 items-start gap-2 text-sm">
        <input
          type="checkbox"
          className="mt-1 size-5"
          checked={Boolean(user.share_ratings)}
          disabled={busy}
          onChange={(e) => send('/me/share-ratings', { on: e.target.checked })}
        />
        <span>{t('Share my ratings with everyone here')}</span>
      </label>
      <p className="text-xs text-muted">
        {t('A game’s page then shows “Our house”: the average rating of everyone who shares, and how many people that is. When only one or two people share, others can tell whose it is.')}
      </p>
      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
    </section>
  );
}

// Export my data and Delete my profile (STUDIO-GAPS.md, gap 8). Deleting
// asks for the password again and says what goes and what stays.
function YourData({ onDone }) {
  const [asking, setAsking] = useState(false);
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const close = () => {
    setAsking(false);
    setPassword('');
    setError(null);
  };
  const remove = async () => {
    if (!password) {
      setError(t('Type your password to delete your profile.'));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api('/me/delete', { method: 'POST', body: { password } });
      await onDone();
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  };

  return (
    <section className="card max-w-sm space-y-3" aria-labelledby="your-data">
      <h2 id="your-data" className="text-lg font-medium">
        {t('Your data')}
      </h2>
      <p className="text-sm text-muted">
        {t('What this server keeps about you, and who it asks, is on {page}.', {
          page: (
            <Link to="/privacy" className="text-copper underline underline-offset-2 hover:decoration-2">
              {t('Your data')}
            </Link>
          ),
        })}
      </p>
      <div className="flex flex-wrap gap-2">
        <a className="btn-quiet" href={withBase('/api/me/export')} download>
          {t('Export my data')}
        </a>
        <a className="btn-quiet" href={withBase('/api/me/export.csv')} download>
          {t('Export my list (CSV)')}
        </a>
        <Link to="/import" className="btn-quiet">
          {t('Bring my games from a file')}
        </Link>
        <button type="button" className="btn-danger" onClick={() => setAsking(true)}>
          {t('Delete my profile')}
        </button>
      </div>
      {asking && (
        <ConfirmDialog title={t('Delete your profile?')} action={t('Delete my profile')} busy={busy} onCancel={close} onConfirm={remove}>
          <div className="space-y-3">
            <p>
              {t("Your profile goes for good, with your owned and wanted marks, your play status and any API keys made with it. You're signed out at once.")}
            </p>
            <p>
              {t('What stays: the games and facts on the server, requests already sent to Requestarr, and any backup made before now, which keeps a copy until an admin deletes it. Export your data first if you want a copy.')}
            </p>
            <label className="block text-ink">
              <span className="mb-1 block text-sm font-medium">{t('Your password')}</span>
              <input
                type="password"
                autoComplete="current-password"
                className="field"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </label>
            {error && (
              <p role="alert" className="text-danger">
                {error}
              </p>
            )}
          </div>
        </ConfirmDialog>
      )}
    </section>
  );
}

export default function Account({ user, onDone, themeChoice, onThemeChoice }) {
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">{t('My account')}</h1>
      <div className="max-w-sm">
        <ThemeChoice choice={themeChoice} onChange={onThemeChoice} heading="h2" headingClass="text-lg font-medium" />
      </div>
      <Language user={user} onDone={onDone} />
      <div className="card max-w-sm">
        <h2 className="mb-4 text-lg font-medium">{t('Change my password')}</h2>
        <ChangePassword onDone={onDone} />
      </div>
      <SignIns onDone={onDone} />
      <ServerGames user={user} onDone={onDone} />
      <PickTogether user={user} onDone={onDone} />
      <Ratings user={user} onDone={onDone} />
      <YourData onDone={onDone} />
    </div>
  );
}
