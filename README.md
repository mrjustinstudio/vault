# The Vault

A reference site for video games that runs on your own server: every console, every game released
on each one, the companies behind them, and a timeline that ties it all together. Each person signs
in with their own profile and marks the games they own or want.

![The Vault's console timeline, with made-up data](docs/screenshot.png)

**Public beta (0.9).** It runs every day at home, but it hasn't had many outside installs yet.
Please [open an issue](https://github.com/mrjustinstudio/vault/issues) when something goes wrong.

## What it does

- A timeline of 66 consoles, handhelds and add-ons, from the Magnavox Odyssey to today's, with
  console, year and company pages.
- Every game on each console from the No-Intro and Redump lists you give it, with every region
  and revision.
- Game details, scores, covers, screenshots and trailer links from IGDB, with your own free
  Twitch app keys.
- Console dates, makers and sales from Wikidata, photos and logos from Wikimedia Commons, and
  short histories from Wikipedia, each credited.
- Search across games, consoles, series and companies, and a page per series.
- "I own this" and "I want this" for each person, with a My games page and Mine, Missing and
  Wanted filters on every console.
- Optional: reads an [Arcadarr](https://github.com/mrjustinstudio/arcadarr) library to show which
  games are on the server, and passes wishes on to
  [Requestarr](https://github.com/mrjustinstudio/requestarr).
- Profiles with passwords and a wrong-password limit, dark and light themes, and pages made for
  phones.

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
5. Open `http://<server>:6809` from your home network and make the admin profile. It asks for
   the setup code The Vault writes to its log on the first start (`docker logs vault`); the code
   is also in `setup-code.txt` in the data folder, and stops working once the admin exists.
6. On Settings > Connections, add the contact Wikimedia asks for, and your IGDB (Twitch) keys if
   you want game details. Then press Load now on Settings > Game data.

The image is `ghcr.io/mrjustinstudio/vault` (`:latest` for the newest full release, or a version
such as `:v0.9.0`) for amd64 and arm64. Guides for Synology, Unraid and each setting are on the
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
| `THEVAULT_PUBLIC_URL` | This site's own address, for links back from requests. |
| `THEVAULT_TRUSTED_PROXIES` | Only behind a reverse proxy: the address it connects from, so sign-in sees each visitor's real address and HTTPS. For a proxy on the host that's the Docker network's gateway (`docker network inspect` shows it). Forwarded addresses from anyone else are ignored. Avoid whole ranges: anything in one could claim any address. |
| `THEVAULT_ALLOW_REMOTE_SETUP` | `true` lets the first admin be made from outside your home network. The setup code is still needed. Off by default. |
| `THEVAULT_PORT` | The port The Vault listens on inside the container (default 6809). |
| `THEVAULT_LOG_LEVEL` | `DEBUG`, `INFO` (default), `WARNING` or `ERROR`. |

Keep keys out of the compose file if it's in git: put them on the Settings page, or in a
`docker-compose.override.yml` next to it.

## Help

- **Something broken, or an idea?** [Open an issue](https://github.com/mrjustinstudio/vault/issues/new/choose).
- **A security problem?** Please don't open an issue; see [SECURITY.md](SECURITY.md).
- **Forgot the admin password?** Run `docker exec -it vault thevault reset-password <name>`. It
  prints a temporary password that must be changed at the next sign-in.
- **Logs:** admins see them on the Logs page; the files are in `/data/logs`.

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

`npm run dev` serves the web app on port 5173 and sends `/api` to the server on 6809. See
[CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request.

## License

GPL-3.0-or-later. See [LICENSE](LICENSE), and [THIRD_PARTY.md](THIRD_PARTY.md) for the libraries
The Vault uses and their licenses.
