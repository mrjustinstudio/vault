# Changelog

All notable changes to The Vault. Versions follow [Semantic Versioning](https://semver.org); while
it's in beta (0.x), a minor version may change how things work.

## 0.10.0-beta.2 (2026-12-30): third public beta

### Security

- After a person was removed, a browser they were still signed in on could open the account of
  the next person added. This affects 0.9.0 and 0.10.0-beta.1. Every new person now starts with
  a random session number, and for people added before this update, a sign-in made before their
  account existed is refused. Nobody is signed out by the update.
  What to do: update to 0.10.0-beta.2. Until you can, don't add a person after removing one.

### Added

- What should we play? (new page in the menu): choose how many are playing (just me, 2 or
  more, 4 or more, together or not), a mood (relaxed, quick fun, funny, scary, a good story,
  brainy) or a genre, and what to pick from (what we have, the server, my shelf, everything).
  Games you finished are left out unless you say. Pick for me draws one game at a time, with
  Another and Open; the list below shows every match, best first. The page says how many
  games IGDB couldn't answer for, rather than guessing. Scores weigh how many people rated a
  game, so one 100 from one critic can't come first. Only your own marks and play status are
  used. New API: `GET /api/play`, `/api/play/pick` and `/api/play/choices`.
- Picking games together: on What should we play?, **Who's playing** adds other people, so
  their shelves count and the games they finished are left out. Only people who turned on
  **Others here can pick games with you** on My account can be added. It is off for everyone
  to start, admins too, and the server checks it on every pick, so turning it off counts at
  once. Anyone else gets the same answer as a person who doesn't exist. New API:
  `GET /api/play/people`, `PUT /api/me/pick-together`, and `with` on the play routes.
- I own this asks once how you have the game: On the shelf (the cartridge or disc) or A file,
  or Don't say. The answer is remembered on that device for the next game, and can be changed on
  the game page with one tap. Owning a game on the shelf and having its file on the server stay
  two separate things.
- The API description (docs/openapi.json and `/openapi.json`) marks each operation only an
  admin may use as `x-admin-only`; it answers 403 to anyone else.
- New quality checks on GitHub (`.github/workflows/quality.yml`): secrets in the history, code
  patterns, the image's parts, who each route answers, odd input to every route, OWASP ZAP,
  browser journeys with accessibility checks in light, dark and phone size, and Lighthouse.

### Changed

- Bring my games: a list from another app (RomM, Playnite) comes in as files, unless its own
  form column says otherwise; The Vault's own CSV has a new `form` column (shelf, file or
  empty), which Export my list writes and the import reads. An own you set here without saying
  how takes the file's answer; one that says differently keeps yours. Export my data has it too.
- Behind the scenes, for the game filters coming next: each matched game's year, release days,
  scores, players, genres, themes and game modes are kept in two plain tables, worked out from
  the IGDB details The Vault already has. They fill by themselves at the first start after the
  update (a few seconds), and again after each IGDB reading. What IGDB doesn't say stays unknown
  and is never counted as "no".
- From the quality checks' first run:
  - Stricter browser rules: no inline styles at all (the start-problem page allows only its own
    style block), camera, microphone, location and other browser features turned off, and the
    pages kept apart from other sites' windows and files.
  - Faster on phones: the web files are sent compressed (the API's answers aren't), the built
    scripts are kept by the browser for a year, and each page's code loads when it is first
    opened. A tab still open from before an update reloads itself once to get the new
    version, rather than going blank.
  - The image no longer has pip, nor the old setuptools inside it.
  - GitHub Actions are pinned to exact versions.
  - Automatic quality runs happen only in the public repository; anyone can start one by hand.
  - The Lighthouse check runs a page again, at most twice, when Lighthouse itself crashes, and
    still writes the table for the pages that worked.
- Database schema 7 (forward only; a backup is made first): step 6 adds the game filter tables
  and how you own a game, step 7 the picking-together switch.

### Fixed

- A number too big for the database (in an address, a page number or a game id) is answered
  422, never a server error. Every whole-number value in the API now has a lowest and a
  highest value, and the API description says so.
- Headings go in order on every page, the sign-in, setup and first-password pages have a
  main area and a top heading, and links inside sentences are underlined. Settings > General's
  Appearance heading had come straight after the page title at the wrong level.

## 0.10.0-beta.1 (2026-12-30): second public beta

- A server running a beta is told when its full release, or a newer one, is out.
- The log no longer shows the first letters of an API key when one is made or taken back.
- Image tags: a beta is published as its version and `:beta`; a full release as its version,
  `:X.Y`, `:X`, `:latest` and `:beta`. Image tags no longer have a "v" (`1.0.0`, not `v1.0.0`).
  An older fix never moves a tag a newer release holds. Every tag points at the signed image.
- Bring my games (My account > Bring my games from a file): reads a CSV file, The Vault's own or
  a list from another app with a name and a platform per game (Playnite's export works as it
  comes), and shows what each row matched, the rows that fit several games for you to choose,
  and what won't come across, with why. Nothing is added until you confirm, only to your own
  list, and a backup is made first (kept: the last 3). Running it twice makes no doubles; what
  you set here wins over the file, except that "own" replaces "want". Wants from a file aren't
  sent to Requestarr. The list of what didn't come across can be saved as CSV. Playnite's
  "Played" and "On Hold" and RomM's "incomplete" have no play status here, so those games come
  as owned with none, and the preview says so.
- Export my list (CSV) on My account: your owned and wanted games and play status in the same
  CSV the import reads. Names that start like a spreadsheet formula are written so they won't
  run.
- docs/openapi.json: the API description, kept in step with the code by a test.
- Backup kinds (Daily, Made by hand…) now come in the chosen language.
- The account menu: a person icon at the top right of every page, as in Radarr, holds My
  account, the theme, the language, Keyboard shortcuts (also opens with ?), Restart for admins,
  and Sign out. Sign out and the theme button are no longer in the sidebar. Restart asks first,
  shows "Restarting…" and reloads the page by itself when The Vault is back; it says so instead
  when a data reading is running, and it's written to Events. Wide screens get a search box
  along the top, and / jumps to it.
- System > Events lists what was changed and who did it: users added, changed or removed,
  settings, connections, API keys, backups, data readings and more, newest first, with a
  filter. Events are kept 90 days; when someone is removed, or deletes their own profile,
  their name comes out of every event. (Database step 5.)
- Each person can pick the language The Vault's pages come in on My account: English,
  Spanish, French, German or Portuguese (Brazil), or follow the browser. It's saved on the
  account. Every page, and what the server says back (errors, check results), comes in the
  chosen language, with dates and numbers written its way. The four translations are made by
  machine, and TRANSLATING.md says how to help fix them. Names of games, consoles and
  companies stay as they are.
- The admin page Profiles is now called Users, as in our other apps. First-run setup says
  "admin account". Server messages and the backup counts use the same words.

- Releases: each image now carries a build record (SLSA provenance: the commit and workflow
  that built it) and a parts list (SBOM: every package inside it), and the GitHub release has
  both as files. Each image is also signed: `gh attestation verify
  oci://ghcr.io/mrjustinstudio/vault:<version> --owner mrjustinstudio` checks it was built
  from this repository's code by its release workflow.

- Copy diagnostics: System > Status has a button that copies a short report for a problem
  report (version, sizes, counts, checks, readings, recent warnings) and shows what it copied.
  It leaves out names, addresses, keys and file paths.

- Your data: My account has Export my data (a file with your own profile, marks, play status
  and key names, nothing about anyone else and no secrets) and Delete my profile (asks for your
  password and says what goes and what stays; the only admin can't delete themself). A new
  Your data page says what the server keeps and which outside services it asks.

- Console game lists and My games can show covers in a grid (Posters) as well as rows (List).
  Each cover has the game's name under it and one tag on its corner. Each device keeps its
  choice.

- Request tags (Asked, Approved, Downloading and so on) show on every game list: console lists,
  search results and series pages, not only My games. Search results and series pages also show
  Owned, Wanted and play status.
- My games shows how many games are on Owned and Wanted, as it already did for the play lists.

- Every page has one title in the same style, including Profiles, My account and the phone's
  More page.
- The theme button at the foot of the menu shows the theme in use and steps through System,
  Light and Dark (it only switched between light and dark).

- Dates and times read the same on every page: "Dec 29, 2026, 1:04 PM", or "2 hours ago" /
  "in 3 hours" when under a day away, with the exact time on hover. Logs show the seconds too.

- One way to save settings: **Save changes** sits at the top of Settings > General and in the
  Daily backups box, reads **No changes** until something changes, and Ctrl+S (Cmd+S) saves.
  Leaving the page with changes not saved asks first; closing or reloading the tab gets the
  browser's warning.
- Same words for the same thing: every Game data source has one **Load now** button (it said
  seven different things), saving a connection says **Save** (was "Check and save"), and the
  Requestarr check says **Test**.

- The menu has the person's own pages first, then an **Admin** section only admins see:
  Profiles, Settings and the new **System**. A number on System counts the checks that need a
  look, plus one when a new version is out.
- **System** has the same five pages as our other apps: **Status** (checks, each problem with a
  button to the page or guide that fixes it, About and More info), **Tasks** (every scheduled job
  with how often, last and next run, and **Run now**), **Backup**, **Updates** and **Logs**.
  Settings keeps General, Connections, Game data and API. The old addresses still work.
- **System > Updates** lists every version with its change notes from GitHub, marks **You're on
  this one**, and says how to install a newer one. The banner's **What's new** opens it, and
  **Hide** hides the banner until the next version.
- Logs read as a table (time, level, area, message), with the log files to download below.

- Removing or deleting something asks in a dialog, never the browser's own pop-up: a title that
  names the action, one sentence of what happens, Cancel and a red button named for it (Remove,
  Delete backup, Revoke key, Remove profile, Delete pictures). Esc, Cancel or a click outside
  keeps it; focus starts on Cancel and stays in the dialog.

- Every page has the same states as our other apps: pulsing placeholders shaped like the page
  while it loads ("Still working…" after 5 seconds), an error card with **Try again** and
  **Show details**, and empty lists that say what goes there with the button that fills them
  (My games: **Browse consoles**).
- Something that isn't set up yet is a grey note, not red, with a **Set up** button for admins
  (Game data and the consoles and timeline pages).
- A banner says when The Vault's server can't be reached; pages keep what they showed, and read
  again by themselves when it's back.
- Someone who isn't an admin and opens an admin page sees "Only admins can open …" with a way
  home, instead of "Page not found".
- "Saved." shows as a short note in the corner that goes away by itself.
- Clearer wording: "The newest backup is more than a day old." (was "1 days old"), and a failed
  connection check reads "…couldn't be reached (tried 4 times). Nothing was saved."

- Icons come from Lucide, the set all our apps share: the menu, the theme switch and the arrows
  on console and year pages. Settings has a cog, so it no longer looks like the sun. Only the
  icons used are bundled.
- Safe updates: before The Vault upgrades its database it always makes a backup, named for the
  version that last ran it (`vault-<when>-before-upgrade-from-0.9.1.zip`; a 0.9.0 database, which
  didn't record its version, gets `…-before-upgrade.zip`). If that backup can't be made, nothing
  is changed. Each start now records its version in the database for the next upgrade.
- When The Vault can't open its database (one a newer version made, a backup before an upgrade
  that failed, or an upgrade step that failed), it no longer stops: every page shows a plain
  explanation with numbered steps to fix it, the API answers 503, and the database is left as it
  was.

- A version tag now makes the GitHub release too, with that version's notes from this file. A tag
  with a hyphen (`v1.0.0-rc1`) is a pre-release and doesn't move the `:latest` image; any other
  tag is a full release, marked Latest.
- Light or dark: The Vault follows the device's setting by default, and each device can pick
  System, Light or Dark under Appearance on My account (and on Settings > General). The light
  colors are a little deeper so every text color keeps WCAG AA contrast, text boxes have clearer
  edges in both themes, and tick boxes and radio buttons are copper.
- The tab icon has a light and a dark version that follow the browser's own setting. The
  installed app and the iPhone home screen keep the dark icon.
- A real "not found" page, with a search box and a link home, for an address no page has and for
  a console, game, series, company or year the catalog doesn't hold. The server answers such
  addresses with status 404 (a missing console or game is looked up only for someone signed in).
- Backups on Settings > Backups: a daily backup (keep the last 7, or another number), Back up now,
  download, delete, and restore from a listed backup or an uploaded file. A restore always backs
  up how things are first, then reads the game lists and IGDB again. Backups contain keys and
  password hashes, so keep them private.
- New version notice: once a day The Vault asks GitHub for the latest full release and tells
  admins when a newer one is out. It can be turned off on Settings > Status.
- Settings > Status: the version, database, picture and backup sizes, the last backup, the last
  and next reading of each kind of data, and checks that fail for real. `/api/system/health` now
  answers only whether all is well and the version, with status 503 when it isn't.
- API keys on Settings > API, sent as the `X-Api-Key` header and shown once. The API description
  names both ways to sign in.
- Safe upgrades: the database has a schema version and numbered migrations; a test upgrades a
  database made by 0.9.0.
- Play status for each profile: playing, finished, backlog or dropped, with the days started and
  finished, apart from own and want. Console lists filter by it, and My games has a list for each.
- Game pages link developers and publishers to their company pages and series to their series
  pages where The Vault has one, and list the same game on other consoles ("Also on").
- Related games on game pages, from IGDB: editions, the main game or its DLC and expansions,
  remakes, remasters, ports, bundles and similar games, for games The Vault has. The first IGDB
  reading after the update fills them in, and starts within the hour.
- A URL base: `THEVAULT_URL_BASE=/vault` serves The Vault under a sub-path behind a reverse
  proxy, with pages, pictures, downloads, redirects, the API and the sign-in cookie all under
  it. The proxy may pass the sub-path on or strip it. Empty, the default, keeps the site's root.
  Settings > Status shows it when set.

## 0.9.0 (2026-12-27): first public beta

Before this, The Vault was built and run privately on one home server from December 2026:
profiles and sign-in, the console catalog and timeline, every game from the No-Intro and Redump
lists, IGDB details and pictures, search and series pages, "I own this" and "I want this" with
Arcadarr and Requestarr, and the Settings, Profiles and Logs pages. This file starts with the
first public version.

New in this version:

- A Sources and credits page, for everyone signed in: every source The Vault reads, its terms,
  how much this server holds from it, and the credit for every photo and logo.
- The Docker image runs as a plain user. It starts as root only to give `/data` to `PUID:PGID`
  (1000:1000 unless set), then switches before anything else runs, `docker exec` commands
  included. A data folder left to root by an older image is handed over on the first start.
- FastAPI's API pages are closed to visitors: `/openapi.json` answers signed-in profiles only,
  and `/docs` and `/redoc` lead there.
- Making the first admin needs a one-time setup code, which The Vault writes to its log and to
  `setup-code.txt` in the data folder on a fresh install. Being on the home network alone isn't
  proof: behind Docker, a visitor from the internet can arrive from a private address too.
- Forwarded addresses are read only from `THEVAULT_TRUSTED_PROXIES`, and the log warns when that
  covers a whole range. The example compose file no longer trusts the Docker range or has a
  `build:` line, and uses `Etc/UTC` for the time zone.
- Photo credits and the Wikipedia credit link to their licenses, and only web links from Commons
  are kept.
- Pull requests run every check, and a release runs the tests on the tagged commit before it
  builds the image. A `.dockerignore` keeps local files out of the build.
- The version on Settings comes from the installed package, set in one place.
- Checked against the live Wikimedia services: six consoles whose Wikipedia articles were
  renamed or merged are found again, the Neo Geo AES and both Neo Geo Pockets are pinned to
  their own Wikidata items, two consoles that share one article both get its history, and a
  history Wikipedia no longer gives is cleared on the next load instead of kept.
- Images for amd64 and arm64 at `ghcr.io/mrjustinstudio/vault`, published when a version is
  tagged. The Docker build installs the web app's packages exactly as locked (`npm ci`).
- Public docs: a new README, SECURITY.md, CONTRIBUTING.md, issue forms, THIRD_PARTY.md, and
  DESIGN.md as a design and roadmap note.
