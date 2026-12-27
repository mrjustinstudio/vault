# Contributing to The Vault

Thanks for helping. Bug reports, ideas and pull requests are all welcome.

## Before you start

- **Bugs and ideas:** open an issue with the form, so the details are there.
- **Bigger changes:** open an issue first, so nobody builds something that won't fit.
  [DESIGN.md](DESIGN.md) has the roadmap.
- **Security problems:** email instead; see [SECURITY.md](SECURITY.md).

## Run it from source

You need Python 3.11 or newer and Node 26 or newer.

1. The server:

   ```sh
   cd backend
   python -m venv .venv
   . .venv/bin/activate        # Windows: .venv\Scripts\activate
   pip install -e '.[dev]'
   thevault                    # http://localhost:6809, data in ./data
   ```

2. The website, in a second terminal (it sends `/api` to the server):

   ```sh
   cd frontend
   npm ci
   npm run dev                 # http://localhost:5173
   ```

3. The Docker image: `docker build -t thevault .` from the top folder.

The tests never touch the network. To try the app with real data you need your own No-Intro or
Redump lists, a Wikimedia contact, and (for game details) your own Twitch app keys.

## Checks

Run these before a pull request; GitHub runs the same ones.

```sh
cd backend
ruff check thevault tests
ruff format --check thevault tests
pytest

cd ../frontend
npm run lint
npm test
npm run build
```

- Add tests for what you change, and for any security change always.
- Add a line to `CHANGELOG.md` under the next version.

## Releases

1. Set the same version in `backend/pyproject.toml` and `frontend/package.json`.
2. Rename `## Unreleased` in `CHANGELOG.md` to `## <version> (<date>)`.
3. Tag the commit on `main` as `v<version>` and push the tag.

The release workflow checks the tag matches both versions, runs every test, publishes the image
for amd64 and arm64, and makes the GitHub release with that section's notes. A tag with a hyphen
(`v1.0.0-rc1`) is a pre-release: marked pre-release on GitHub, and `:latest` stays on the last full
release. Any other tag is a full release, marked Latest, and its image becomes `:latest`.

## Style

- Words people read in the app are short and plain, in everyday English.
- Pages load nothing from other sites. Pictures from other sources are fetched by the server and
  kept in the data folder.
- Phones: 16 px text boxes, 44 px tap targets, and no double-tap zoom (`src/mobile.test.js`).
- Saved keys and secrets are never sent back by the API and never written to the logs.
- Every API route except the health check and sign-in needs a signed-in profile
  (`tests/test_security.py` walks them all).
- Each person's marks (owned, wanted) belong to their own profile.
- Other apps (Arcadarr, Requestarr) are only reached through their APIs, and library files are
  never moved or renamed.
- No game data, pictures or lists in the repository: every server reads the sources itself.
