import { Link } from 'react-router';
import { N, t } from '../i18n.js';

// What The Vault keeps about people and who else it talks to
// (STUDIO-GAPS.md, gap 8). Keep it true: change it with the code.

const KEPT = [
  N('Your user name, the name shown for you, and whether you are an admin.'),
  N('Your password, only as a scrambled copy that can’t be turned back into the password.'),
  N('When your profile was made, when you last signed in, and when you last changed your password.'),
  N('Where you’re signed in: for each browser or phone, only its browser and system names, when it signed in and when it was last used. Signing it out removes it.'),
  N('The games you marked as owned or wanted, and how each request in Requestarr stands.'),
  N('Your play status for each game, with the days you started and finished.'),
  N('Your Requestarr name, if an admin linked your profile to Requestarr.'),
  N('API keys an admin made, by name, only as a scrambled copy.'),
  N('The language you picked for the pages.'),
  N('Events, which admins see on System: what was changed and by whom, with user names, for 90 days. When your profile is removed, or you delete it, your name comes out of every event.'),
];

// Who the server asks (names, never translated; three names are joined
// where they are drawn) and why, as one sentence with {who} in it.
const ASKED = [
  [['Wikidata', 'Wikipedia', 'Wikimedia Commons'], N('{who} for console, company and series facts and their pictures.')],
  ['IGDB', N('{who} for game details and covers, with the admin’s own key.')],
  ['Arcadarr', N('{who} on this server, for the list of games in its library.')],
  [
    'Requestarr',
    N('{who} on this server, when you press “I want this” and your profile is linked: it gets the game and your Requestarr name.'),
  ],
  ['GitHub', N('{who} to check for a new version, if an admin left that on: it gets only the app’s name and version.')],
];

export default function Privacy() {
  return (
    <div className="max-w-2xl space-y-6">
      <div>
        <p className="shelfmark">{t('About')}</p>
        <h1 className="mt-1 text-2xl font-semibold">{t('Your data')}</h1>
        <p className="mt-2 text-sm text-muted">
          {t('The Vault runs on your own server. Nothing is sent to its makers, and there are no ads, tracking or analytics.')}
        </p>
      </div>

      <section aria-labelledby="kept" className="card space-y-2">
        <h2 id="kept" className="font-medium">
          {t('What this server keeps about you')}
        </h2>
        <ul className="list-disc space-y-1 pl-5 text-sm">
          {KEPT.map((line) => (
            <li key={line}>{t(line)}</li>
          ))}
        </ul>
        <p className="text-sm text-muted">
          {t('The server’s console log, which the container keeps, lists each page asked for with the address it came from. Its own log also notes failed sign-ins with their address; older lines roll off on their own. Backups hold a copy of all of this until an admin deletes them.')}
        </p>
      </section>

      <section aria-labelledby="asked" className="card space-y-2">
        <h2 id="asked" className="font-medium">
          {t('Who the server asks')}
        </h2>
        <p className="text-sm text-muted">
          {t('Your browser only talks to this server, which also serves the pictures. The server asks these, and none of them get your marks or play status:')}
        </p>
        <ul className="list-disc space-y-1 pl-5 text-sm">
          {ASKED.map(([names, what]) => {
            const who = Array.isArray(names) ? t('{a}, {b} and {c}', { a: names[0], b: names[1], c: names[2] }) : names;
            return <li key={what}>{t(what, { who: <span className="font-medium">{who}</span> })}</li>;
          })}
        </ul>
        <p className="text-sm text-muted">
          {t('Requests to Wikimedia carry the contact address the admin set, as Wikimedia asks.')}
        </p>
      </section>

      <section aria-labelledby="device" className="card space-y-2">
        <h2 id="device" className="font-medium">
          {t('On this device')}
        </h2>
        <p className="text-sm">
          {t('A sign-in cookie, and your choices for this device: light or dark, a narrow or wide menu, and a list or covers.')}
        </p>
      </section>

      <section aria-labelledby="yours" className="card space-y-2">
        <h2 id="yours" className="font-medium">
          {t('Take it with you, or delete it')}
        </h2>
        <p className="text-sm">
          {t('On {page}, {export} gives you a file with all of the above about you, and {delete} removes it from this server.', {
            page: (
              <Link to="/account" className="text-copper underline underline-offset-2 hover:decoration-2">
                {t('My account')}
              </Link>
            ),
            export: <b>{t('Export my data')}</b>,
            delete: <b>{t('Delete my profile')}</b>,
          })}
        </p>
      </section>
    </div>
  );
}
