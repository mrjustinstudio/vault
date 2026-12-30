# The Vault

A reference site for video games that runs on your own server: every console, every game released
on each one, the companies behind them, and a timeline that ties it all together. Each person signs
in with their own account, marks the games they own, want and play, and rates them. The Vault picks
what to play tonight, and answers "do we already own this?" in a shop, on the website or the phone app.

![The Vault's console timeline, with made-up data](docs/screenshot.png)

Website: [thevaultdb.app](https://thevaultdb.app) · Guides: [wiki.mrjustin.studio/vault](https://wiki.mrjustin.studio/vault)

**Public beta (0.10).** It runs every day at home, but it hasn't had many outside installs yet.
Please [open an issue](https://github.com/mrjustinstudio/vault/issues) when something goes wrong.

## What it does

- A timeline of 66 consoles, handhelds and add-ons, from the Magnavox Odyssey to today's, with
  console, year and company pages.
- Every game on each console from the No-Intro and Redump lists you give it, with every region
  and revision.
- Game details, scores, covers, screenshots and trailer links from IGDB, with your own free
  Twitch app keys. Game pages link makers and series to their pages, show the same game on other
  consoles, and list related games: editions, DLC, remakes, remasters, ports, bundles and similar
  games.
- Console dates, makers and sales from Wikidata, photos and logos from Wikimedia Commons, and
  short histories from Wikipedia, each credited.
- Search across games, consoles, series and companies, and a page per series.
- "I own this" and "I want this" for each person, with a My games page and Mine, Missing and
  Wanted filters on every console. An owned game is on the shelf (the cartridge or disc) or a
  file, kept apart from what's on the server.
- A play status for each person (playing, finished, backlog, dropped or played) with the days started and
  finished, a filter on every console and a list for each on My games.
- Your own ratings out of 100, drawn as five controllers in one of ten drawings of our own
  (an old joystick, a pad with side-by-side or offset sticks, a handheld...), matched to each
  game's console or picked once. Private unless you share them as Our house. Rate games you know
  shows well-known games from the consoles you have the most games on, to rate or skip.
- What should we play? picks a game from what your household has, for who's playing, how many
  and the mood, and can leave out what someone already finished.
- For you suggests games from your own ratings, worked out on your server (nothing about your
  taste leaves it), and Worth looking for does the same with games nobody here has yet.
- Do we already own this?: type a game's name in a shop and see at once whether it's on your
  shelf, on the server, or wanted by someone here.
- Ready-made lists: the best of each console, launch games, Japan only and four-player games,
  for one console or all of them.
- Optional: reads an [Arcadarr](https://github.com/mrjustinstudio/arcadarr) library to show which
  games are on the server, and passes wishes on to
  [Requestarr](https://github.com/mrjustinstudio/requestarr).
- Bring your games over from a CSV file (The Vault's own, or Playnite's), LaunchBox's Platforms
  files, or a RomM server. You see what matched and choose where a name fits several games before
  anything is added. Take your list away again with Export my list (CSV) or Export my data (JSON).
- Users with passwords and a wrong-password limit, an account menu at the top right, dark and
  light themes, and pages made for phones. Where you're signed in lists every browser and phone
  signed in to your account, and signs any of them out.
- A phone app for iPhone and Android, out with the release: look games up and mark them, even
  with no signal (marks made offline send themselves later), and pick what to play.
- Five languages: English, Spanish, French, German and Portuguese (Brazil), picked per person.
- System > Events: who changed what (users, settings, connections, keys, backups, restarts),
  kept 90 days.

The Vault comes with no game data. Your server reads each source itself (see
[Sources and credits](#sources-and-credits)).

## Install with Docker

1. Make a folder for The Vault and save [docker-compose.yml](docker-compose.yml) in it.
2. Put your No-Intro and Redump lists (`.dat` or `.xml`, any subfolders) in a `lists` folder next
   to it, or change the `./lists` line to a folder you already have. Get them from
   [No-Intro's DAT-o-MATIC](https://datomatic.no-intro.org) and
   [Redump](http://redump.org/downloads/).
3. In the compose file, set `PUID` and `PGID` to the user and group that should own the data
   (run `id` on the host to see yours), and `TZ` to your time zone.
4. Run `docker compose up -d`.
5. Open `http://<server>:6809` from your home network and make the admin account. It asks for
   the setup code The Vault writes to its log on the first start (`docker logs vault`); the code
   is also in `setup-code.txt` in the data folder, and stops working once the admin exists.
6. On Settings > Connections, add the contact Wikimedia asks for, and your IGDB (Twitch) keys if
   you want game details. Then press Load now on Settings > Game data.

The image is `ghcr.io/mrjustinstudio/vault` for amd64 and arm64. `:latest` is the newest full
release; use `:beta` to try the next one early, `:1` or `:1.0` to stay on one line, or a version
such as `:1.0.0`. (0.9.0 was published as `:v0.9.0`; newer versions have no "v".) Guides for Synology, Unraid and each setting are on the
[wiki](https://wiki.mrjustin.studio/vault).

## Configuration

Everything The Vault keeps (database, pictures, log files) lives in `/data`. The admin can set the
connections on Settings > Connections; keys saved there are checked first, never shown again, and
win over the environment.

| Setting | What it does |
|---|---|
| `PUID`, `PGID` | The user and group The Vault runs as (default 1000). It gives `/data` to them when it starts. |
| `TZ` | Your time zone, for log times. |
| `THEVAULT_LISTS_DIR` | The folder of No-Intro and Redump lists, mounted read-only. Read again whenever the files change. |
| `THEVAULT_CONTACT` | An email address or website Wikimedia can reach you at. Its robot policy refuses downloads without one; only Wikimedia sees it. |
| `THEVAULT_IGDB_CLIENT_ID`, `THEVAULT_IGDB_CLIENT_SECRET` | A Twitch app's keys, for IGDB. Make one free at [dev.twitch.tv](https://dev.twitch.tv/console/apps). |
| `THEVAULT_ARCADARR_URL`, `THEVAULT_ARCADARR_API_KEY` | Arcadarr's address and an API key from its Settings > Security. Read hourly, never changed. |
| `THEVAULT_REQUESTARR_URL`, `THEVAULT_REQUESTARR_API_KEY` | Requestarr's address and a key from its Settings > Apps, so "I want this" asks for the game there. |
| `THEVAULT_PUBLIC_URL` | This site's own address, for links back from requests. Under a sub-path, include it (`https://example.com/vault`). |
| `THEVAULT_URL_BASE` | Serve The Vault under a sub-path behind a reverse proxy, such as `/vault` for `https://example.com/vault`. Empty (the default) is the site's root. See below. |
| `THEVAULT_TRUSTED_PROXIES` | Only behind a reverse proxy: the address it connects from, so sign-in sees each visitor's real address and HTTPS. For a proxy on the host that's the Docker network's gateway (`docker network inspect` shows it). Forwarded addresses from anyone else are ignored. Avoid whole ranges: anything in one could claim any address. |
| `THEVAULT_ALLOW_REMOTE_SETUP` | `true` lets the first admin be made from outside your home network. The setup code is still needed. Off by default. |
| `THEVAULT_PORT` | The port The Vault listens on inside the container (default 6809). |
| `THEVAULT_LOG_LEVEL` | `DEBUG`, `INFO` (default), `WARNING` or `ERROR`. |

Keep keys out of the compose file if it's in git: put them on the Settings page, or in a
`docker-compose.override.yml` next to it.

### Under a sub-path

To share one address with other apps (`https://example.com/vault`):

1. Set `THEVAULT_URL_BASE=/vault` and restart The Vault.
2. Point the reverse proxy's `/vault` at The Vault. It can pass the path on as it is or strip
   `/vault` first: both work. For nginx:

   ```nginx
   location /vault/ {
       proxy_pass http://127.0.0.1:6809;
       proxy_set_header Host $host;
       proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
       proxy_set_header X-Forwarded-Proto $scheme;
   }
   ```

3. Open `https://example.com/vault/`. Pages, pictures, downloads and the API all live under it;
   the API is at `/vault/api/...`, and the sign-in cookie is kept to `/vault`.
4. Set `THEVAULT_PUBLIC_URL` to the full address, sub-path included, and
   `THEVAULT_TRUSTED_PROXIES` as above.

The container's own address answers too, so Docker's health check needs no change.

## Backups, updates and the API

**Backups** are on System > Backup (admins only).

1. The Vault makes a backup every day and keeps the last 7. You can change both there.
2. Back up now makes one at once. Download keeps a copy elsewhere.
3. To restore, pick a backup in the list, or upload one with Restore from a file, and confirm.
   The Vault first backs up how everything is now, then puts the backup in place and reads the
   game lists and IGDB again.

A backup is a zip in `/data/backups` with the database: every user, mark, request link, setting
and key, plus the catalog of games (marks point at them). It leaves out each game's versions,
the IGDB details and all pictures, which the next readings bring back. **A backup contains your
keys and password hashes: keep it private.** A backup from an older version is upgraded when it's
restored; one from a newer version is refused.

**New versions:** once a day The Vault asks GitHub for the latest release (one plain request,
with nothing about your server but The Vault's version). Admins see a line when a newer full
release is out; pre-releases are never offered. Turn it off on System > Updates.

**Status:** System > Status shows the version, the database, picture and backup sizes, the last
backup, when each kind of data was read and will be next, and checks for the database, the data
folder, free space, backups, the scheduled jobs and each reading. The open
`/api/system/health` answers only `{"ok": true, "version": "…"}`, with status 503 when the
database or the data folder fails, for Docker's health check.

**API:** an admin makes keys on Settings > API. A key is shown once; send it as the `X-Api-Key`
header. It acts as the admin who made it, but can't make or revoke keys, change passwords, add,
change or remove users, change the connections, or upload, restore or delete backups. A user's
keys stop working when their password is reset or they stop being an admin. A script can list,
make and download backups with one. The API
description is at `/openapi.json` for signed-in users and keys, and a copy is in
[docs/openapi.json](docs/openapi.json).

## Help

- **Website:** [thevaultdb.app](https://thevaultdb.app) says what The Vault does and what's new.
- **Something broken, or an idea?** [Open an issue](https://github.com/mrjustinstudio/vault/issues/new/choose).
- **A security problem?** Please don't open an issue; see [SECURITY.md](SECURITY.md).
- **Forgot the admin password?** Run `docker exec -it vault thevault reset-password <name>`. It
  prints a temporary password that must be changed at the next sign-in.
- **Logs:** admins see them on System > Logs; the files are in `/data/logs`.

## Sources and credits

| Source | What it gives | Terms |
|---|---|---|
| [No-Intro](https://no-intro.org) and [Redump](http://redump.org) | Every game, version and region | The groups' lists, supplied by you, never bundled |
| [IGDB](https://www.igdb.com) | Game details, scores, covers, screenshots | [Twitch Developer Services Agreement](https://www.twitch.tv/p/legal/developer-agreement/); pictures belong to their publishers |
| [Wikidata](https://www.wikidata.org) | Console dates, makers, sales | CC0 |
| [Wikimedia Commons](https://commons.wikimedia.org) | Console photos and company logos | Each file's own license, credited under it |
| [Wikipedia](https://en.wikipedia.org) | Short console histories | CC BY-SA 4.0, credited with a link |

The app's Sources and credits page lists them too, with the credit for every photo. The Vault
isn't made by or connected with any of these sources, or with the makers of the consoles and games
it describes. [DESIGN.md](DESIGN.md) has more on each source and on what's planned next.

## Develop

```sh
cd backend && pip install -e '.[dev]' && pytest -q && ruff check thevault tests
cd frontend && npm ci && npm test && npm run lint && npm run build
```

`npm run dev` serves the web app on port 5173 and sends `/api` to the server on 6809. The phone
app's code joins this repository when the app is released. See
[CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request. To fix or add a language, see
[TRANSLATING.md](TRANSLATING.md); you don't need to be a programmer.

For screenshots and guides, `python scripts/demo.py <new folder> --catalog <a vault.db>` starts a
demo on http://127.0.0.1:6810 with the game catalog copied from that database (it reads only the
catalog) and made-up people, marks, requests and connections. Build the web app first.

## License

GPL-3.0-or-later. See [LICENSE](LICENSE), and [THIRD_PARTY.md](THIRD_PARTY.md) for the libraries
The Vault uses and their licenses.
