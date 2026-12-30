# The Vault: design and roadmap

## What it is

A reference site for video games that runs on your own server. It covers every console and
handheld, every game released on each one, the companies that made them, and a timeline that
ties it all together. It works like a movie database, but for games, with a look of its own.

It sits behind a sign-in. Each person has a profile and marks games "I own this" or "I want
this". It can also read an [Arcadarr](https://github.com/mrjustinstudio/arcadarr) library to
show which games are on the server, and pass wishes on to
[Requestarr](https://github.com/mrjustinstudio/requestarr).

## Pages

What's built in 0.9.0:

- **Home:** a search box and links to the timeline and the consoles.
- **Timeline:** every console as a bar from its launch to the year it stopped, grouped by
  generation and colored by kind (home, handheld, hybrid, add-on). Wide screens scroll left to
  right with zoom; phones read top to bottom, a year at a time. Each bar opens its console and
  each year opens its year page.
- **Console page:** photo, maker, generation, media, units sold, launch dates in Japan, North
  America and Europe, the end date, what came before and after, a short history from Wikipedia,
  and every game from the No-Intro or Redump list. Filters show Mine, Missing and Wanted.
- **Game page:** the title and its names in other regions, every version (region, revision,
  serial), and from IGDB the cover, summary, makers, genres, players, series, scores, release
  dates, screenshots and trailer links.
- **Year, company and series pages.**
- **Search:** one box for games, consoles, series and companies.
- **My games:** each person's own collection and wishlist.
- **Sources and credits:** every source, its terms, how much this server holds from it, and the
  credit for every photo and logo.
- **Settings, Profiles and Logs** for admins.

## Where the data comes from

Nothing ships with the app. Every server reads these sources itself, with its own keys and
contact. The terms were last checked in December 2026.

- **No-Intro and Redump** (game lists)
  - **Gives:** every cartridge and disc released, per console: name, region, revision, serial
    (Redump) and checksums. No dates, publishers or pictures.
  - **How:** the admin points `THEVAULT_LISTS_DIR` at a folder of `.dat`/`.xml` lists, mounted
    read-only. The Vault reads them again whenever they change, and never writes to them.
  - **Terms:** No-Intro's terms let anyone reuse its data. Redump's terms weren't reachable when
    checked; its lists are free downloads from redump.org. Lists are never bundled.
- **IGDB** (owned by Twitch)
  - **Gives:** game details, covers, screenshots, trailers, release dates per region, companies,
    series and scores.
  - **How:** each server's own Twitch app Client ID and secret (free, from dev.twitch.tv), saved
    on Settings > Connections. The first reading is about 300 requests and 50 to 100 MB in the
    database; after that it's weekly, at most 4 requests a second.
  - **Terms:** the Twitch Developer Services Agreement: free for non-commercial use, no open
    license. Covers and screenshots belong to their publishers. They're saved on each server the
    first time a page shows them, never in bulk, and never shipped. Every game page says when its
    details come from IGDB, with a link.
  - **Pictures:** 90×128 covers (~5 KB) in lists, a 264×374 cover (~25 KB) on a game's page, up
    to 6 screenshots at 569×320 (~40 KB) and 889×500 (~100 KB) only when opened. Trailers are
    YouTube links. About 0.3 MB per game page viewed. One switch on Settings > Game data turns
    pictures off, and the cache can be emptied there.
  - **Matching:** by name, on the same console: the lists' names in every region against IGDB's
    name, its other names and its local names. Each half of a "~" title and a trailing article in
    other languages count too. A game still unmatched may take a "similar name" (more words in
    front, or one name without its subtitle) when only one IGDB game fits and no other game on
    that console has it; its page names the IGDB game it took. A similar name is skipped for a
    game that came out over a year before the console did, unless it reached that console within
    3 years. On a full set of lists (41,225 games) this matches about 77%; most of the rest are
    Japan-only games, compilations and test carts.
- **Wikidata**
  - **Gives:** console launch dates per region, end dates, units sold, makers, and which console
    came before and after; companies and series.
  - **Terms:** CC0, public domain.
- **Wikimedia Commons**
  - **Gives:** console photos and company logos.
  - **Terms:** each file has its own license and author. Both show under the picture and on the
    Sources and credits page. Pictures are saved per server and never shipped.
- **Wikipedia**
  - **Gives:** the first paragraph of each console's article.
  - **Terms:** CC BY-SA 4.0, shown with the license and a link to the article.
- **The Wikimedia contact:** Wikimedia's robot policy asks every app that downloads from it for a
  way to reach whoever runs it, and refuses requests without one. Each server sets its own on
  Settings > Connections (or `THEVAULT_CONTACT`); only Wikimedia sees it.

**Not used:** ScreenScraper (and art scraped through it, such as ES-DE game lists), whose data is
non-commercial and share-alike and whose API is for free apps only; TheGamesDB, which publishes
no license; MobyGames, whose API keys are paid.

## Why it sits behind a sign-in

- Box art and screenshots belong to their publishers, and IGDB is for non-commercial use, so each
  server keeps its pictures to its own profiles.
- Collections and wishlists are personal, and Arcadarr's library shouldn't be public.
- Searching well over 100,000 games needs a server, not a static site.

## Profiles

- The first profile is the admin, made from the home network (or with
  `THEVAULT_ALLOW_REMOTE_SETUP`) with the one-time setup code from the server's log. Admins make
  the other profiles and set a first password; each person then picks their own.
- An admin can reset anyone's password, and the host can reset an admin's with
  `thevault reset-password <name>`.
- A wrong-password limit protects every profile: 5 tries per address and 20 overall in 15 minutes.
- "I own this" and "I want this" belong to one profile. Arcadarr's games count as owned on admin
  profiles by default; others see them as "On the server" unless they switch on "count the
  server's games as mine".
- With Requestarr connected and a profile linked to its Requestarr profile, "I want this" asks
  Requestarr for the game as that person. Without it, "I want this" is a wishlist.

## How it's built

- **Software:** FastAPI and SQLite behind a React, Vite and Tailwind web app, in one Docker
  image. The image starts as root only to give `/data` to `PUID:PGID`, then runs as them.
- **Checks on GitHub:** ruff, pytest, ESLint, Vitest, a production build and a Docker start test
  on every push and pull request; npm audit and pip-audit weekly and when the packages change,
  CodeQL weekly; Dependabot for newer versions. A version tag on main publishes the image for
  amd64 and arm64 once the same tests pass on it.
- **Refresh:** the lists are read when they change, Arcadarr hourly, IGDB and Wikimedia weekly.
  Readings take turns.
- **On the server:** port 6809, everything in `/data` (database, pictures, log files), about 1 to
  2 GB with a busy picture cache.
- **The look:** an archive vault. Dark graphite and steel with a copper accent and teal for
  scores, plus a light theme. No yellow and no star ratings. Phones get a bottom bar, 16 px text
  boxes, 44 px tap targets and no double-tap zoom. A person's ratings are drawn as controllers: ten
  plain drawings of our own on a 24 x 24 grid (no logos, none traced from a product), copper when
  counted, an outline when not, half and half for a half (`frontend/src/controllerShapes.js`).
- **Consoles:** 66 home consoles, handhelds and add-ons, from the Magnavox Odyssey to today's.
  Home computers, arcade, phone games and PC storefronts are left out for now.

## Roadmap

**Done in 0.9.0 (public beta):** profiles and sign-in, the consoles and the timeline, every game
from the lists, IGDB details and pictures, search and series pages, own and want marks with
Arcadarr and Requestarr, the Sources and credits page, and the Docker image. The Wikidata, Commons
and Wikipedia loader has run against the live services on a fresh install: all 66 consoles found,
66 photos and 65 histories, every picture credited, in under a minute.

**Before 1.0:**
- A few installs by people outside the project, from the guide alone.

**After 1.0, in no fixed order:**
- Browse by genre, number of players and region, with ready-made lists (launch games, Japan-only
  games, the best of each console).
- The home page's "on this day" and a random pick.
- Correcting a wrong IGDB match by hand.
- Home computers and arcade.
- Who made each game (people, from Wikidata).
- More marks of your own (played, favorites).

Ideas and help are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md).
