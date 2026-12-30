# Third-party software and data

The Vault is GPL-3.0-or-later (see [LICENSE](LICENSE)). It ships with the libraries below, under
their own licenses, all of which allow this. No fonts are bundled: the website uses the system's
own font. The logo is drawn for The Vault; the icons are Lucide's.

## In the website (bundled into its JavaScript and CSS)

| Library | License |
| --- | --- |
| React, React DOM, scheduler | MIT |
| React Router, @remix-run/route-pattern, cookie-es | MIT |
| Tailwind CSS (its generated styles) | MIT |
| Lucide icons (lucide-react; only the icons the pages use) | ISC |

## In the phone app (built into the app)

| Library | License |
| --- | --- |
| React, React Native (with the Hermes engine) | MIT |
| Expo, expo-secure-store, expo-sqlite (with SQLite, public domain), expo-status-bar | MIT |
| React Navigation (native, bottom-tabs, native-stack), react-native-screens, react-native-safe-area-context | MIT |
| react-native-svg | MIT |
| Lucide icons (lucide-react-native; only the icons the app uses) | ISC |

## In the server (installed into the Docker image)

| Library | License |
| --- | --- |
| FastAPI, Starlette, Uvicorn | MIT, BSD-3-Clause |
| Pydantic, pydantic-core, pydantic-settings | MIT |
| SQLAlchemy | MIT |
| HTTPX, httpcore, h11, AnyIO, idna | BSD-3-Clause, MIT |
| certifi | MPL-2.0 |
| click, python-dotenv, PyYAML, httptools, uvloop, watchfiles, websockets | BSD-3-Clause, MIT, Apache-2.0 |
| typing-extensions, annotated-types, typing-inspection, annotated-doc | PSF-2.0, MIT |
| OpenTelemetry API (a FastAPI dependency) | Apache-2.0 |

The image is based on the official `python` image (Debian), whose packages keep their own free
licenses.

## Data from other services

The Vault fetches these while it runs, with each server's own keys and contact. None of their
data, pictures or lists are bundled. The app's Sources and credits page shows the same, with the
credit for every photo.

- **No-Intro and Redump** game lists, which each server's admin supplies.
- **IGDB** (game details, scores, covers, screenshots), with the admin's own Twitch app keys,
  under the [Twitch Developer Services Agreement](https://www.twitch.tv/p/legal/developer-agreement/).
  Covers and screenshots belong to their publishers.
- **Wikidata** (console facts), CC0.
- **Wikimedia Commons** (console photos and company logos), each under its own license, credited
  with its author and license wherever it's shown.
- **Wikipedia** (short console histories), CC BY-SA 4.0, credited with a link to the article.

Console, game and company names are trademarks of their owners, used only to name them.
