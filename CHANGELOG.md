# Changelog

All notable changes to The Vault. Versions follow [Semantic Versioning](https://semver.org); while
it's in beta (0.x), a minor version may change how things work.

## 0.10.0-beta.5 (2026-12-30): sixth public beta

### Fixed

- A console's end date no longer disappears when Wikidata stops giving one: a date known once
  stays. Where Wikidata has none (the NES, the Atari 2600, the Genesis, the Super
  Nintendo, the Xbox 360 and nine more), a small built-in table gives the date the console's
  Wikipedia article gives, with a link to the revision it was read from, so their timeline bars
  end where they really did instead of at a guess. Where Wikidata gives several end dates (one per
  region), the latest is used, as the console ended when the last region did.
- The Nintendo Switch shows as still on sale, with its bar running to today, instead of "End date
  not known" with a bar stopping at the Switch 2. It's still made everywhere but Europe. The Wii U
  ends on January 31, 2017, as its Wikipedia article says, instead of Wikidata's 2018.
- A date in the built-in end-date table that is later put right reaches servers that already have
  the old one, and the table can also put right a wrong date Wikidata gives or once gave.
- One word for one thing in the website's translations: French "liste de souhaits" and "Chez
  nous" everywhere, French request tags that agree with "le jeu" (Approuvé, Refusé), and Play's
  "Just me" (how many play) and "Only me" (who's playing) are no longer the same word in French,
  Spanish, German and Portuguese.
- A request with NaN, Infinity or a number too big to hold (like 1e999) in its body answered
  500 on every route that takes one, and so did a body nested thousands deep on Python 3.15.
  Now both answer 422, like any other input The Vault can't take.
- An uploaded backup whose description is nested far deeper than The Vault's own is turned down
  as not a backup before it's read, so it can't break the backups list.

### Changed

- A 422 answer lists each problem's place, message and kind (`loc`, `msg`, `type`), and no
  longer repeats the input it turned down (`input`, `ctx`), so what was typed, a password
  included, isn't sent back. The website and the phone app never used them.
- The API description says how big a request can be: a body over 1 MB answers 413, and
  uploading a backup (2 GB), a game-list file (48 MB) and saving an imported list (16 MB) have
  their own limits. The README and SECURITY.md describe 0.10's features and safeguards.
- The quality checks on GitHub: CodeQL fails when it writes no results at all, instead of
  passing, and the Schemathesis and ZAP checks make sure the copy they test is still up and
  still signed in as the admin when they finish (for ZAP, being signed out is a warning, as its
  crawler can click Sign out). The copy they test comes back by itself after a Restart.
  Schemathesis leaves out every route that could sign its own admin out or take away its
  admin role, and fails if it says sign-in failed; a backend test gives every route, those
  included, odd input (wrong types, huge numbers, NUL, very long text) and expects no 500.

## 0.10.0-beta.4 (2026-12-30): fifth public beta

### Security

- An API key could do more than the API description said: add, change or remove users (making a
  new admin among them), change Settings > Connections, and delete backups. Now those need
  someone signed in, as making keys, changing passwords and restoring backups already did. A
  user's keys also stop working when their password is reset (on Users, or with
  `thevault reset-password`) and when they stop being an admin. This affects 0.10.0-beta.1 to
  0.10.0-beta.3 (API keys came in 0.10.0-beta.1).
  What to do: update. If someone else may have seen a key, revoke it on Settings > API.
- Restoring a backup brought back API keys revoked after it was made. Now a key revoked since
  the backup stays revoked, as an ended sign-in already did. This affects 0.10.0-beta.1 to
  0.10.0-beta.3.
  What to do: update. If you restored a backup after revoking a key, revoke it again.
- Restoring is safer. A backup from an older version is now upgraded before anything is changed,
  and if that fails nothing is. If copying it in fails part way, The Vault puts back the
  database it had. A backup whose database has triggers or views (The Vault never makes them)
  is refused, a backup is never unpacked past the free disk space or a size limit, its
  description is read only up to 64 KB, and an uploaded backup goes to disk as it arrives instead
  of into memory. This affects 0.10.0-beta.1 to 0.10.0-beta.3.
  What to do: update. Restore only backups you made.
- Anyone on the internet who could reach the sign-in page could stop sign-in for everybody,
  at home too, with 20 wrong passwords in 15 minutes, and tries sent at the same moment could
  get past the limit of 5. Now the limit for everyone leaves out the home network (an address
  there keeps its own limit of 5), only wrong passwords count toward it, and each try counts
  against its address as it starts. Opening The Vault by its internet name from home can count
  as outside. This affects 0.9.0 to 0.10.0-beta.3.
  What to do: update.
- The saved game pictures had no size limit, so a signed-in user opening every picture could
  fill the disk. Now they stop at 4 GB: The Vault deletes the ones saved longest ago, and
  fetches them again when asked. One picture asked for twice at once is fetched once, and a
  picture that can't be saved leaves nothing half written. This affects 0.9.0 to 0.10.0-beta.3.
  What to do: update.
- Settings > Connections and reading a RomM list turn down a cloud server's own settings
  address (169.254.169.254 and the like, however it's written), whose answers can hold that
  server's keys. A name that only leads there through DNS isn't caught. This affects 0.9.0 to
  0.10.0-beta.3.
  What to do: update.
- Smaller fixes:
  - An API answer opened in a browser tab now runs nothing (its own Content-Security-Policy).
  - Over https, browsers are told to keep using https (Strict-Transport-Security, one year).
  - The IGDB link on a game page goes only to www.igdb.com.
  - Console and company pictures are fetched only from upload.wikimedia.org, and one that's too
    big is refused as it arrives.
  - A game-list zip that lists more files than LaunchBox ever makes is turned down before it's
    opened; a game name made of many brackets is read as quickly as any other; and only 3 game
    lists are received at once.
  - IGDB's own error text is written to the log on one line.
  - Each backup download is noted on System > Events.
  - Reading a RomM: a page over 8 MB (was 32 MB), or one nested far deeper than RomM's answers, is
    turned down before it's read. On the Python the image runs, a page of 32 MB of brackets took
    about 1 GB of memory for a moment. This one affects 0.10.0-beta.3.
  What to do: update.

### Fixed

- I want this, and a phone's sync, now ask Requestarr after the change is saved. Before, a slow
  or unreachable Requestarr held up everyone's changes for as long as it took to answer. A sync
  that finds Requestarr unreachable stops asking for the rest of its wants; pressing I want this
  again asks.
- Check and save on Settings > Connections tries Arcadarr once, so a wrong address says so at
  once instead of after about 80 seconds, and both apps now say "Couldn't reach … at that
  address" (Requestarr's said to untick and tick I want this).
- The backup made before an import is kept for each person (the last 3 each, instead of 3 for
  everyone), and adding again within ten minutes uses the same one.
- An address with a NUL in it (`/%00`) gave an error and a traceback in the log; now it's a
  "not found" page.

## 0.10.0-beta.3 (2026-12-30): fourth public beta

### Security

- No request over 1 MB is read any more. Before, anyone who could reach The Vault, signed in or
  not, could send one of any size to the sign-in page and it was kept in memory, which could
  use it all up and stop The Vault. The backup upload, game-list files and saving an imported
  list keep their own bigger limits. This affects 0.9.0 to 0.10.0-beta.2 (0.9.1 fixes it for
  0.9.0). Advisory GHSA-2xfr-mxv5-rgjc.
  What to do: update to 0.10.0-beta.3 (or 0.9.1 on 0.9.0). Until you can, don't let The Vault be
  reached from outside your home network.
- On Settings > Connections, changing only Arcadarr's or Requestarr's address sent the saved key
  to the new address, where whoever runs it could read it. Now a new address needs the key
  pasted again, and the new address isn't contacted until then. A saved key is only ever sent to
  the address it was saved with. This affects 0.9.0 to 0.10.0-beta.2 (0.9.1 fixes it for 0.9.0).
  What to do: update. If you changed one of those addresses before updating, make a new key in
  that app and paste it.
- A page of another site (including the other apps on the same server name) could make changes
  with your sign-in, since the browser sends the sign-in cookie to sibling addresses. Now a change
  the browser says came from another site is refused. Your own pages, scripts with an API key and
  phone apps aren't affected. This affects 0.9.0 to 0.10.0-beta.2 (0.9.1 fixes it for 0.9.0).
  What to do: update.

### Added

- Do we already own this? (new page in the menu), for checking a game in a shop: type its name
  and each game found says in big letters whether it's on your shelf and, separately, whether
  it's on the server. Owning it as a file never counts as the shelf. Each card shows the console,
  the versions the lists know (regions, revisions, serials), and whether someone here wants it:
  an admin sees who, anyone else only that someone does. One tap marks it as on your shelf, or
  as wanted. New API: `GET /api/own`.
- An API for phone apps, so a search can work in a shop without a connection (The Vault's own
  phone app comes in a later release):
  `GET /api/catalog/compact` (every game in a few fields, about 610 KB compressed),
  `GET /api/server/games`, `GET /api/games/{id}`, `GET /api/me/marks` (all of them, or what
  changed since a time, including marks taken off) and `POST /api/me/marks/sync` (marks made
  offline, each with the time it was made; the last change made wins, and the answer lists the
  ones that lost). The two big lists have an ETag, so a phone downloads them only when they
  changed. All work with a sign-in or an API key. The phone app signs in with your user name and
  password, as the website does: `POST /api/auth/login` with `"token": true` gives a token to send
  as `Authorization: Bearer` instead of a cookie, and `GET /api/auth/status` gives a fresh one each
  time the app opens, so a phone opened at least once a month stays signed in. Signing out, a new
  password and an admin turning someone off sign phones out too, and each phone shows on My
  account under "Where you're signed in".
- Your own ratings, 0 to 100, drawn as five controllers: tap one for 20, 40, 60, 80 or 100, tap
  it again for the half below, or use the slider for the exact number. Clear takes a rating
  away (no rating is not a zero). Ratings are private, like play status. They show on game
  pages, as a tag in every list, and on a new Rated list on My games, best first. IGDB's scores
  stay apart, under "Scores on IGDB".
- Played, a fifth play status, for a game you played without saying more. Rating a game with no
  status marks it Played, and a rated game keeps a status until its rating goes.
- Rate games you know (from My games): well-known games from the consoles you pick, to rate a
  few in a minute. Games you rated or skipped ("I haven't played it") don't come again, and
  skipped ones can be brought back.
- On My account, Ratings: draw your ratings with one of ten controllers of our own (joystick,
  keypad and disc, flat pad, rounded pad, three-handled pad, pad with side-by-side sticks, pad
  with offset sticks, motion remote, handheld, keyboard and mouse), or "Match the console" (the
  default). Also "Share my ratings
  with everyone here": a game's page then shows "Our house", the average of everyone who shares
  and how many people that is.
- Lists brought in and Export my list carry ratings: a `rating` column (also `UserScore`, as
  Playnite names it) out of 100, or written like `4/5` or `8/10`. A rating alone brings the game
  as Played. A rating from a file fills one you hadn't given and never changes yours. Playnite's
  "Played" now comes in as Played. Export my data has ratings, your rating settings and the games
  you set aside. New API: `PUT /api/consoles/{slug}/games/{game}/rating`, `GET /api/rate/known`,
  `PUT /api/consoles/{slug}/games/{game}/hide`, `DELETE /api/rate/skipped`,
  `PUT /api/me/controller-style`, `PUT /api/me/share-ratings`.
- For you (new page in the menu): suggestions from your own ratings, each saying why ("Because
  you gave Chrono Trigger 100 · the same developer: Square"). "For you" is games someone here has,
  on a shelf or on the server, that you haven't played; "Worth looking for" is games nobody here
  has yet, with I want this on each. A high rating votes for the game's series, developer,
  genres, themes and the games IGDB calls similar; a low rating or Dropped votes against. Games
  you've played (on any console, including ports and remakes) are left out, and "Not for me"
  sets one aside (they can be brought back). Under five ratings, the page says so and shows the
  games players rate best (a high score from only a few ratings, critics or players, counts for
  less in that order, as on Lists). With others picking together, a game has to suit everyone whose taste
  counts (people who share their ratings), and their ratings are never named. Of the others, only
  what they own and have finished leaves games out, as on What should we play?; what they're
  playing, dropped or played counts only if they share their ratings, and what they set aside as
  Not for me never does. One copy of each game shows (the one for the consoles you have most
  games on; a remaster of a port counts as the same game, a compilation of several stays its
  own), and no series takes more than 3 places in each 24: the rest move down, never out.
  Worked out on the
  server: nothing about anyone's taste leaves it, and no outside service is asked. New API:
  `GET /api/suggestions`, `DELETE /api/suggestions/not-for-me`.
- Lists (new page in the menu, and links on every console page): the best of each console (best
  score first, only games rated by at least 10 people, or 0, 25, 50 or 100), launch games (out on
  the console's first day in North America, Europe or Japan, only when both days are known to the
  day), Japan only, and games for four players. Each shows one copy of a game sold under several
  titles, and can be narrowed to what we have. In the best list's order, a score from only a few
  ratings counts for less, critics or not, so a few people's 95 doesn't top the list (the score
  shown stays the same). On All consoles, a game on several consoles shows once, on the one that
  had it first, with "Also on" links to the others; a port, remaster or edition IGDB lists as a
  game of its own counts as the same game, a remake doesn't (launch games stay one per console).
  So does a copy IGDB files under another game as its "parent" (Chrono Trigger on PlayStation and
  DS, Resident Evil 4 on PlayStation 2) when both have the same name and nothing says it's a
  remake, DLC or bundle; one with a name of its own, like Metal Gear Solid 3: Subsistence, stays
  its own game. A handheld version of a home console game, port or parent alike, only counts as the
  same game when it came out 3 or more years later or earlier (Chrono Trigger on the DS, 2008),
  since one from the same years is often another game by another studio that IGDB still calls a
  port (SSX Tricky on the Game Boy Advance); with a year missing it stays its own game, and Game
  Gear and Master System versions, which share their hardware, join as any other. A handheld game
  never joins two home games together, and games kept apart are never brought together through a
  third one.
  New API: `GET /api/lists`, `GET /api/lists/{kind}`.
- Bring my games from LaunchBox and RomM. LaunchBox: choose a file from its Data\Platforms folder, or
  a zip of that folder; each game comes as owned (a file), Completed as finished, its stars (0 to 5)
  as your rating, and a game it says was played as played. RomM: give its address and a client token
  (roms.read and roms.user.read); each game comes as owned (a file) with your status and rating
  (0 to 10) from RomM, matched by IGDB id first. The token is used for that one reading and is
  never kept. Reading a RomM is for admins, since the server visits the address given. Both go
  through the same preview as a CSV file. One list is read at a time, and a LaunchBox file is read
  a piece at a time, so a big one can't use up the server's memory; a file with thousands of
  made-up tag or attribute names, hundreds of fields in one game, or one tag or comment over
  1 MB isn't a LaunchBox file and is refused. New API: `POST /api/me/import/romm`;
  `POST /api/me/import/preview` also takes LaunchBox files.
- Signing out now ends the sign-in on the server, so a copy of the cookie stops working too. My
  account has "Where you're signed in": every browser (and later phone) signed in to your profile,
  shown only as its browser and system, with a Sign out button each, and "Sign out everywhere",
  which keeps your password. A new password, an admin's reset and turning a profile off end every
  sign-in. Upgrading (database version 10) signs everyone out once. New API:
  `GET /api/auth/sign-ins`, `DELETE /api/auth/sign-ins/{id}`, `POST /api/auth/logout-everywhere`.

### Changed

- Console launch days: a built-in table fills the days Wikidata doesn't have, each checked
  against the console's Wikipedia article and one more source, and corrects 12 wrong ones (the
  Genesis said 1998 in North America). Where the sources agree only on the month or the year,
  that is what's kept (the Neo Geo Pocket Color came out in Japan in March 1999, its first month
  anywhere), and where they don't agree at all, the region is left out. Console pages say where a console was never sold, and offer Launch games only once a
  launch day is known to the day. The days put the shelves in order and help tell a re-release
  from a new game when matching IGDB, which is read again once after the update. New in the
  API: `not_sold` and `launch_day` on `GET /api/consoles/{slug}`, and `consoles` on each game of
  an All consoles list.
- What should we play? with others added: the pick says "Picked for all of you", and a game one
  of the others owns has a "Theirs" tag. "Owned" still means you own it, and the page says so.
- Database schema 8 (forward only; a backup is made first): each mark keeps when it was last
  changed and saved, and a mark taken off is remembered, for the phone app's sync. Marks made
  before count as changed when they were made.
- Database schema 9 (forward only; a backup is made first): a rating on each play status, each
  person's rating controller and sharing choice, and games set aside (skipped on Rate games you
  know, or Not for me on the suggestions).
- The game facts are worked out again once after the upgrade (in the background, about a
  minute): developers and series become filter tags too, for the suggestions.

### Fixed

- A game's page skipped a heading level before Your rating, which screen readers read as a missing
  section. Your rating is now a heading one level under the game's name.
- For you said "Until then, these are the games players rate best" over an empty list. It says it
  now only when there are games to show.
- Using an API key while the database was busy saving something else could wait 30 seconds, then
  fail. The key's "last used" time is now noted only when that's quick, and later otherwise.
- Copy diagnostics could hold up the server for seconds on a very long log line. A line is now
  cut to 2,000 letters before names, addresses and keys are taken out (the word the cut goes
  through is dropped, so no half of a key is left).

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

## 0.9.1 (2026-12-30): security fixes for 0.9.0

Only security fixes, for anyone still on 0.9.0 (`:latest` until a stable 0.10 is out). No
database change, nobody is signed out, nothing to do but update. The fix for a removed person's
sign-in is also in 0.10.0-beta.2; the others come in the next 0.10 release.

### Security

- No request over 1 MB is read any more. Before, anyone who could reach The Vault, signed in or
  not, could send one of any size to the sign-in page and it was kept in memory, which could
  use it all up and stop The Vault. Everything The Vault takes is far smaller.
- After a person was removed, a browser they were still signed in on could open the account of
  the next person added (The Vault gives the new person the removed one's number). Every new
  person now starts with a random session number, and for people added before this update, a
  sign-in made before their account existed is refused.
- A page of another site, including another app on the same server name or address, could make
  some changes with your sign-in (sign you out, or have an admin start a data refresh), since
  the browser sends the sign-in cookie to those addresses. Now a change the browser says came
  from another site is refused. Your own pages and scripts aren't affected.
- On Settings > Connections, changing only Arcadarr's or Requestarr's address sent the saved key
  to the new address, where whoever runs it could read it. Now a new address needs the key
  pasted again, and isn't contacted until then.
- The image no longer carries pip, whose old copy of part of setuptools (CVE-2025-47273) security
  scanners flag. Nothing in The Vault used it.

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
