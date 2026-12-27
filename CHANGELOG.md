# Changelog

All notable changes to The Vault. Versions follow [Semantic Versioning](https://semver.org); while
it's in beta (0.x), a minor version may change how things work.

## Unreleased

- A version tag now makes the GitHub release too, with that version's notes from this file. A tag
  with a hyphen (`v1.0.0-rc1`) is a pre-release and doesn't move the `:latest` image; any other
  tag is a full release, marked Latest.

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
